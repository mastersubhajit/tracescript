"""Keep every request tracescript makes, the model's answer and what the checkers said about it, as JSON lines. Records from an
open model become fine-tuning data for a script model of your own:

    from tracescript import recorder, scriptkit
    with recorder.Recorder(scriptkit.load_model('hf:models/teacher'), 'calls.jsonl', source='Qwen/Qwen3.5-27B') as model:
        scriptkit.write(brief, model, medium='manga')
    rows = recorder.training_rows('calls.jsonl')          # chat messages, only answers the checkers accepted

Many hosted services forbid using their answers to train other models, so `training_rows` refuses records whose source is one of
them, whatever the caller asks. Record those for debugging only.
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

# Providers whose terms forbid training other models on their output. Matched against the start of `source`, case ignored.
NOT_FOR_TRAINING = ('anthropic', 'claude', 'openai', 'gpt', 'o1', 'o3', 'o4', 'gemini', 'google/gemini')


def trainable(source: str) -> bool:
    name = (source or '').strip().casefold()
    return bool(name) and not name.startswith(NOT_FOR_TRAINING)


class Recorder:
    """Wraps a generator. A record is written once its answer has been judged (scriptwriter._ask fills the prompt's `verdict`),
    that is when the same thread sends its next request or the recorder is closed. Safe to share between threads, as
    scriptkit.write_many does."""

    def __init__(self, generator, path, *, source: str, keep: str = 'all'):
        if keep not in ('all', 'accepted'):
            raise ValueError('keep is "all" or "accepted"')
        if not source:
            raise ValueError('name the model that answers in source, for example "Qwen/Qwen3.5-27B"')
        self.generator, self.path, self.source, self.keep = generator, Path(path), source, keep
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._pending, self._lock = {}, threading.Lock()      # thread id -> (record, verdict) not yet judged

    def __call__(self, prompt: dict) -> str:
        raw = self.generator(prompt)
        record = {'task': prompt.get('task', ''), 'source': self.source, 'attempt': prompt.get('attempt', 0),
                  'system': prompt['system'], 'user': prompt['user'], 'schema': prompt.get('schema'), 'answer': raw,
                  'time': round(time.time(), 3)}
        with self._lock:
            thread = threading.get_ident()
            self._flush(thread)
            self._pending[thread] = (record, prompt.get('verdict'))
        return raw

    def _flush(self, thread) -> None:
        if thread not in self._pending:
            return
        record, verdict = self._pending.pop(thread)
        verdict = verdict if isinstance(verdict, dict) and 'accepted' in verdict else None
        record.update(accepted=verdict['accepted'] if verdict else None, problems=(verdict or {}).get('problems', []),
                      gaps=(verdict or {}).get('gaps', []))
        if self.keep == 'accepted' and not record['accepted']:
            return
        with self.path.open('a', encoding='utf-8') as out:
            out.write(json.dumps(record, ensure_ascii=False) + '\n')

    def close(self) -> None:
        with self._lock:
            for thread in list(self._pending):
                self._flush(thread)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def load(path) -> list[dict]:
    return [json.loads(line) for line in Path(path).read_text(encoding='utf-8').splitlines() if line.strip()]


def training_rows(path, *, tasks=('director', 'outline', 'stage', 'letter', 'edit', 'speaker', 'talk', 'page'), allow_gaps: bool = False,
                  first_try_only: bool = False) -> list[dict]:
    """Chat-format rows ({"task", "messages": [system, user, assistant]}) from accepted records of trainable sources.
    Pages that passed the rules but fell short on craft (`gaps`) are left out unless `allow_gaps`; `first_try_only` also drops
    answers that repaired a rejected one."""
    rows = []
    for r in load(path):
        if not r.get('accepted') or r.get('task') not in tasks or not trainable(r.get('source', '')):
            continue
        if (r.get('gaps') and not allow_gaps) or (first_try_only and r.get('attempt', 0) % 100):
            continue
        rows.append({'task': r['task'], 'messages': [{'role': 'system', 'content': r['system']},
                                                     {'role': 'user', 'content': r['user']},
                                                     {'role': 'assistant', 'content': r['answer']}]})
    return rows
