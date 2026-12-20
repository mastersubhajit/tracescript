"""API keys for a shared tracescript server: one person, several keys, a monthly token budget, and revoking.

    store = KeyStore('keys.json', monthly_tokens=1_000_000)
    key, record = store.create('mei')              # the key is shown once; only its SHA-256 is kept
    account = store.verify(key)                    # {'user': 'mei', 'key_id': ...} or None when unknown or revoked
    model = metered(store, 'hfapi:Qwen/Qwen3-235B-A22B-Instruct-2507')   # a model that charges whoever's key is in use
    store.revoke('mei', record['id'])

`tracescript serve --keys keys.json` and `tracescript mcp --keys keys.json` accept these keys instead of one shared token,
and `tracescript keys` manages them. Tokens are estimated as one per four characters of prompt and reply, the same for
every model, because not every model server reports its own count.
"""
from __future__ import annotations

import contextvars
import hashlib
import json
import os
import secrets
import tempfile
import threading
import time
from pathlib import Path

PREFIX = 'ts_'
DEFAULT_MONTHLY_TOKENS = 1_000_000
DEFAULT_MAX_KEYS = 5
CURRENT: contextvars.ContextVar = contextvars.ContextVar('tracescript_account', default=None)


class QuotaExceeded(RuntimeError):
    """This month's tokens are used up. Not a ValueError, so the writer stops at once instead of asking again."""


def _hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def _month(now: float | None = None) -> str:
    return time.strftime('%Y-%m', time.gmtime(now if now is not None else time.time()))


def estimate_tokens(*texts: str) -> int:
    return max(1, sum(len(t or '') for t in texts) // 4)


class KeyStore:
    """Keys and usage in one JSON document. Thread-safe. `path` keeps it on disk; `on_change(document)` is called after
    every change (with the lock released), for example to copy it to a Hugging Face dataset."""

    def __init__(self, path: str | Path | None = None, *, monthly_tokens: int = DEFAULT_MONTHLY_TOKENS,
                 max_keys: int = DEFAULT_MAX_KEYS, total_tokens: int | None = None, document: dict | None = None,
                 on_change=None):
        self.path = Path(path) if path else None
        self.monthly_tokens, self.max_keys, self.total_tokens = monthly_tokens, max_keys, total_tokens
        self.on_change, self.lock = on_change, threading.RLock()
        if document is None and self.path and self.path.exists():
            document = json.loads(self.path.read_text(encoding='utf-8'))
        self.data = document or {}
        for part in ('keys', 'usage', 'limits'):
            self.data.setdefault(part, {})
        self.data.setdefault('version', 1)

    # --- keys
    def create(self, user: str, name: str = '') -> tuple[str, dict]:
        user = str(user).strip()
        if not user:
            raise ValueError('a key needs a user')
        with self.lock:
            if len(self.keys(user)) >= self.max_keys:
                raise ValueError(f'{user} already has {self.max_keys} keys: revoke one first')
            key = PREFIX + secrets.token_urlsafe(32)
            record = {'id': secrets.token_hex(6), 'user': user, 'name': str(name)[:60], 'created': int(time.time()),
                      'last4': key[-4:], 'revoked': None, 'last_used': None}
            self.data['keys'][_hash(key)] = record
        self._changed()
        return key, dict(record)

    def keys(self, user: str, include_revoked: bool = False) -> list[dict]:
        with self.lock:
            found = [dict(r) for r in self.data['keys'].values() if r['user'] == user and (include_revoked or not r['revoked'])]
        return sorted(found, key=lambda r: r['created'])

    def revoke(self, user: str, key_id: str) -> bool:
        with self.lock:
            record = next((r for r in self.data['keys'].values() if r['id'] == key_id and r['user'] == user), None)
            if record is None or record['revoked']:
                return False
            record['revoked'] = int(time.time())
        self._changed()
        return True

    def revoke_all(self, user: str) -> int:
        with self.lock:
            live = [r for r in self.data['keys'].values() if r['user'] == user and not r['revoked']]
            for record in live:
                record['revoked'] = int(time.time())
        if live:
            self._changed()
        return len(live)

    def verify(self, key: str | None) -> dict | None:
        if not key or not str(key).startswith(PREFIX):
            return None
        with self.lock:
            record = self.data['keys'].get(_hash(str(key)))
            if not record or record['revoked']:
                return None
            record['last_used'] = int(time.time())
            return {'user': record['user'], 'key_id': record['id']}

    # --- usage
    def limit(self, user: str) -> int:
        return int(self.data['limits'].get(user, self.monthly_tokens))

    def set_limit(self, user: str, tokens: int | None) -> None:
        with self.lock:
            if tokens is None:
                self.data['limits'].pop(user, None)
            else:
                self.data['limits'][user] = int(tokens)
        self._changed()

    def _used(self, user: str) -> int:
        row = self.data['usage'].get(user) or {}
        return int(row.get('tokens', 0)) if row.get('month') == _month() else 0

    def usage(self, user: str) -> dict:
        with self.lock:
            used, limit = self._used(user), self.limit(user)
        return {'month': _month(), 'used': used, 'limit': limit, 'left': max(0, limit - used)}

    def _total(self) -> int:
        return sum(self._used(user) for user in self.data['usage'])

    def require(self, user: str) -> None:
        """Raise QuotaExceeded when the user, or the whole server, has no tokens left this month."""
        with self.lock:
            if self._used(user) >= self.limit(user):
                raise QuotaExceeded(f'this month\'s {self.limit(user):,} tokens are used up; they renew on the 1st (UTC)')
            if self.total_tokens is not None and self._total() >= self.total_tokens:
                raise QuotaExceeded('this server has used its tokens for the month; try again on the 1st (UTC)')

    def charge(self, user: str, tokens: int) -> None:
        with self.lock:
            row = self.data['usage'].get(user)
            if not row or row.get('month') != _month():
                row = self.data['usage'][user] = {'month': _month(), 'tokens': 0}
            row['tokens'] += int(tokens)
        self._changed(urgent=False)

    # --- persistence
    def document(self) -> dict:
        with self.lock:
            return json.loads(json.dumps(self.data))

    def _changed(self, urgent: bool = True) -> None:
        if self.path:
            with self.lock:
                text = json.dumps(self.data, indent=1)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            handle, temporary = tempfile.mkstemp(dir=self.path.parent, prefix='.keys-')
            with os.fdopen(handle, 'w', encoding='utf-8') as out:
                out.write(text)
            os.replace(temporary, self.path)
        if self.on_change:
            self.on_change(self.document(), urgent)


def bearer(headers, query: str = '') -> str:
    """The key a request carries: "Authorization: Bearer <key>", or ?key=<key> for clients that only take a URL."""
    from urllib.parse import parse_qs
    given = (headers.get('Authorization') or headers.get('authorization') or '').strip()
    if given.lower().startswith('bearer '):
        return given[7:].strip()
    return (parse_qs(query).get('key') or [''])[0]


def metered(store: KeyStore, model, account=None):
    """A model that checks and charges the budget of `account`, or of the account in CURRENT (set by the server for the
    request being answered). Without an account it refuses to run."""
    from tracescript.scriptkit import load_model
    loaded = {}

    def generate(prompt: dict) -> str:
        who = account or CURRENT.get()
        if not who:
            raise RuntimeError('this server needs an API key')
        store.require(who['user'])
        if 'model' not in loaded:
            loaded['model'] = load_model(model)
        reply = loaded['model'](prompt)
        store.charge(who['user'], estimate_tokens(prompt.get('system', ''), prompt.get('user', ''), reply))
        return reply

    generate.model_id = str(model)
    return generate
