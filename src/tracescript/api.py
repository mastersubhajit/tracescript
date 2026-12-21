"""One place for everything tracescript does, as plain functions on JSON-ready values. The Python package, the HTTP server
and the MCP server all call these, so the three never disagree.

    import tracescript
    script = tracescript.write('Mei finds a letter. Ten years earlier, Ren hid it.', 'ollama:gemma3', medium='manga')
    graph = tracescript.story_graph(script)          # panels and their time relations, as nodes and edges
    board = tracescript.to_storyboard(script)        # per-panel prompts, cast, lettering and page layout

`plan` and every function after it need no model: they only read a brief or a script.
"""
from __future__ import annotations

from tracescript import scriptkit, scriptwriter, vision

FORMATS = ('script', 'screenplay', 'storyboard', 'graph')
_PLANNING = ('pages', 'characters', 'medium', 'structure', 'paces', 'descriptions')


def plan(brief: str) -> dict:
    """What code reads from a brief before any model runs: its anchors (sentences and quoted lines, with character offsets),
    the story time each sentence is in, and the page count a script would get by default."""
    anchors = scriptwriter.extract_anchors(brief)
    return {'anchors': anchors, 'pages': scriptwriter.suggest_pages(anchors),
            'times': sorted({a['time'] for a in anchors}), 'quotes': [a['text'] for a in anchors if a['kind'] == 'quote']}


def story_graph(script: dict) -> dict:
    """The script's story time as a graph. Nodes are panels in reading order, with their story time and the anchors they
    draw on. `reads_next` edges follow reading order; `time` edges carry the relation code derived between a panel and the
    earlier one it is placed against (NEXT, FLASHBACK, FLASHFORWARD, CONCURRENT, PERSPECTIVE). Each panel has at most one
    `time` edge, always to an earlier panel, so the time edges form a forest and the whole graph is acyclic."""
    nodes, edges, previous = [], [], None
    for n, page in enumerate(script['pages']):
        for i, panel in enumerate(page['panels']):
            node = f'page_{n}_p{i}'
            nodes.append({'id': node, 'page': n + 1, 'panel': i + 1, 'time': panel.get('time', panel.get('when', 'now')),
                          'description': panel['description'], 'characters': [c['id'] for c in panel['characters']],
                          'anchors': list(panel.get('sources') or []),
                          **({'recurrence': panel['recurrence']} if panel.get('recurrence') else {})})
            if previous:
                edges.append({'from': previous, 'to': node, 'kind': 'reads_next'})
            if panel.get('relation') and panel.get('source'):
                edges.append({'from': panel['source'], 'to': node, 'kind': 'time', 'relation': panel['relation'],
                              'evidence': panel.get('evidence')})
            previous = node
    return {'medium': script['medium'], 'structure': script['structure'], 'nodes': nodes, 'edges': edges}


def render(script: dict, format: str = 'script'):
    """The script in one of FORMATS: the script itself, the screenplay text, the storyboard JSON, or the story graph."""
    if format not in FORMATS:
        raise ValueError(f'format must be one of {FORMATS}')
    return {'script': lambda: script, 'screenplay': lambda: scriptwriter.to_screenplay(script),
            'storyboard': lambda: scriptwriter.to_storyboard(script), 'graph': lambda: story_graph(script)}[format]()


def check(script: dict) -> dict:
    """verify() and report() together: whether the script still holds against its brief, and what it is made of."""
    problems = scriptkit.verify(script)
    return {'ok': not problems, 'problems': problems, 'report': scriptwriter.report(script)}


def check_page(script: dict, detections: dict, page: int = 1, size=None, lettered: bool = False) -> dict:
    """vision.check_page: a drawn page read back against its script, from any detector's boxes."""
    return vision.check_page(script, detections, page=page, size=size, lettered=lettered)


def models() -> list[str]:
    """The model prefixes this install knows, plugins included: use as "prefix:name"."""
    scriptkit._load_plugins()
    return sorted(scriptkit.PROVIDERS)


def write(brief: str, model, **settings) -> dict:
    """scriptkit.write with the settings a caller from outside Python may send. Unknown settings are refused, not ignored."""
    allowed = {*_PLANNING, 'drafts', 'polish', 'model_options'}
    unknown = sorted(set(settings) - allowed)
    if unknown:
        raise ValueError(f'unknown settings {unknown}; allowed: {sorted(allowed)}')
    if 'paces' in settings and settings['paces']:
        settings['paces'] = {int(k): v for k, v in settings['paces'].items()}     # JSON keys arrive as text
    if not str(brief or '').strip():
        raise ValueError('the brief is empty')
    settings = {k: v for k, v in settings.items() if v is not None}
    return scriptkit.write(brief, model, **{'medium': 'manga', **settings})
