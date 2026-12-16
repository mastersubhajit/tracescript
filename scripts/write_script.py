#!/usr/bin/env python
"""Write non-linear comic and manga scripts with a local model, keeping every prompt and reply.

  python scripts/write_script.py --ollama gemma3 --briefs examples/script_briefs.jsonl --out runs/scripts/gemma3
  python scripts/write_script.py --model models/llm/NAME --briefs examples/script_briefs.jsonl --out runs/scripts/NAME

One JSON object per line of --briefs: {"id", "brief", "medium": "manga"|"comic", "pages", "characters": [..]} and optionally
"structure": "auto" (default: follow the brief's time wording) | "linear" | "flashback" | "cold_open" | "crosscut" | "dream" | "time_loop"; "splash_pages": [n]; "paces": {"3": "polyptych"}; "examples": [{"panels": [..]}].
For each: <out>/<id>/script.md (to read), script.html (lines linked to the brief), script.json, storyboard.json, report.json and transcript.jsonl (every prompt and reply).
A brief with a script.json is skipped, so a stopped run is resumed by running it again. A brief the model cannot satisfy gets
failed.json and the others still run; the exit status is then 1."""
import argparse
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from tracescript import scriptkit, scriptwriter  # noqa: E402


def load_briefs(path: Path) -> list[dict]:
    briefs = [json.loads(l) for l in path.read_text(encoding='utf-8').splitlines() if l.strip()]
    ids = [b['id'] for b in briefs]
    if len(set(ids)) != len(ids) or not all(re.fullmatch(r'[A-Za-z0-9_-]+', i) for i in ids):
        raise SystemExit('brief ids must be unique and use only letters, digits, - and _')
    return briefs


def run(briefs: list[dict], generator, out: Path, settings: dict, attempts: int = 5) -> dict:
    totals = {'written': 0, 'skipped': 0, 'failed': 0}
    for brief in briefs:
        folder = out / brief['id']
        if (folder / 'script.json').is_file():
            totals['skipped'] += 1; continue
        folder.mkdir(parents=True, exist_ok=True)
        with (folder / 'transcript.jsonl').open('a', encoding='utf-8') as transcript:
            def recorded(prompt):
                started = time.time()
                reply = generator(prompt)
                transcript.write(json.dumps({'system': prompt['system'], 'user': prompt['user'], 'attempt': prompt.get('attempt', 0), 'reply': reply, 'seconds': round(time.time() - started, 2)}, ensure_ascii=False) + '\n')
                transcript.flush()
                return reply
            partial = folder / 'partial.json'               # pages already written survive a failure or a stop
            resume = json.loads(partial.read_text(encoding='utf-8')) if partial.is_file() else None
            try:
                script = scriptwriter.write_script(brief['brief'], recorded, medium=brief['medium'], pages=brief['pages'],
                                                   characters=brief['characters'], structure=brief.get('structure', 'auto'), attempts=attempts,
                                                   splash_pages=tuple(brief.get('splash_pages', ())), examples=tuple(brief.get('examples', ())),
                                                   paces={int(n): v for n, v in brief.get('paces', {}).items()}, resume=resume,
                                                   on_page=lambda state: partial.write_text(json.dumps(state, ensure_ascii=False), encoding='utf-8'))
            except ValueError as error:
                (folder / 'failed.json').write_text(json.dumps({'error': str(error), 'settings': settings}, indent=2), encoding='utf-8')
                totals['failed'] += 1; continue
        (folder / 'failed.json').unlink(missing_ok=True)
        partial.unlink(missing_ok=True)
        save = lambda name, value: (folder / name).write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding='utf-8')
        save('storyboard.json', scriptwriter.to_storyboard(script))
        save('report.json', scriptwriter.report(script))
        (folder / 'script.md').write_text(scriptwriter.to_screenplay(script), encoding='utf-8')
        scriptkit.visualize([script], folder / 'script.html')
        save('script.json', {**script, 'settings': settings})   # written last: its presence marks the brief as done
        totals['written'] += 1
    return totals


def main(argv=None, load=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    which = p.add_mutually_exclusive_group(required=True)
    which.add_argument('--model', type=Path, help='checkpoint folder (transformers)')
    which.add_argument('--ollama', metavar='NAME', help='model already in the local Ollama server')
    p.add_argument('--briefs', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--temperature', type=float, default=0.7)
    p.add_argument('--seed', type=int, default=0)
    p.add_argument('--attempts', type=int, default=5)
    a = p.parse_args(argv)
    briefs = load_briefs(a.briefs)
    if load is None:
        from tracescript.local_model import LocalChatModel, OllamaModel
        load = OllamaModel if a.ollama else LocalChatModel
    model = load(a.ollama or a.model, temperature=a.temperature, seed=a.seed)
    revision = a.model / 'REVISION' if a.model else None
    settings = {'model': a.ollama or a.model.name, 'backend': 'ollama' if a.ollama else 'transformers',
                'revision': revision.read_text().strip() if revision and revision.is_file() else None,
                'temperature': a.temperature, 'seed': a.seed, 'attempts': a.attempts}
    totals = run(briefs, model, a.out, settings, a.attempts)
    print(json.dumps(totals))
    return 1 if totals['failed'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
