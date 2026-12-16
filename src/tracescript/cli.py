"""Command line: tracescript write | verify | draw | serve | mcp | tools | call."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from tracescript import render, scriptkit, scriptwriter


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog='tracescript', description='Chronological, non-linear stories as comic and manga scripts.')
    commands = parser.add_subparsers(dest='command', required=True)
    write = commands.add_parser('write', help='write a script from a brief or a screenplay')
    write.add_argument('input', help='a text file, or - for standard input')
    write.add_argument('--model', required=True, help='ollama:NAME, hf:PATH, openai:NAME, gemini:NAME or anthropic:NAME')
    write.add_argument('--medium', choices=sorted(scriptwriter.MEDIA), default='manga')
    write.add_argument('--pages', type=int, help='default: follows the length of the story')
    write.add_argument('--characters', default='', help='comma separated names; default: the model finds them')
    write.add_argument('--describe', action='append', default=[], metavar='NAME=LOOKS', help='how a character looks and behaves')
    write.add_argument('--structure', choices=scriptwriter.STRUCTURES, default='auto')
    write.add_argument('--drafts', type=int, default=1)
    write.add_argument('--out', type=Path, default=Path('script'), help='output folder')
    for name, about in (('verify', 'check a saved script against its brief'), ('draw', 'draw page thumbnails of a saved script')):
        command = commands.add_parser(name, help=about)
        command.add_argument('scripts', type=Path, help='a scripts.jsonl file')
        if name == 'draw':
            command.add_argument('--out', type=Path, default=Path('pages'))
    serve = commands.add_parser('serve', help='run the JSON HTTP API (see tracescript.server)')
    serve.add_argument('--host', default='127.0.0.1')
    serve.add_argument('--port', type=int, default=8765)
    serve.add_argument('--model', help='the model requests write with')
    serve.add_argument('--allow-any-model', action='store_true', help='let each request name its own model')
    mcp = commands.add_parser('mcp', help='run the MCP server for assistants (needs tracescript[mcp])')
    mcp.add_argument('--model', help='default: TRACESCRIPT_MODEL')
    mcp.add_argument('--transport', choices=('stdio', 'streamable-http', 'sse'), default='stdio')
    mcp.add_argument('--host', default='127.0.0.1')
    mcp.add_argument('--port', type=int, default=8766)
    tools = commands.add_parser('tools', help='print the tools as function-calling schemas for any model API')
    tools.add_argument('--format', choices=('openai', 'responses', 'anthropic', 'gemini', 'mcp'), default='openai')
    call = commands.add_parser('call', help='run one tool with JSON arguments and print the JSON result')
    call.add_argument('name', help='plan_story, write_script, story_graph, render_script, check_script or list_models')
    call.add_argument('arguments', nargs='?', default='{}', help='a JSON object, or - for standard input')
    call.add_argument('--model', help='default: TRACESCRIPT_MODEL')
    args = parser.parse_args(argv)

    try:
        if args.command == 'serve':
            from tracescript import server
            server.serve(args.host, args.port, args.model, args.allow_any_model)
            return 0
        if args.command in ('tools', 'call'):
            from tracescript import tools as toolkit
            if args.command == 'tools':
                print(json.dumps(toolkit.schemas(args.format), indent=2, ensure_ascii=False))
            else:
                given = sys.stdin.read() if args.arguments == '-' else args.arguments
                print(json.dumps(toolkit.call(args.name, given, args.model), indent=2, ensure_ascii=False))
            return 0
        if args.command == 'mcp':
            from tracescript import mcp_server
            mcp_server.run(args.model, args.transport, args.host, args.port)
            return 0
        if args.command == 'write':
            brief = sys.stdin.read() if args.input == '-' else Path(args.input).read_text(encoding='utf-8')
            characters = [c.strip() for c in args.characters.split(',') if c.strip()]
            script = scriptkit.write(brief, args.model, medium=args.medium, pages=args.pages, characters=characters,
                                     structure=args.structure, drafts=args.drafts,
                                     descriptions=dict(d.split('=', 1) for d in args.describe if '=' in d))
            args.out.mkdir(parents=True, exist_ok=True)
            scriptkit.save_scripts([script], args.out / 'scripts.jsonl')
            (args.out / 'script.md').write_text(scriptwriter.to_screenplay(script), encoding='utf-8')
            scriptkit.visualize([script], args.out / 'script.html')
            render.save_pages(script, args.out / 'pages')
            print(f'{len(script["pages"])} pages written to {args.out}')
            return 0
        scripts = scriptkit.load_scripts(args.scripts)
        if args.command == 'draw':
            for i, script in enumerate(scripts, 1):
                render.save_pages(script, args.out / str(i) if len(scripts) > 1 else args.out)
            print(f'pages drawn in {args.out}')
            return 0
        problems = [f'script {i}: {p}' for i, script in enumerate(scripts, 1) for p in scriptkit.verify(script)]
        print('\n'.join(problems) or f'{len(scripts)} script(s) verified')
        return 1 if problems else 0
    except (ValueError, OSError, RuntimeError) as error:
        print(f'error: {error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
