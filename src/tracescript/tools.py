"""tracescript's tools as plain function-calling schemas, for any model or framework that calls tools, with or without MCP.

    import tracescript.tools as tt
    tools = tt.schemas('openai')            # also 'responses', 'anthropic', 'gemini', 'mcp'
    ...                                     # send them with your request; when the model calls one:
    result = tt.call(name, arguments)       # arguments as a dict or the JSON string the model sent

That covers OpenAI-compatible APIs (DeepSeek, Grok, Mistral, Qwen, Groq, Together, OpenRouter, Ollama, vLLM, llama.cpp,
LM Studio), Anthropic's, Gemini's and any agent framework that takes JSON-schema tools. `tracescript tools` prints the same
schemas, and `tracescript call NAME '{...}'` runs one tool from a shell. The MCP server serves these same tools.

The model that writes a script is tracescript's own (`model=` or TRACESCRIPT_MODEL), not the one calling the tool.
"""
from __future__ import annotations

import copy
import json
import os

from tracescript import __version__, api
from tracescript.scriptwriter import STRUCTURES

MAX_BRIEF = 60_000
FORMATS = ('openai', 'responses', 'anthropic', 'gemini', 'mcp')

_BRIEF = {'type': 'string', 'description': 'A few sentences or a screenplay. Lines in quotes are kept word for word.'}
_SCRIPT = {'type': 'object', 'description': 'A script exactly as write_script returned it.', 'additionalProperties': True}

TOOLS = [
    {'name': 'plan_story', 'read_only': True,
     'description': 'Use this first to read a story brief without any model: the story times it moves through (now, past, '
                    'future, meanwhile, dream, loop), its sentences and quoted lines with character offsets, and the page '
                    'count a script would get.',
     'parameters': {'type': 'object', 'properties': {'brief': _BRIEF}, 'required': ['brief']}},
    {'name': 'write_script', 'read_only': True,
     'description': 'Use this to write a story brief or a screenplay as a paged comic or manga script that keeps its '
                    'timeline: flashbacks, flash-forwards, parallel scenes, dreams and loops are planned per panel. Leave '
                    'pages and characters out to let tracescript choose. output: script (the JSON the other tools take), '
                    'screenplay, storyboard or graph.',
     'parameters': {'type': 'object', 'properties': {
         'brief': _BRIEF,
         'medium': {'type': 'string', 'enum': ['manga', 'comic'], 'description': 'manga reads right to left'},
         'pages': {'type': 'integer', 'minimum': 1, 'description': 'Leave out to follow the length of the story'},
         'characters': {'type': 'array', 'items': {'type': 'string'}, 'description': 'Leave out to let the model find the cast'},
         'structure': {'type': 'string', 'enum': list(STRUCTURES)},
         'descriptions': {'type': 'object', 'additionalProperties': {'type': 'string'},
                          'description': 'How each named character looks and behaves, by name'},
         'output': {'type': 'string', 'enum': ['script', 'screenplay', 'storyboard', 'graph']}},
         'required': ['brief']}},
    {'name': 'story_graph', 'read_only': True,
     'description': "The script's story time as a graph: panels in reading order, and time edges (NEXT, FLASHBACK, "
                    'FLASHFORWARD, CONCURRENT, PERSPECTIVE) from each panel to the earlier one it is placed against, with '
                    'the evidence.',
     'parameters': {'type': 'object', 'properties': {'script': _SCRIPT}, 'required': ['script']}},
    {'name': 'render_script', 'read_only': True,
     'description': 'Render a script as screenplay text, a storyboard (per-panel prompts, cast, lettering, layout) for an '
                    'image pipeline, or the story-time graph.',
     'parameters': {'type': 'object', 'properties': {
         'script': _SCRIPT, 'format': {'type': 'string', 'enum': ['screenplay', 'storyboard', 'graph']}},
         'required': ['script']}},
    {'name': 'check_script', 'read_only': True,
     'description': 'Check that a script still holds against its brief, and summarise it: pages, panels, story times, '
                    'lines kept word for word.',
     'parameters': {'type': 'object', 'properties': {'script': _SCRIPT}, 'required': ['script']}},
    {'name': 'check_page', 'read_only': True,
     'description': 'Use this after a page is drawn to read it back against its script: give the boxes a detector found '
                    '(panel, character, balloon, text, face; pixels with size, or 0..1) and get panel, cast, lettering and '
                    'shot checks per panel, a score and the problems.',
     'parameters': {'type': 'object', 'properties': {
         'script': _SCRIPT,
         'detections': {'type': 'object', 'description': 'Class name -> list of [x0, y0, x1, y1] boxes',
                        'additionalProperties': {'type': 'array', 'items': {'type': 'array', 'items': {'type': 'number'}}}},
         'page': {'type': 'integer', 'minimum': 1, 'description': 'Page number, from 1'},
         'size': {'type': 'array', 'items': {'type': 'number'}, 'description': '[width, height] when boxes are in pixels'},
         'lettered': {'type': 'boolean', 'description': 'true when the page was drawn with its lettering'}},
         'required': ['script', 'detections']}},
    {'name': 'list_models', 'read_only': True,
     'description': 'The model prefixes this install knows, and the model tracescript writes with.',
     'parameters': {'type': 'object', 'properties': {}}},
]
NAMES = [tool['name'] for tool in TOOLS]


