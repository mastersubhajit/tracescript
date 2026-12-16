import json
import socket
import threading
import time
import urllib.error
import urllib.request

import pytest

from tracescript import keys, scriptkit, server
from test_tools import BRIEF, fake


@pytest.fixture(autouse=True)
def fake_provider():
    scriptkit.register('fake')(lambda name, **options: fake)


def test_keys_are_stored_hashed_and_can_be_revoked(tmp_path):
    store = keys.KeyStore(tmp_path / 'keys.json', max_keys=2)
    key, record = store.create('mei', 'laptop')
    assert key.startswith('ts_') and key not in (tmp_path / 'keys.json').read_text()
    assert store.verify(key) == {'user': 'mei', 'key_id': record['id']}
    assert store.verify('ts_nope') is None and store.verify('') is None and store.verify(None) is None
    store.create('mei')
    with pytest.raises(ValueError, match='revoke one'):
        store.create('mei')
    assert not store.revoke('ren', record['id'])                # only the owner can revoke
    assert store.revoke('mei', record['id']) and store.verify(key) is None
    again = keys.KeyStore(tmp_path / 'keys.json')                # survives a restart
    assert [r['name'] for r in again.keys('mei', include_revoked=True)] == ['laptop', '']
    assert again.revoke_all('mei') == 1 and again.keys('mei') == []


def test_budgets_are_monthly_and_per_user(tmp_path):
    store = keys.KeyStore(monthly_tokens=100, total_tokens=150)
    store.charge('mei', 99)
    store.require('mei')
    store.charge('mei', 5)
    with pytest.raises(keys.QuotaExceeded, match='used up'):
        store.require('mei')
    store.set_limit('mei', 1000)
    assert store.usage('mei')['left'] == 896
    store.charge('ren', 60)
    with pytest.raises(keys.QuotaExceeded, match='server'):
        store.require('ren')                                     # the whole server's cap
    store.data['usage']['mei']['month'] = '1999-01'              # a new month starts from zero
    assert store.usage('mei')['used'] == 0


def test_a_metered_model_charges_the_caller_and_stops_at_the_limit():
    store = keys.KeyStore(monthly_tokens=10**9)
    key, _ = store.create('mei')
    model = keys.metered(store, 'fake:x', store.verify(key))
    scriptkit.write(BRIEF, model, medium='manga', pages=1, characters=['mei'])
    used = store.usage('mei')['used']
    assert used > 0
    store.set_limit('mei', used)
    with pytest.raises(keys.QuotaExceeded):
        scriptkit.write(BRIEF, model, medium='manga', pages=1, characters=['mei'])
    with pytest.raises(RuntimeError, match='needs an API key'):
        keys.metered(store, 'fake:x')({'system': '', 'user': ''})


def _post(port, path, body, key=None, query=''):
    headers = {'Authorization': f'Bearer {key}'} if key else {}
    request = urllib.request.Request(f'http://127.0.0.1:{port}{path}{query}', json.dumps(body).encode(), headers)
    try:
        with urllib.request.urlopen(request) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read())


def test_the_json_api_takes_per_user_keys():
    store = keys.KeyStore(monthly_tokens=10**9)
    key, record = store.create('mei')
    httpd = server.make_server('127.0.0.1', 0, 'fake:x', store=store)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    port = httpd.server_address[1]
    try:
        assert _post(port, '/v1/plan', {'brief': BRIEF})[0] == 401
        assert _post(port, '/v1/plan', {'brief': BRIEF}, 'ts_wrong')[0] == 401
        assert _post(port, '/v1/plan', {'brief': BRIEF}, query=f'?key={key}')[0] == 200
        status, body = _post(port, '/v1/write', {'brief': BRIEF, 'pages': 1, 'characters': ['mei']}, key)
        assert status == 200 and body['script']['pages']
        with urllib.request.urlopen(urllib.request.Request(f'http://127.0.0.1:{port}/v1/usage',
                                                           headers={'Authorization': f'Bearer {key}'})) as response:
            used = json.loads(response.read())['used']
        assert used > 0
        assert _post(port, '/v1/write', {'brief': BRIEF, 'model': 'fake:other'}, key)[0] == 400
        store.set_limit('mei', used)
        assert _post(port, '/v1/write', {'brief': BRIEF, 'pages': 1, 'characters': ['mei']}, key)[0] == 429
        store.revoke('mei', record['id'])
        assert _post(port, '/v1/plan', {'brief': BRIEF}, key)[0] == 401
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_the_remote_mcp_server_charges_the_key_in_use():
    pytest.importorskip('mcp')
    uvicorn = pytest.importorskip('uvicorn')
    import anyio
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client
    from tracescript import mcp_server

    store = keys.KeyStore(monthly_tokens=10**9)
    key, _ = store.create('mei')
    with socket.socket() as probe:
        probe.bind(('127.0.0.1', 0))
        port = probe.getsockname()[1]
    web = uvicorn.Server(uvicorn.Config(mcp_server.http_app('fake:x', store=store), port=port, log_level='error'))
    threading.Thread(target=web.run, daemon=True).start()
    for _ in range(100):
        if web.started:
            break
        time.sleep(0.05)

    async def go():
        async with streamable_http_client(f'http://127.0.0.1:{port}/mcp?key={key}') as streams:
            async with ClientSession(streams[0], streams[1]) as session:
                await session.initialize()
                return await session.call_tool('write_script', {'brief': BRIEF, 'pages': 1, 'characters': ['mei']})
    try:
        result = anyio.run(go)
        assert not result.model_dump(by_alias=True)['isError'], result
        assert store.usage('mei')['used'] > 0
    finally:
        web.should_exit = True
