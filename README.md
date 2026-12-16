<h1 align="center">tracescript</h1>
<p align="center"><b>Turn a few sentences, or a screenplay, into a comic or manga script an artist can draw from, and see where every line came from.</b></p>
<p align="center">
  <a href="https://github.com/mastersubhajit/tracescript/actions/workflows/test.yml"><img alt="tests" src="https://github.com/mastersubhajit/tracescript/actions/workflows/test.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="licence: Apache 2.0" src="https://img.shields.io/badge/licence-Apache%202.0-blue"></a>
  <img alt="python 3.10+" src="https://img.shields.io/badge/python-3.10%2B-blue">
</p>

## Contents
[Why](#why) · [Install](#install) · [Quick start](#quick-start) · [What you get](#what-you-get) · [Models](#models) · [How it works](#how-it-works) · [Limits](#limits) · [Benchmark](#benchmark) · [Contributing](#contributing)

## Why
Information extraction turns long text into grounded records. `tracescript` goes the other way: a short brief becomes a long script, and the grounding is kept.

- **Traceable.** Each line is marked `verbatim` (your words), `adapted` or `invented`. Code computes the source positions.
- **Checked, not trusted.** Your quoted lines appear exactly once, every part of the brief is used, and only a failing page is rewritten.
- **Drawable.** Every panel says shot, camera angle, setting, time of day, light, mood, effects, transition, acting, balloon style and sound effects.
- **Comic craft.** Panel count follows the pacing of each page; polyptychs; splash pages; flashbacks, dreams, time loops and cross-cuts; manga reads right to left.
- **Your model.** Local (Ollama, Transformers) or hosted (OpenAI-compatible, Gemini, Claude), or your own plugin.

<p align="center"><img src="https://github.com/mastersubhajit/tracescript/blob/master/docs/sample-page.svg?raw=true" width="420" alt="Page layout preview"><br><sub>Layout preview drawn from a hand-written sample script, not model output. tracescript does not generate artwork.</sub></p>

## Install
```bash
pip install tracescript              # core, no dependencies
pip install "tracescript[hf]"        # local Transformers checkpoints
pip install "tracescript[anthropic]" # Claude
```
Before the first PyPI release, install from a clone: `pip install -e .`

## Quick start
```python
import tracescript

script = tracescript.write(
    'Mei finds an old letter. Ten years earlier, Ren hid it. Mei says "You knew. All along."',
    "ollama:gemma3",
    medium="manga",                      # or "comic"
    characters=["mei", "ren"],
    descriptions={"mei": "17, short hair, school blazer"},
)                                        # pages follow the length of the story; or pass pages=12

print(tracescript.to_screenplay(script))  # the script, to read
tracescript.save_pages(script, "pages")   # page_1.svg, ... layout and balloons
tracescript.visualize([script], "script.html")  # each line linked to your words
assert tracescript.verify(script) == []
```
Command line:
```bash
tracescript write story.txt --model ollama:gemma3 --medium manga --characters mei,ren --out out
tracescript verify out/scripts.jsonl
tracescript draw out/scripts.jsonl --out pages
```
A screenplay works as input too. Each line keeps its speaker and manner:
```text
INT. ATTIC - NIGHT
Mei opens the trunk.
MEI (whisper): You knew. All along.
REN (off): I had to.
SFX: CREAK
CAPTION: Three days passed.
```

## What you get
| Output | Contents |
|---|---|
| `scripts.jsonl` | the whole script with provenance, reusable and verifiable |
| `script.md` | readable script for a writer or artist |
| `script.html` | your brief beside the script, lines linked to their source |
| `pages/*.svg` | thumbnails: tiers, reading order, balloons, SFX, art notes |
| `to_storyboard()` | JSON for a renderer, with one art prompt per panel |

Balloons: speech, shout, whisper, weak, electronic, off-panel, thought, caption, and drawn sound effects with what makes the sound.

## Models
| Model id | Needs | Does the brief leave your machine? |
|---|---|---|
| `ollama:NAME` | a running [Ollama](https://ollama.com) | no |
| `hf:PATH` | `[hf]`, a local checkpoint | no |
| `openai:NAME` | `OPENAI_API_KEY`; `OPENAI_BASE_URL` for vLLM or LM Studio | yes, unless the URL is yours |
| `gemini:NAME` | `GEMINI_API_KEY` | yes |
| `anthropic:NAME` | `[anthropic]`, `ANTHROPIC_API_KEY` | yes |

Add your own with `tracescript.register("name")`, or ship a package with an entry point in the group `tracescript.providers`. See [docs/providers.md](docs/providers.md).

The hosted providers are tested against stand-in servers only, not yet against the live services.

## How it works
1. Code cuts your text into anchors and reads its time words.
2. Code gives each page its anchors and order of story time; the model plans a beat and a pace per page.
3. The model writes one page; code checks it, repairs what it safely can (and counts each repair) or asks again.
4. Code derives the time relations and lays out the page.

Long books are planned in chunks and each request stays about the same size; a stopped run resumes.

## Limits
- The checks cannot tell whether an adapted line keeps your meaning, or whether the writing is good.
- Small local models often fail the checks.
- Long-story coherence has not been measured.
- Time words outside English are a short, unreviewed list.

## Benchmark
_Not finished yet: no results are claimed._


Three methods on one model (`scripts/benchmark_scripts.py`): one direct prompt, page by page without checks, and tracescript. Several measures are things tracescript checks by construction, so they show the checks work, not that its writing is better.

## Contributing
See [CONTRIBUTING.md](CONTRIBUTING.md). Releases: [docs/publishing.md](docs/publishing.md).

## Disclaimer
Research software. Model output is unreviewed: check it before publishing anything made from it.
