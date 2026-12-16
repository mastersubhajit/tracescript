"""tracescript as an MCP server: `tracescript mcp` (needs `pip install "tracescript[mcp]"`).

An assistant such as Claude Desktop, Claude Code or any MCP client can then plan a non-linear story, write it as a paged
comic or manga script, read its story-time graph, and render it as a screenplay or a storyboard.

    {"mcpServers": {"tracescript": {"command": "tracescript", "args": ["mcp", "--model", "ollama:gemma3"]}}}

The model is the server's (--model, or TRACESCRIPT_MODEL). Tools that only read a brief or a script need no model.

For ChatGPT, Claude or Gemini on the web, run it as a remote server: `tracescript mcp --transport streamable-http --host 0.0.0.0`
behind HTTPS. It then needs TRACESCRIPT_MCP_TOKEN, given by the client as "Authorization: Bearer <token>" or, for apps whose
connector form only takes a URL, as https://your.host/mcp?key=<token>. See docs/integrations.md.
"""
from __future__ import annotations

import hmac
import json
import os
from typing import Literal
from urllib.parse import parse_qs

from tracescript import __version__, api

MAX_BRIEF = 60_000
INSTRUCTIONS = ('tracescript writes chronological, non-linear stories as paged comic and manga scripts. Story time '
                '(now, past, future, meanwhile, dream, loop) is planned per panel, and every panel records how it relates in '
                'time to an earlier one. Call plan_story first to see the times a brief moves through, then write_script. '
                'Scripts are JSON objects: pass the one write_script returned to the other tools unchanged.')


def _load(script) -> dict:
    return json.loads(script) if isinstance(script, str) else script


def build(model: str | None = None):
    """The MCP server object, with its tools registered (mcp SDK 2.x; FastMCP from 1.x is tried as a fallback)."""
    try:
        from mcp.server import MCPServer as Server
    except ImportError:
        try:
            from mcp.server.fastmcp import FastMCP as Server
        except ImportError as error:
            raise RuntimeError('the MCP server needs the mcp package: pip install "tracescript[mcp]"') from error
    from mcp.types import ToolAnnotations

    model = model or os.environ.get('TRACESCRIPT_MODEL')
    server = Server('tracescript', instructions=INSTRUCTIONS, log_level='WARNING')
    reads = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)    # no confirmation needed
    writes = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=True)     # calls the model, changes nothing

    @server.tool(annotations=reads)
    def plan_story(brief: str) -> dict:
        """Read a brief without any model: its sentences and quoted lines with character offsets, the story times it
        moves through (now, past, future, meanwhile, dream, loop) and the page count a script would get."""
        return api.plan(brief)

    @server.tool(annotations=writes)
    def write_script(brief: str, medium: Literal['manga', 'comic'] = 'manga', pages: int | None = None,
                     characters: list[str] | None = None,
                     structure: Literal['auto', 'linear', 'flashback', 'cold_open', 'crosscut', 'dream', 'time_loop'] = 'auto',
                     descriptions: dict[str, str] | None = None,
                     output: Literal['script', 'screenplay', 'storyboard', 'graph'] = 'script') -> dict:
        """Use this to write a story brief or a screenplay as a paged comic or manga script that keeps its timeline:
        flashbacks, flash-forwards, parallel scenes, dreams and loops are planned per panel. Leave pages and characters out
        to let tracescript choose. output: script (the JSON other tools take), screenplay, storyboard or graph."""
        if model is None:
            raise ValueError('this server has no model: start it with --model or set TRACESCRIPT_MODEL')
        if len(brief) > MAX_BRIEF:
            raise ValueError(f'the brief is over {MAX_BRIEF} characters')
        script = api.write(brief, model, medium=medium, pages=pages, characters=characters, structure=structure,
                           descriptions=descriptions)
        return {'script': script} if output == 'script' else {'script': script, output: api.render(script, output)}

    @server.tool(annotations=reads)
    def story_graph(script: dict | str) -> dict:
        """The script's story time as a graph: panels in reading order, and time edges (NEXT, FLASHBACK, FLASHFORWARD,
        CONCURRENT, PERSPECTIVE) from each panel to the earlier one it is placed against, with the evidence."""
        return api.story_graph(_load(script))

    @server.tool(annotations=reads)
    def render_script(script: dict | str, format: Literal['screenplay', 'storyboard', 'graph'] = 'screenplay') -> dict:
        """Render a script as screenplay text, storyboard JSON (per-panel prompts, cast, lettering, layout) or the graph."""
        return {format: api.render(_load(script), format)}

    @server.tool(annotations=reads)
    def check_script(script: dict | str) -> dict:
        """Check a script still holds against its brief and summarise it: pages, panels, story times, lines kept verbatim."""
        return api.check(_load(script))

    @server.tool(annotations=reads)
    def list_models() -> dict:
        """The model prefixes this install knows and the model this server writes with."""
        return {'prefixes': api.models(), 'model': model, 'version': __version__}

    return server


def guard(app, token: str):
    """ASGI wrapper: every HTTP request must carry the token, as a bearer header or as ?key=. Lifespan events pass."""
    async def guarded(scope, receive, send):
        if scope['type'] == 'http':
            headers = dict(scope.get('headers') or [])
            given = headers.get(b'authorization', b'').decode('latin-1')
            key = parse_qs(scope.get('query_string', b'').decode('latin-1')).get('key', [''])[0]
            if not (hmac.compare_digest(given.encode(), f'Bearer {token}'.encode()) or hmac.compare_digest(key.encode(), token.encode())):
                body = b'{"error": "missing or wrong token"}'
                await send({'type': 'http.response.start', 'status': 401,
                            'headers': [(b'content-type', b'application/json'), (b'www-authenticate', b'Bearer')]})
                await send({'type': 'http.response.body', 'body': body})
                return
        await app(scope, receive, send)
    return guarded


def http_app(model: str | None = None, host: str = '127.0.0.1'):
    """The remote (streamable HTTP, stateless) app at /mcp, behind the token when TRACESCRIPT_MCP_TOKEN is set."""
    server = build(model)
    try:
        app = server.streamable_http_app(stateless_http=True, host=host)          # mcp 2.x
    except TypeError:                                                           # mcp 1.x keeps these in settings
        server.settings.stateless_http, server.settings.host = True, host
        app = server.streamable_http_app()
    token = os.environ.get('TRACESCRIPT_MCP_TOKEN', '')
    return guard(app, token) if token else app


def run(model: str | None = None, transport: str = 'stdio', host: str = '127.0.0.1', port: int = 8766) -> None:
    if transport == 'stdio':
        build(model).run()
        return
    if host not in ('127.0.0.1', 'localhost', '::1') and not os.environ.get('TRACESCRIPT_MCP_TOKEN'):
        raise RuntimeError('set TRACESCRIPT_MCP_TOKEN before serving MCP on a non-local address')
    import uvicorn
    print(f'tracescript MCP on http://{host}:{port}/mcp  (model: {model or os.environ.get("TRACESCRIPT_MODEL") or "none"})', flush=True)
    uvicorn.run(http_app(model, host), host=host, port=port, log_level='warning', proxy_headers=True, forwarded_allow_ips='*')
