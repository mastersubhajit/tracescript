import json
import threading
import urllib.error
import urllib.request

import pytest

import tracescript
from tracescript import api, scriptkit, server
from test_tools import BRIEF, fake

TIMED = 'Mei opens the trunk. Ten years earlier, Ren hid the letter there. Mei says "You knew."'


@pytest.fixture
def script():
    return scriptkit.write(BRIEF, fake, medium='manga', pages=1, characters=['mei'])


@pytest.fixture(autouse=True)
def fake_provider():
    scriptkit.register('fake')(lambda name, **options: fake)


def test_plan_reads_story_times_without_a_model():
    plan = tracescript.plan(TIMED)
    assert 'past' in plan['times'] and 'now' in plan['times']
    assert plan['quotes'] == ['You knew.'] and plan['pages'] >= 1
    assert all(TIMED[a['start']:a['end']] == a['text'] for a in plan['anchors'])


def test_story_graph_has_every_panel_and_points_time_edges_backwards(script):
    graph = tracescript.story_graph(script)
    ids = [node['id'] for node in graph['nodes']]
    assert ids == [f'page_0_p{i}' for i in range(4)]
    assert sum(edge['kind'] == 'reads_next' for edge in graph['edges']) == len(ids) - 1
    for edge in graph['edges']:
        if edge['kind'] == 'time':
            assert ids.index(edge['from']) < ids.index(edge['to']) and edge['relation'] and edge['evidence']


def test_render_gives_every_format_and_refuses_others(script):
    assert 'You knew.' in api.render(script, 'screenplay')
    assert api.render(script, 'graph') == api.story_graph(script)
    assert api.render(script, 'storyboard') == tracescript.to_storyboard(script)
    with pytest.raises(ValueError, match='format'):
        api.render(script, 'pdf')


def test_check_reports_a_good_script(script):
    result = tracescript.check(script)
    assert result['ok'] and result['problems'] == [] and result['report']


def test_write_refuses_unknown_settings_and_empty_briefs():
    with pytest.raises(ValueError, match='unknown settings'):
        api.write(BRIEF, 'fake:x', temperature=2)
    with pytest.raises(ValueError, match='empty'):
        api.write('  ', 'fake:x')
    script = api.write(BRIEF, 'fake:x', pages=1, characters=['mei'], paces={'1': 'steady'}, descriptions=None)
    assert scriptkit.verify(script) == []


@pytest.fixture
def http(monkeypatch):
    def start(token='', **options):
        monkeypatch.setenv('TRACESCRIPT_API_TOKEN', token)
        httpd = server.make_server('127.0.0.1', 0, **options)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        started.append(httpd)
        port = httpd.server_address[1]

        def call(path, body=None, headers=None):
            data = None if body is None else json.dumps(body).encode()
            request = urllib.request.Request(f'http://127.0.0.1:{port}{path}', data=data, headers=headers or {})
            try:
                with urllib.request.urlopen(request) as response:
                    return response.status, json.loads(response.read())
            except urllib.error.HTTPError as error:
                return error.code, json.loads(error.read())
        return call
    started = []
    yield start
    for httpd in started:
        httpd.shutdown()
        httpd.server_close()


def test_http_api_writes_plans_renders_and_checks(http):
    call = http(model='fake:x')
    assert call('/health')[1]['ok']
    assert 'fake' in call('/v1/models')[1]['prefixes']
    status, body = call('/v1/write', {'brief': BRIEF, 'pages': 1, 'characters': ['mei'], 'format': 'graph'})
    assert status == 200 and body['graph']['nodes']
    assert call('/v1/plan', {'brief': TIMED})[1]['quotes'] == ['You knew.']
    status, board = call('/v1/render', {'script': body['script'], 'format': 'storyboard'})
    assert status == 200 and board == {'storyboard': tracescript.to_storyboard(body['script'])}
    assert call('/v1/check', {'script': body['script']})[1]['ok']
    assert call('/v1/write', {'pages': 1})[0] == 400
    assert call('/v1/write', {'brief': BRIEF, 'temperature': 3})[0] == 400
    assert call('/v1/nothing', {})[0] == 404


def test_http_api_keeps_its_model_and_its_token(http):
    call = http(token='s3cret', model='fake:x')
    assert call('/health')[0] == 200
    assert call('/v1/plan', {'brief': BRIEF})[0] == 401
    assert call('/v1/plan', {'brief': BRIEF}, {'Authorization': 'Bearer wrong'})[0] == 401
    auth = {'Authorization': 'Bearer s3cret'}
    assert call('/v1/plan', {'brief': BRIEF}, auth)[0] == 200
    status, body = call('/v1/write', {'brief': BRIEF, 'model': 'ollama:other'}, auth)
    assert status == 400 and 'own model' in body['error']


def test_serve_refuses_a_public_address_without_a_token(monkeypatch):
    monkeypatch.delenv('TRACESCRIPT_API_TOKEN', raising=False)
    with pytest.raises(RuntimeError, match='TOKEN'):
        server.serve('0.0.0.0', 0, 'fake:x')


def test_mcp_server_lists_its_tools_and_writes(script):
    pytest.importorskip('mcp')
    import anyio
    from tracescript import mcp_server
    mcp = mcp_server.build('fake:x')

    async def go():
        names = {tool.name for tool in await mcp.list_tools()}
        assert names == {'plan_story', 'write_script', 'story_graph', 'render_script', 'check_script', 'check_page', 'list_models'}
        written = await mcp.call_tool('write_script', {'brief': BRIEF, 'pages': 1, 'characters': ['mei'], 'output': 'graph'})
        return written
    result = anyio.run(go)
    text = json.dumps(result, default=str)
    assert 'page_0_p0' in text
