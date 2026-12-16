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
import os
from typing import Literal

from tracescript import keys, tools

INSTRUCTIONS = ('tracescript writes chronological, non-linear stories as paged comic and manga scripts. Story time '
                '(now, past, future, meanwhile, dream, loop) is planned per panel, and every panel records how it relates in '
                'time to an earlier one. Call plan_story first to see the times a brief moves through, then write_script. '
                'Scripts are JSON objects: pass the one write_script returned to the other tools unchanged.')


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
        return tools.call('plan_story', {'brief': brief})

    @server.tool(annotations=writes)
    def write_script(brief: str, medium: Literal['manga', 'comic'] = 'manga', pages: int | None = None,
                     characters: list[str] | None = None,
                     structure: Literal['auto', 'linear', 'flashback', 'cold_open', 'crosscut', 'dream', 'time_loop'] = 'auto',
                     descriptions: dict[str, str] | None = None,
                     output: Literal['script', 'screenplay', 'storyboard', 'graph'] = 'script') -> dict:
        """Use this to write a story brief or a screenplay as a paged comic or manga script that keeps its timeline:
        flashbacks, flash-forwards, parallel scenes, dreams and loops are planned per panel. Leave pages and characters out
        to let tracescript choose. output: script (the JSON other tools take), screenplay, storyboard or graph."""
        return tools.call('write_script', {'brief': brief, 'medium': medium, 'pages': pages, 'characters': characters,
                                           'structure': structure, 'descriptions': descriptions, 'output': output}, model)

    @server.tool(annotations=reads)
    def story_graph(script: dict | str) -> dict:
        """The script's story time as a graph: panels in reading order, and time edges (NEXT, FLASHBACK, FLASHFORWARD,
        CONCURRENT, PERSPECTIVE) from each panel to the earlier one it is placed against, with the evidence."""
        return tools.call('story_graph', {'script': script})

    @server.tool(annotations=reads)
    def render_script(script: dict | str, format: Literal['screenplay', 'storyboard', 'graph'] = 'screenplay') -> dict:
        """Render a script as screenplay text, storyboard JSON (per-panel prompts, cast, lettering, layout) or the graph."""
        return tools.call('render_script', {'script': script, 'format': format})

    @server.tool(annotations=reads)
    def check_script(script: dict | str) -> dict:
        """Check a script still holds against its brief and summarise it: pages, panels, story times, lines kept verbatim."""
        return tools.call('check_script', {'script': script})

    @server.tool(annotations=reads)
    def check_page(script: dict | str, detections: dict, page: int = 1, size: list[float] | None = None,
                   lettered: bool = False) -> dict:
        """Read a drawn page back against its script from a detector's boxes (panel, character, balloon, text, face):
        panel, cast, lettering and shot checks per panel, a score and the problems."""
        return tools.call('check_page', {'script': script, 'detections': detections, 'page': page, 'size': size,
                                         'lettered': lettered})

    @server.tool(annotations=reads)
    def list_models() -> dict:
        """The model prefixes this install knows and the model this server writes with."""
        return tools.call('list_models', {}, model)

    return server


def guard(app, check, session_paths: tuple = ()):
    """ASGI wrapper: every HTTP request must carry a key, as a bearer header or as ?key=. `check` is the one shared token,
    or a function from a key to an account (tracescript.keys.KeyStore.verify), which is then set as keys.CURRENT for the
    request. Lifespan events pass. `session_paths` (SSE's /messages/) pass too: they only work with the random session id
    that an authorised /sse request was given."""
    async def guarded(scope, receive, send):
        if scope['type'] == 'http' and not scope.get('path', '').startswith(session_paths or ('\0',)):
            headers = {k.decode('latin-1').lower(): v.decode('latin-1') for k, v in scope.get('headers') or []}
            given = keys.bearer(headers, scope.get('query_string', b'').decode('latin-1'))
            account = check(given) if callable(check) else (
                {'user': 'token'} if given and hmac.compare_digest(given.encode(), str(check).encode()) else None)
            if account:
                keys.CURRENT.set(account)
            else:
                body = b'{"error": "missing, wrong or revoked key"}'
                await send({'type': 'http.response.start', 'status': 401,
                            'headers': [(b'content-type', b'application/json'), (b'www-authenticate', b'Bearer')]})
                await send({'type': 'http.response.body', 'body': body})
                return
        await app(scope, receive, send)
    guarded.inner = app                     # the MCP app, whose lifespan a host app must run when it mounts this one
    return guarded


def http_app(model=None, host: str = '127.0.0.1', transport: str = 'streamable-http', store=None, path: str = '/mcp'):
    """The remote app: streamable HTTP (stateless) at /mcp, or the older SSE transport at /sse. With a key store
    (tracescript.keys.KeyStore) every request needs one of its keys and each script is charged to that key's owner;
    otherwise TRACESCRIPT_MCP_TOKEN, when set, is the one key."""
    model = model or os.environ.get('TRACESCRIPT_MODEL')
    if store is not None and model:
        model = keys.metered(store, model)
    server = build(model)
    check = store.verify if store is not None else os.environ.get('TRACESCRIPT_MCP_TOKEN', '')
    if transport == 'sse':
        try:
            app = server.sse_app(host=host)
        except TypeError:
            server.settings.host = host
            app = server.sse_app()
        return guard(app, check, ('/messages/',)) if check else app
    try:
        app = server.streamable_http_app(stateless_http=True, host=host, streamable_http_path=path)  # mcp 2.x
    except TypeError:                                                           # mcp 1.x keeps these in settings
        server.settings.stateless_http, server.settings.host = True, host
        app = server.streamable_http_app()
    return guard(app, check) if check else app


def run(model: str | None = None, transport: str = 'stdio', host: str = '127.0.0.1', port: int = 8766,
        keys_path: str | None = None) -> None:
    if transport == 'stdio':
        build(model).run()
        return
    store = keys.KeyStore(keys_path) if keys_path else None
    if host not in ('127.0.0.1', 'localhost', '::1') and store is None and not os.environ.get('TRACESCRIPT_MCP_TOKEN'):
        raise RuntimeError('set TRACESCRIPT_MCP_TOKEN, or give --keys, before serving MCP on a non-local address')
    import uvicorn
    print(f'tracescript MCP on http://{host}:{port}/{"sse" if transport == "sse" else "mcp"}  '
          f'(model: {model or os.environ.get("TRACESCRIPT_MODEL") or "none"}{", per-user keys" if store else ""})', flush=True)
    uvicorn.run(http_app(model, host, transport, store), host=host, port=port, log_level='warning', proxy_headers=True,
                forwarded_allow_ips='*')
