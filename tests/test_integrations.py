import json
import zipfile
from pathlib import Path

import pytest

import tracescript
from tracescript import server

ROOT = Path(__file__).resolve().parent.parent
TOOLS = {'plan_story', 'write_script', 'story_graph', 'render_script', 'check_script', 'check_page', 'list_models'}


def test_openapi_lists_every_route_with_an_operation_id():
    spec = server.openapi('https://example.org')
    assert spec['openapi'].startswith('3.1') and spec['servers'] == [{'url': 'https://example.org'}]
    ops = {op['operationId'] for path in spec['paths'].values() for op in path.values()}
    assert ops == {'writeScript', 'planStory', 'renderScript', 'checkScript', 'checkPage', 'listModels'}
    committed = json.loads((ROOT / 'docs' / 'openapi.json').read_text())
    assert committed == server.openapi(), 'docs/openapi.json is stale: regenerate it from tracescript.server.openapi()'


def test_plugin_manifests_agree_on_version_and_command():
    version = tracescript.__version__
    claude = json.loads((ROOT / '.claude-plugin' / 'plugin.json').read_text())
    gemini = json.loads((ROOT / 'gemini-extension.json').read_text())
    desktop = json.loads((ROOT / 'integrations' / 'claude-desktop' / 'manifest.json').read_text())
    assert claude['version'] == gemini['version'] == desktop['version'] == version
    for entry in (claude['mcpServers']['tracescript'], gemini['mcpServers']['tracescript'], desktop['server']['mcp_config']):
        assert entry['command'] == 'uv' and entry['args'][-2:] == ['tracescript', 'mcp'] and '--extra' in entry['args']
    assert {tool['name'] for tool in desktop['tools']} == TOOLS
    for key in ('model', 'openai_api_key', 'gemini_api_key', 'anthropic_api_key'):
        assert key in claude['userConfig'] and key in desktop['user_config']


def test_the_claude_desktop_bundle_holds_the_package(tmp_path, monkeypatch):
    import runpy
    import sys
    monkeypatch.setattr(sys, 'argv', ['build_mcpb.py'])
    with pytest.raises(SystemExit) as done:
        runpy.run_path(str(ROOT / 'scripts' / 'build_mcpb.py'), run_name='__main__')
    assert done.value.code == 0
    with zipfile.ZipFile(ROOT / 'dist' / f'tracescript-{tracescript.__version__}.mcpb') as bundle:
        names = set(bundle.namelist())
        assert {'manifest.json', 'icon.png', 'pyproject.toml', 'src/tracescript/mcp_server.py'} <= names
        assert not any('__pycache__' in name for name in names)


def test_the_remote_mcp_server_needs_its_token(monkeypatch):
    pytest.importorskip('mcp')
    anyio = pytest.importorskip('anyio')
    from tracescript import mcp_server

    async def ok(scope, receive, send):
        await send({'type': 'http.response.start', 'status': 200, 'headers': []})
        await send({'type': 'http.response.body', 'body': b'ok'})
    app = mcp_server.guard(ok, 's3cret')

    async def status(headers=(), query=b''):
        sent = []
        async def send(message):
            sent.append(message)
        scope = {'type': 'http', 'method': 'POST', 'path': '/mcp', 'headers': list(headers), 'query_string': query}
        await app(scope, None, send)
        return sent[0]['status']

    async def go():
        return [await status(), await status([(b'authorization', b'Bearer wrong')]), await status(query=b'key=nope'),
                await status([(b'authorization', b'Bearer s3cret')]), await status(query=b'key=s3cret')]
    assert anyio.run(go) == [401, 401, 401, 200, 200]
    monkeypatch.delenv('TRACESCRIPT_MCP_TOKEN', raising=False)
    with pytest.raises(RuntimeError, match='TOKEN'):
        mcp_server.run('fake:x', 'streamable-http', '0.0.0.0', 0)


def test_mcp_tools_are_marked_read_only_for_chatgpt():
    pytest.importorskip('mcp')
    import anyio
    from tracescript import mcp_server

    async def go():
        return await mcp_server.build('fake:x').list_tools()
    for tool in anyio.run(go):
        hints = tool.annotations.model_dump(by_alias=True, exclude_none=True)
        assert hints['readOnlyHint'] is True and hints['destructiveHint'] is False