def _strip(schema):
    """Gemini's function declarations take an OpenAPI subset: no additionalProperties, no minimum on integers."""
    if isinstance(schema, dict):
        return {k: _strip(v) for k, v in schema.items() if k not in ('additionalProperties', 'minimum')}
    if isinstance(schema, list):
        return [_strip(v) for v in schema]
    return schema


def schemas(format: str = 'openai') -> list | dict:
    """The tools in one platform's shape. openai: Chat Completions `tools` (also every OpenAI-compatible API); responses:
    the Responses API; anthropic: Messages `tools`; gemini: one `Tool` with function_declarations; mcp: tools/list."""
    if format not in FORMATS:
        raise ValueError(f'format must be one of {FORMATS}')
    out = []
    for tool in TOOLS:
        name, about, params = tool['name'], tool['description'], copy.deepcopy(tool['parameters'])
        out.append({'openai': lambda: {'type': 'function', 'function': {'name': name, 'description': about, 'parameters': params}},
                    'responses': lambda: {'type': 'function', 'name': name, 'description': about, 'parameters': params},
                    'anthropic': lambda: {'name': name, 'description': about, 'input_schema': params},
                    'gemini': lambda: {'name': name, 'description': about, 'parameters': _strip(params)},
                    'mcp': lambda: {'name': name, 'description': about, 'inputSchema': params,
                                    'annotations': {'readOnlyHint': tool['read_only'], 'destructiveHint': False}}}[format]())
    return {'function_declarations': out} if format == 'gemini' else out


def _script(value) -> dict:
    script = json.loads(value) if isinstance(value, str) else value
    if not isinstance(script, dict) or 'pages' not in script:
        raise ValueError('script must be the object write_script returned')
    return script


def call(name: str, arguments=None, model: str | None = None) -> dict:
    """Run one tool and return a JSON-ready dict. `arguments` is a dict or the JSON text a model sent. Errors raise
    ValueError with a message meant to be shown to the calling model, so it can correct its call."""
    args = json.loads(arguments) if isinstance(arguments, str) and arguments.strip() else dict(arguments or {})
    if not isinstance(args, dict):
        raise ValueError('arguments must be a JSON object')
    if name not in NAMES:
        raise ValueError(f'unknown tool {name!r}; tools: {NAMES}')
    model = model or os.environ.get('TRACESCRIPT_MODEL')
    try:
        if name == 'plan_story':
            return api.plan(args['brief'])
        if name == 'write_script':
            if not model:
                raise ValueError('no model to write with: set TRACESCRIPT_MODEL or pass model=')
            brief = args.pop('brief')
            if len(brief) > MAX_BRIEF:
                raise ValueError(f'the brief is over {MAX_BRIEF} characters')
            output = args.pop('output', 'script') or 'script'
            unknown = set(args) - {'medium', 'pages', 'characters', 'structure', 'descriptions'}
            if unknown:
                raise ValueError(f'unknown arguments {sorted(unknown)}')
            script = api.write(brief, model, **args)
            return {'script': script} if output == 'script' else {'script': script, output: api.render(script, output)}
        if name == 'story_graph':
            return api.story_graph(_script(args['script']))
        if name == 'render_script':
            format = args.get('format') or 'screenplay'
            return {format: api.render(_script(args['script']), format)}
        if name == 'check_script':
            return api.check(_script(args['script']))
        if name == 'check_page':
            detections = json.loads(args['detections']) if isinstance(args['detections'], str) else args['detections']
            return api.check_page(_script(args['script']), detections, page=int(args.get('page') or 1),
                                  size=args.get('size'), lettered=bool(args.get('lettered')))
        return {'prefixes': api.models(), 'model': getattr(model, 'model_id', model), 'version': __version__}
    except KeyError as missing:
        raise ValueError(f'missing argument {missing}') from None
