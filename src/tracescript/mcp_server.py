"""tracescript as an MCP server: `tracescript mcp` (needs `pip install "tracescript[mcp]"`).

An assistant such as Claude Desktop, Claude Code or any MCP client can then plan a non-linear story, write it as a paged
comic or manga script, read its story-time graph, and render it as a screenplay or a storyboard.

    {"mcpServers": {"tracescript": {"command": "tracescript", "args": ["mcp", "--model", "ollama:gemma3"]}}}

The model is the server's (--model, or TRACESCRIPT_MODEL). Tools that only read a brief or a script need no model.
"""
from __future__ import annotations

import json
import os

from tracescript import __version__, api

INSTRUCTIONS = ('tracescript writes chronological, non-linear stories as paged comic and manga scripts. Story time '
                '(now, past, future, meanwhile, dream, loop) is planned per panel, and every panel records how it relates in '
                'time to an earlier one. Call plan_story first to see the times a brief moves through, then write_script. '
                'Scripts are JSON objects: pass the one write_script returned to the other tools unchanged.')


def _load(script) -> dict:
    return json.loads(script) if isinstance(script, str) else script


def build(model: str | None = None):
    """The MCP server object, with its tools registered. Works with the mcp SDK's MCPServer (2.x) or FastMCP (1.x)."""
    try:
        from mcp.server import MCPServer as Server
    except ImportError:
        try:
            from mcp.server.fastmcp import FastMCP as Server
        except ImportError as error:
            raise RuntimeError('the MCP server needs the mcp package: pip install "tracescript[mcp]"') from error
    model = model or os.environ.get('TRACESCRIPT_MODEL')
    server = Server('tracescript', instructions=INSTRUCTIONS)

    @server.tool()
    def plan_story(brief: str) -> dict:
        """Read a brief without any model: its sentences and quoted lines with character offsets, the story times it
        moves through (now, past, future, meanwhile, dream, loop) and the page count a script would get."""
        return api.plan(brief)

    @server.tool()
    def write_script(brief: str, medium: str = 'manga', pages: int | None = None, characters: list[str] | None = None,
                     structure: str = 'auto', descriptions: dict[str, str] | None = None, output: str = 'script') -> dict:
        """Write a brief or a screenplay as a paged comic or manga script, keeping its timeline: flashbacks, flash-forwards,
        parallel scenes and loops are planned per panel. medium: manga, comic, webtoon or graphic_novel. structure: auto,
        kishotenketsu, three_act and others. output: script (the JSON), screenplay, storyboard or graph."""
        if model is None:
            raise ValueError('this server has no model: start it with --model or set TRACESCRIPT_MODEL')
        script = api.write(brief, model, medium=medium, pages=pages, characters=characters, structure=structure,
                           descriptions=descriptions)
        return {'script': script} if output == 'script' else {'script': script, output: api.render(script, output)}

    @server.tool()
    def story_graph(script: dict | str) -> dict:
        """The script's story time as a graph: panels in reading order, and time edges (NEXT, FLASHBACK, FLASHFORWARD,
        CONCURRENT, PERSPECTIVE) from each panel to the earlier one it is placed against, with the evidence."""
        return api.story_graph(_load(script))

    @server.tool()
    def render_script(script: dict | str, format: str = 'screenplay') -> dict:
        """Render a script as screenplay text, storyboard JSON (per-panel prompts, cast, lettering, layout) or the graph."""
        return {format: api.render(_load(script), format)}

    @server.tool()
    def check_script(script: dict | str) -> dict:
        """Check a script still holds against its brief and summarise it: pages, panels, story times, lines kept verbatim."""
        return api.check(_load(script))

    @server.tool()
    def list_models() -> dict:
        """The model prefixes this install knows and the model this server writes with."""
        return {'prefixes': api.models(), 'model': model, 'version': __version__}

    return server


def run(model: str | None = None, transport: str = 'stdio', host: str = '127.0.0.1', port: int = 8766) -> None:
    server = build(model)
    if transport == 'stdio':
        server.run()
    else:
        server.run(transport=transport, host=host, port=port)
