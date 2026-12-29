"""The library face of scriptwriter: one call to write, a model registry, several drafts, parallel jobs, saved scripts that
can be verified again, and an HTML view that shows which of the user's words each line comes from.

    from tracescript import scriptkit
    script = scriptkit.write(brief, 'ollama:gemma3', medium='manga', pages=2, characters=['lily'], drafts=3)
    scriptkit.save_scripts([script], 'scripts.jsonl')
    assert not scriptkit.verify(scriptkit.load_scripts('scripts.jsonl')[0])
    scriptkit.visualize([script], 'scripts.html')
"""
from __future__ import annotations

import copy
import html
import json
from concurrent.futures import ThreadPoolExecutor
from importlib.metadata import entry_points
from pathlib import Path

from tracescript import scriptwriter
from tracescript.local_model import LocalChatModel, OllamaModel
from tracescript.providers import AnthropicModel, OpenAICompatibleModel

# ollama and hf keep the brief on this machine; the others send it to the service named.
PROVIDERS = {'ollama': OllamaModel, 'hf': LocalChatModel, 'anthropic': AnthropicModel,
             'openai': OpenAICompatibleModel,
             'gemini': lambda name, **options: OpenAICompatibleModel(name, provider='gemini', **options),
             'hfapi': lambda name, **options: OpenAICompatibleModel(name, provider='hfapi', **options)}
PLUGIN_GROUP = 'tracescript.providers'


def _load_plugins() -> None:
    """Providers that installed packages declare under the entry point group `tracescript.providers`."""
    for entry in entry_points(group=PLUGIN_GROUP):
        if entry.name not in PROVIDERS:
            PROVIDERS[entry.name] = entry.load()


def register(prefix: str):
    """Add a model provider: the decorated factory takes (name, **options) and returns a generator."""
    def add(factory):
        PROVIDERS[prefix] = factory
        return factory
    return add


def load_model(model, **options):
    """A generator from "prefix:name" (for example "ollama:gemma3" or "hf:models/llm/x"); a callable is returned as it is."""
    if callable(model):
        return model
    prefix, _, name = str(model).partition(':')
    if prefix not in PROVIDERS:
        _load_plugins()
    if prefix not in PROVIDERS or not name:
        raise ValueError(f'model must be "prefix:name" with a prefix in {sorted(PROVIDERS)}')
    return PROVIDERS[prefix](name, **options)


def cost(script: dict) -> tuple:
    """Lower is better: how much code had to correct, then how much of the lettering has nothing of the user's in it."""
    r = scriptwriter.report(script)
    corrected = r['relabelled'] + r['rekinded'] + r['removed_copies'] + r['added_captions']
    return corrected, r['invented'] / r['lines'] if r['lines'] else 1.0


def write(brief: str, model, *, drafts: int = 1, model_options: dict | None = None, **settings) -> dict:
    """write_script with a model id, keeping the best of `drafts` independent attempts by `cost`. That ranks faithfulness of
    the record, not writing quality, which only readers can judge. `settings` are write_script's."""
    generator = load_model(model, **(model_options or {}))
    good, failures = [], []
    for draft in range(max(1, drafts)):
        shifted = lambda prompt, draft=draft: generator({**prompt, 'attempt': prompt.get('attempt', 0) + 100 * draft})
        try:
            good.append(scriptwriter.write_script(brief, shifted, **settings))
        except ValueError as error:
            failures.append(str(error))
    if not good:
        raise ValueError(failures[0])
    return {**min(good, key=cost), 'drafts': {'asked': max(1, drafts), 'passed': len(good)}}


def write_many(jobs: list[dict], model, *, max_workers: int = 1, **options) -> list[dict]:
    """One result per job, in order: {"id", "script"} or {"id", "error"}. A job has "id", "brief" and write()'s settings.
    More than one worker helps only with a server that answers in parallel; a checkpoint loaded in this process needs 1."""
    generator = load_model(model, **options)

    def one(job):
        settings = {k: v for k, v in job.items() if k not in ('id', 'brief')}
        try:
            return {'id': job['id'], 'script': write(job['brief'], generator, **settings)}
        except (ValueError, OSError) as error:
            return {'id': job['id'], 'error': str(error)}

    with ThreadPoolExecutor(max_workers=max(1, max_workers)) as pool:
        return list(pool.map(one, jobs))


def save_scripts(scripts: list[dict], path) -> None:
    Path(path).write_text(''.join(json.dumps(s, ensure_ascii=False) + '\n' for s in scripts), encoding='utf-8')


def load_scripts(path) -> list[dict]:
    return [json.loads(line) for line in Path(path).read_text(encoding='utf-8').splitlines() if line.strip()]


