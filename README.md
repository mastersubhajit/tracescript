# tracescript

Traceable comic and manga script writing from a short brief. It goes the opposite way to information extraction: a few
sentences become a paged script, and every line says whether it is your words (`verbatim`), `adapted` or `invented`.
Code, not the model, plans which page delivers what and in which story-time order, and checks the result.

```python
from tracescript import scriptkit
script = scriptkit.write('Mei finds a letter. Ten years earlier, Ren hid it.', 'ollama:gemma3',
                         medium='manga', pages=2, characters=['mei', 'ren'])
scriptkit.visualize([script], 'script.html')
assert scriptkit.verify(script) == []
```

```bash
pip install -e .            # add [hf] for the Transformers backend
python scripts/write_script.py --ollama gemma3 --briefs examples/script_briefs.jsonl --out out
python scripts/benchmark_scripts.py --model ollama:gemma3 --briefs benchmarks/briefs.jsonl --out bench
```

## What is checked, and what is not
Checked by code: quoted lines exact and lettered once, every part of the brief placed, the planned story-time order,
panel and balloon limits, no repeated lines. Not checked: that an `adapted` line means what your words mean, that a
flashback explains anything, or that the writing is good. Code also repairs some mistakes (extra copies of a quote,
narration lettered as speech, missing time captions) and counts each repair in the report.

## Benchmark
Not finished yet.

Quality columns are means over the scripts that were produced. The traced method is checked on several of these columns
by construction, so they show that the checks work, not that its writing is better. No human has rated any output.
Other published systems were not run: LangExtract does the reverse task, and the story-to-manga systems need their own
models and image pipelines.

## Status
Research code. No licence has been chosen yet, so all rights are reserved.
