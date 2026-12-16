import json
from pathlib import Path

import pytest

from tracescript import cli, scriptkit
from tracescript import tools as tt
from test_tools import BRIEF, fake

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def fake_provider(monkeypatch):
    scriptkit.register('fake')(lambda name, **options: fake)
    monkeypatch.delenv('TRACESCRIPT_MODEL', raising=False)


def _keys(value):
    if isinstance(value, dict):
        return set(value) | {k for v in value.values() for k in _keys(v)}
    if isinstance(value, list):
        return {k for v in value for k in _keys(v)}
    return set()


def test_every_format_names_every_tool():
    for format in tt.FORMATS:
        listed = tt.schemas(format)
        listed = listed['function_declarations'] if format == 'gemini' else listed
        names = [t.get('name') or t['function']['name'] for t in listed]
        assert names == tt.NAMES, format
    assert 'additionalProperties' not in _keys(tt.schemas('gemini'))
    assert all(t['type'] == 'function' for t in tt.schemas('openai'))
    with pytest.raises(ValueError):
        tt.schemas('cobol')


def test_committed_schemas_match_the_code():
    for format in tt.FORMATS:
        committed = json.loads((ROOT / 'docs' / 'tools' / f'{format}.json').read_text())
        assert committed == tt.schemas(format), f'regenerate docs/tools/{format}.json with tracescript tools --format {format}'


def test_a_model_can_call_every_tool_with_json_text():
    written = tt.call('write_script', json.dumps({'brief': BRIEF, 'pages': 1, 'characters': ['mei'], 'output': 'graph'}), 'fake:x')
    script = written['script']
    assert written['graph']['nodes'] and tt.call('story_graph', {'script': script}) == written['graph']
    assert 'You knew.' in tt.call('render_script', {'script': json.dumps(script)})['screenplay']
    assert tt.call('check_script', {'script': script})['ok']
    assert tt.call('plan_story', {'brief': BRIEF})['quotes'] == ['You knew.']
    assert 'fake' in tt.call('list_models', '')['prefixes']


def test_bad_calls_get_messages_a_model_can_act_on():
    for name, args, message in [('nope', {}, 'unknown tool'), ('plan_story', {}, 'missing argument'),
                                ('write_script', {'brief': BRIEF}, 'no model'),
                                ('story_graph', {'script': {'x': 1}}, 'write_script returned'),
                                ('plan_story', '[1]', 'JSON object')]:
        with pytest.raises(ValueError, match=message):
            tt.call(name, args)
    with pytest.raises(ValueError, match='unknown arguments'):
        tt.call('write_script', {'brief': BRIEF, 'temperature': 2}, 'fake:x')


def test_the_command_line_prints_schemas_and_runs_a_tool(capsys):
    assert cli.main(['tools', '--format', 'anthropic']) == 0
    assert [t['name'] for t in json.loads(capsys.readouterr().out)] == tt.NAMES
    assert cli.main(['call', 'plan_story', json.dumps({'brief': BRIEF})]) == 0
    assert json.loads(capsys.readouterr().out)['quotes'] == ['You knew.']
    assert cli.main(['call', 'write_script', json.dumps({'brief': BRIEF})]) == 1


def test_the_mcp_server_takes_the_same_arguments():
    pytest.importorskip('mcp')
    import anyio
    from tracescript import mcp_server

    async def go():
        return await mcp_server.build('fake:x').list_tools()
    served = {t.name: set(t.model_dump(by_alias=True)['inputSchema']['properties']) for t in anyio.run(go)}
    assert served == {tool['name']: set(tool['parameters']['properties']) for tool in tt.TOOLS}
