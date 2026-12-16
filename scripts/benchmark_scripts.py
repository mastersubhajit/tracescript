#!/usr/bin/env python
"""Compare script writing methods on the same briefs and the same local model.

  python scripts/benchmark_scripts.py --model ollama:gemma3 --briefs benchmarks/script/briefs.jsonl --out runs/benchmark/gemma3

direct   one prompt asks for the whole script
staged   an outline, then one prompt per page, nothing checked
traced   scriptwriter: anchors, code-planned pages and time, checks and page repair

Every method is scored by the same function on what it wrote, never on what it claims. Resumable: finished results are kept."""
import argparse
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from tracescript import scriptkit, scriptwriter as sw  # noqa: E402

METHODS = ('direct', 'staged', 'traced')
STOP = set('a an and are as at be by for from has have he her him his i in into is it its of on or she so that the their them then they this to was with'.split())
FORM = '{"panels": [{"description": str, "dialogue": [{"speaker": str, "text": str, "kind": str}]}]}'


def text_of(x) -> str:
    return x if isinstance(x, str) else ''


def pages_of(reply: dict) -> list:
    """A baseline's reply as [[panel]], tolerating the shapes models produce. Nothing is repaired."""
    raw = reply.get('pages', [reply])
    pages = []
    for page in raw if isinstance(raw, list) else []:
        panels = page.get('panels', []) if isinstance(page, dict) else []
        pages.append([{'description': text_of(p.get('description')),
                       'dialogue': [{'text': text_of(x.get('text'))} for x in p.get('dialogue') or [] if isinstance(x, dict)]}
                      for p in panels if isinstance(p, dict)])
    return pages


def score(pages: list, brief: dict) -> dict:
    anchors = sw.extract_anchors(brief['brief'])
    lines = [x['text'] for page in pages for panel in page for x in panel['dialogue'] if x['text'].strip()]
    everything = set(sw._tokens(' '.join(lines + [p['description'] for page in pages for p in page])))
    quotes = [a['text'] for a in anchors if a['kind'] == 'quote']
    words = [w for a in anchors if a['kind'] == 'requirement' for w in set(sw._tokens(sw._QUOTE.sub(' ', a['text']))) - STOP]
    long = [tuple(sw._tokens(t)) for t in lines if len(sw._tokens(t)) >= 3]
    return {
        'pages_as_asked': float(len(pages) == brief['pages'] and all(pages)),
        'quote_exactly_once': sum(lines.count(q) == 1 and sum(sw._copies(t, q) for t in lines) == 1 for q in quotes) / len(quotes) if quotes else None,
        'brief_words_kept': sum(w in everything for w in words) / len(words) if words else None,
        'repeated_lines': 1 - len(set(long)) / len(long) if long else 0.0,
        'pages_with_3_panels': sum(len(page) >= 3 for page in pages) / len(pages) if pages else 0.0,
    }


def ask(generator, system, user):
    return sw.parse_reply(generator({'system': system, 'user': user, 'schema': 'json', 'attempt': 0}))


def direct(brief, generator):
    system = sw._system(sw.MEDIA[brief['medium']])
    reply = ask(generator, system, f'BRIEF:\n{brief["brief"]}\nCHARACTERS: {brief["characters"]}\nWrite a script of exactly '
                f'{brief["pages"]} pages. Keep quoted lines word for word.\nJSON: {{"pages": [{FORM}]}}')
    return pages_of(reply)


def staged(brief, generator):
    system = sw._system(sw.MEDIA[brief['medium']])
    outline = ask(generator, system, f'BRIEF:\n{brief["brief"]}\nPlan exactly {brief["pages"]} pages, one beat each.\n'
                  'JSON: {"pages": [{"beat": str}]}')
    pages = []
    for n, page in enumerate(outline.get('pages', [])[:brief['pages']], 1):
        said = [x['text'] for p in pages for panel in p for x in panel['dialogue']]
        reply = ask(generator, system, f'BRIEF:\n{brief["brief"]}\nCHARACTERS: {brief["characters"]}\nLINES SO FAR: {json.dumps(said)}\n'
                    f'Write page {n}: {page.get("beat", "") if isinstance(page, dict) else page}\nKeep quoted lines word for word.\nJSON: {FORM}')
        pages += pages_of(reply)[:1]
    return pages


def traced(brief, generator):
    script = sw.write_script(brief['brief'], generator, medium=brief['medium'], pages=brief['pages'], characters=brief['characters'])
    return [page['panels'] for page in script['pages']]


def run_one(method, brief, generator) -> dict:
    calls = []
    def counted(prompt):
        calls.append(1)
        return generator(prompt)
    started = time.time()
    try:
        pages, error = globals()[method](brief, counted), None
    except (ValueError, TypeError, KeyError, AttributeError, IndexError, OSError) as problem:
        pages, error = [], str(problem)[:300]
    return {'id': brief['id'], 'method': method, 'produced': float(bool(pages)), 'error': error, 'calls': len(calls),
            'seconds': round(time.time() - started, 1), 'pages': pages, 'scores': score(pages, brief) if pages else None}


def table(results: list) -> str:
    """Means per method. Quality columns are over the scripts that exist; `produced` says how many that is."""
    mean = lambda values: f'{sum(values) / len(values):.2f}' if values else '-'
    names = ['pages_as_asked', 'quote_exactly_once', 'brief_words_kept', 'repeated_lines', 'pages_with_3_panels']
    rows = ['| method | briefs | produced | ' + ' | '.join(names) + ' | model calls | seconds |', '|' + '---|' * (len(names) + 5)]
    for method in METHODS:
        mine = [r for r in results if r['method'] == method]
        if mine:
            cells = [mean([r['scores'][n] for r in mine if r['scores'] and r['scores'][n] is not None]) for n in names]
            rows.append(f'| {method} | {len(mine)} | {sum(r["produced"] for r in mine):.0f} | ' + ' | '.join(cells)
                        + f' | {mean([r["calls"] for r in mine])} | {mean([r["seconds"] for r in mine])} |')
    return '\n'.join(rows) + '\n'


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--model', required=True)
    p.add_argument('--briefs', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args(argv)
    generator = scriptkit.load_model(a.model)
    a.out.mkdir(parents=True, exist_ok=True)
    results = []
    for brief in [json.loads(l) for l in a.briefs.read_text().splitlines() if l.strip()]:
        for method in METHODS:
            path = a.out / f'{brief["id"]}.{method}.json'
            if not path.is_file():
                path.write_text(json.dumps(run_one(method, brief, generator), indent=1, ensure_ascii=False))
            results.append(json.loads(path.read_text()))
            print(brief['id'], method, results[-1]['produced'], results[-1]['error'] or '', flush=True)
            (a.out / 'results.md').write_text(table(results))
    print(table(results))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