def verify(script: dict, cues: dict | None = None) -> list[str]:
    """Check a saved or hand-edited script again, from its brief: anchors, every page rule, and the time relations. Empty means
    the script still is what its provenance record says it is."""
    anchors = scriptwriter.extract_anchors(script['brief'], cues)
    if script.get('direction'):
        scriptwriter.apply_direction(anchors, script['direction'], script['structure'])
    if anchors != script['anchors']:
        return ['the anchors do not match the brief']
    medium = scriptwriter.MEDIA[script['medium']]
    problems, written, before = [], [], 'now'
    for n, page in enumerate(script['pages'], 1):
        again = copy.deepcopy({'panels': page['panels']})
        errors = scriptwriter.check_page(again, page['anchors'], anchors, medium, script['characters'], page['times'], before,
                                         written, page.get('splash', False), page.get('pace'))
        problems += [f'page {n}: {e}' for e in errors]
        if again['removed'] or [p['dialogue'] for p in again['panels']] != [p['dialogue'] for p in page['panels']]:
            problems.append(f'page {n}: a label, line or copy of a quote differs from what the rules give')
        written += page['panels']
        before = next((p['when'] for p in reversed(page['panels']) if p['when'] != scriptwriter.SAME_MOMENT), before)
    again = copy.deepcopy(script['pages'])
    scriptwriter.relate(again, anchors, script['structure'])
    record = lambda pages: [[p.get(k) for k in ('time', 'relation', 'source', 'evidence')] for page in pages for p in page['panels']]
    if record(again) != record(script['pages']):
        problems.append('the time relations, their source panels or their evidence do not follow from the panel times')
    plan = scriptwriter.assign_anchors(anchors, len(script['pages'])) if script['pages'] else []
    if plan and [p['anchors'] for p in script['pages']] != plan or [p['times'] for p in script['pages']] != scriptwriter.plan_times(anchors, plan, script['structure']):
        problems.append('the pages do not follow the plan made from the brief')
    assigned = sorted(i for page in script['pages'] for i in page['anchors'])
    if assigned != sorted(a['id'] for a in anchors):
        problems.append('an anchor is on no page or on two')
    return problems


_STYLE = ('body{font:15px/1.5 system-ui,sans-serif;max-width:60rem;margin:2rem auto;padding:0 1rem}.brief{white-space:pre-wrap;'
          'position:sticky;top:0;background:#fff;border-bottom:1px solid #ccc;padding:.5rem 0}mark{background:none;border-bottom:2px solid #ccc}'
          'mark.on{background:#ffe36e}.line{padding:.15rem .5rem;border-left:4px solid}.verbatim{border-color:#1a7f37}'
          '.adapted{border-color:#9a6700}.invented{border-color:#8250df}.panel{margin:.7rem 0}small{color:#666}')
_SCRIPT = ("document.querySelectorAll('[data-a]').forEach(l=>{const m=()=>l.closest('section').querySelectorAll('mark.'+l.dataset.a);"
           "l.onmouseenter=()=>m().forEach(x=>x.classList.add('on'));l.onmouseleave=()=>m().forEach(x=>x.classList.remove('on'))})")


def _marked_brief(script: dict) -> str:
    """The brief with every anchor's span marked. Spans nest (a quote inside its sentence), so marks are built from the
    boundaries: each piece of text carries the ids of all the anchors that cover it."""
    brief, anchors = script['brief'], script['anchors']
    cuts = sorted({0, len(brief), *(a['start'] for a in anchors), *(a['end'] for a in anchors)})
    out = []
    for start, end in zip(cuts, cuts[1:]):
        ids = ' '.join(a['id'] for a in anchors if a['start'] <= start and end <= a['end'])
        piece = html.escape(brief[start:end])
        out.append(f'<mark class="{ids}">{piece}</mark>' if ids else piece)
    return ''.join(out)


def visualize(scripts: list[dict], path=None) -> str:
    """A self-contained page: hover a line or a panel to light up the words of the brief it comes from."""
    e = lambda value: html.escape(str(value))
    body = []
    for script in scripts:
        r = scriptwriter.report(script)
        body.append(f'<section><h2>{e(script["medium"].title())}</h2><p class="brief">{_marked_brief(script)}</p>'
                    f'<small>{r["lines"]} lines: {r["verbatim"]} your words, {r["adapted"]} adapted, {r["invented"]} invented; '
                    f'{r["relabelled"]} relabelled by code, {r["added_captions"]} captions added, {r["removed_copies"]} copies removed</small>')
        for n, page in enumerate(script['pages'], 1):
            body.append(f'<h3>Page {n}</h3>')
            for i, panel in enumerate(page['panels'], 1):
                body.append(f'<div class="panel"><b>Panel {i}</b> <small>{e(panel["size"])}, {e(panel["shot"])}, '
                            f'{e(panel.get("time", panel["when"]))}{", " + e(panel["relation"]) if panel.get("relation") else ""}</small>'
                            f'<div>{e(panel["description"])}</div>')
                for line in panel['dialogue']:
                    anchor = f' data-a="{e(line["anchor"])}"' if line.get('anchor') else ''
                    who = line['kind'] if line['kind'] in ('caption', 'sfx') else line['speaker']
                    body.append(f'<div class="line {e(line["source"])}"{anchor}><b>{e(who)}</b>: {e(line["text"])} '
                                f'<small>{e(line["source"])}</small></div>')
                body.append('</div>')
        body.append('</section>')
    page = (f'<!doctype html><meta charset="utf-8"><title>tracescript scripts</title><style>{_STYLE}</style>'
            f'{"".join(body)}<script>{_SCRIPT}</script>')
    if path is not None:
        Path(path).write_text(page, encoding='utf-8')
    return page
