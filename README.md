<p align="center">
  <a href="https://huggingface.co/spaces/mastersubhajit/tracescript"><img src="https://github.com/mastersubhajit/tracescript/blob/main/docs/logo.svg?raw=true" alt="tracescript" width="620"></a>
</p>

<p align="center">
  <b>Traceable comic and manga scripts from your own words, with any LLM.</b>
</p>

<p align="center">
  <a href="https://huggingface.co/spaces/mastersubhajit/tracescript"><img alt="Open in Hugging Face Spaces" src="https://huggingface.co/datasets/huggingface/badges/resolve/main/open-in-hf-spaces-md-dark.svg"></a>
</p>

<p align="center">
  <a href="https://github.com/mastersubhajit/tracescript/actions/workflows/test.yml"><img alt="tests" src="https://github.com/mastersubhajit/tracescript/actions/workflows/test.yml/badge.svg"></a>
  <a href="https://github.com/mastersubhajit/tracescript/blob/main/LICENSE"><img alt="licence: Apache 2.0" src="https://img.shields.io/badge/licence-Apache%202.0-39ff6a?labelColor=06140b"></a>
  <img alt="python 3.10+" src="https://img.shields.io/badge/python-3.10%2B-39ff6a?labelColor=06140b">
  <img alt="core dependencies: none" src="https://img.shields.io/badge/core%20dependencies-none-39ff6a?labelColor=06140b">
  <img alt="status: alpha" src="https://img.shields.io/badge/status-alpha-ffc53d?labelColor=06140b">
</p>

# Table of Contents

- [Introduction](#introduction)
- [Why tracescript?](#why-tracescript)
- [Live Demo](#live-demo)
- [Quick Start](#quick-start)
- [Installation](#installation)
- [Using Different Models](#using-different-models)
- [What a Script Contains](#what-a-script-contains)
- [Screenplays, Long Books and Layout](#screenplays-long-books-and-layout)
- [How It Works](#how-it-works)
- [Benchmark](#benchmark)
- [Limitations](#limitations)
- [Contributing](#contributing)
- [Citation](#citation)
- [Disclaimer](#disclaimer)

## Introduction

`tracescript` is a Python library that uses an LLM to turn a short brief, or a screenplay, into a paged comic or manga script that an artist can draw from. It is the reverse of information extraction: a few sentences become many pages, and every line still says where it came from.

<p align="center"><img src="https://github.com/mastersubhajit/tracescript/blob/main/docs/source-tracing.svg?raw=true" width="900" alt="Each line of a script linked to the words of the brief it came from"></p>

## Why tracescript?

1. **Source tracing.** Every line is `verbatim` (your words), `adapted` or `invented`, with character positions into your text computed by code.
2. **Checked output.** Your quoted lines appear exactly once, every part of the brief is used, and only a failing page is rewritten.
3. **Built to be drawn.** Each panel has shot, camera angle, setting, time of day, light, mood, effects, transition and acting; each line has a balloon style; sound effects say what makes the sound.
4. **Comic and manga craft.** Panel count follows the pacing of each page, with polyptychs and splash pages; manga reads right to left.
5. **A director step.** Leave the cast out and the model finds it; it also marks flashbacks, parallel scenes, dreams, loops and whose viewpoint each part is told from. Your own words about time, and your edits, win.
6. **Non-linear stories.** Flashbacks, dreams, time loops, cold opens and cross-cuts, with the time order checked.
7. **See it.** An HTML view links each line to your words; SVG thumbnails show the page layout and balloons.
8. **Your model.** Local (Ollama, Transformers) or hosted (OpenAI-compatible, Gemini, Claude), or your own plugin.

## Live Demo

Try it in the browser on the [tracescript Space](https://huggingface.co/spaces/mastersubhajit/tracescript): sign in with Hugging Face, write a few sentences, and watch the six steps run while the pages fill in. It runs Qwen2.5-7B-Instruct on ZeroGPU, keeps stories in memory only, and lets you edit the cast and timeline the model chose and write again.

<p align="center"><a href="https://huggingface.co/spaces/mastersubhajit/tracescript"><img src="https://github.com/mastersubhajit/tracescript/blob/main/docs/space-preview.png?raw=true" width="720" alt="The tracescript Space"></a></p>

## Quick Start

> Hosted models need an API key in the environment. The local ones need nothing but the model.

### 1. Describe your story

```python
import tracescript

brief = 'Mei finds an old letter. Ten years earlier, Ren hid it. Mei says "You knew. All along."'
```

### 2. Write the script

```python
script = tracescript.write(
    brief,
    "ollama:gemma3",
    medium="manga",                  # or "comic"
    characters=["mei", "ren"],     # optional: the model finds the cast when you leave it out
    descriptions={"mei": "17, short hair, school blazer"},
)                                    # pages follow the length of the story, or pass pages=12
```

### 3. Read, draw and check it

```python
print(tracescript.to_screenplay(script))        # the script
tracescript.save_pages(script, "pages")         # page_1.svg, page_2.svg, ...
tracescript.visualize([script], "script.html")  # each line linked to your words
tracescript.save_scripts([script], "scripts.jsonl")
assert tracescript.verify(script) == []
```

A panel from a real run of `gemma3` (3.4 GB, on a laptop) on a three-line screenplay:

```text
Panel 1 (medium, wide, eye level)
  Setting: attic, evening, single shaft of light illuminating the open trunk; Mood: calm; Transition: scene
  Wide shot of the attic, showing Mei kneeling before the trunk and the single beam of light cutting through the darkness. ...
  MEI (whisper): You knew. All along.   (your words)
```

<p align="center"><img src="https://github.com/mastersubhajit/tracescript/blob/main/docs/sample-page.svg?raw=true" width="420" alt="Page layout preview"><br><sub>A layout preview, drawn from a hand-written sample script (not model output). tracescript does not generate artwork.</sub></p>

### Command line

```bash
tracescript write story.txt --model ollama:gemma3 --medium manga --out out   # add --characters mei,ren to fix the cast
tracescript verify out/scripts.jsonl
tracescript draw out/scripts.jsonl --out pages
```

## Installation

```bash
pip install tracescript                  # core, no dependencies
pip install "tracescript[hf]"            # local Transformers checkpoints
pip install "tracescript[anthropic]"     # Claude
```

From a clone, for development:

```bash
git clone https://github.com/mastersubhajit/tracescript
cd tracescript
pip install -e ".[test]"
```

## Using Different Models

| Model id | Needs | Does the brief leave your machine? |
|---|---|---|
| `ollama:NAME` | a running [Ollama](https://ollama.com) | no |
| `hf:PATH` | `[hf]` and a local checkpoint | no |
| `openai:NAME` | `OPENAI_API_KEY`; `OPENAI_BASE_URL` for vLLM or LM Studio | yes, unless the server is yours |
| `gemini:NAME` | `GEMINI_API_KEY` | yes |
| `anthropic:NAME` | `[anthropic]` and `ANTHROPIC_API_KEY` | yes |

API keys are read from the environment only. The hosted providers are tested against stand-in servers, not yet against the live services.

**Your own provider:** register a function, or ship a package with a `tracescript.providers` entry point. See [docs/providers.md](https://github.com/mastersubhajit/tracescript/blob/main/docs/providers.md).

## What a Script Contains

`write()` returns a plain dict, ready for JSON. Abridged, one panel looks like this:

```json
{
  "when": "past", "relation": "FLASHBACK",
  "shot": "close", "size": "medium", "camera": "low_angle", "transition": "scene",
  "location": "attic", "time_of_day": "night", "lighting": "single shaft of moonlight", "mood": "tense",
  "description": "Ren, ten years younger, presses a loose floorboard back into place.",
  "characters": [{"id": "ren", "emotion": "guilty"}],
  "dialogue": [
    {"speaker": "narrator", "kind": "caption", "text": "Ten years earlier.", "source": "adapted", "anchor": "a2"},
    {"speaker": "narrator", "kind": "sfx", "text": "KRK", "source": "invented", "anchor": null}
  ]
}
```

Every `anchor` names a span of your brief (`"a2"` is characters 38 to 90 above), and `tracescript.verify(script)` checks the whole script against it. `scriptwriter.report(script)` counts your words, adapted and invented lines, repairs and time relations.

| | |
|---|---|
| Story structures | `linear`, `flashback`, `cold_open`, `crosscut`, `dream`, `time_loop` |
| Page paces | `splash`, `calm`, `steady`, `rush`, `polyptych` |
| Balloon kinds | speech, shout, whisper, weak, electronic, off-panel, thought, caption, on-screen text, drawn SFX |
| Media | `manga` (right to left) and `comic` (left to right) |

## Screenplays, Long Books and Layout

A screenplay works as input. Each line keeps its speaker and how it is said:

```text
INT. ATTIC - NIGHT
Mei opens the trunk.
MEI (whisper): You knew. All along.
REN (off): I had to.
SFX: CREAK
CAPTION: Three days passed.
```

| Setting | Effect |
|---|---|
| `pages=None` (default) | a page for about every three things that happen |
| `paces={5: "polyptych"}` | `splash`, `calm`, `steady`, `rush` or `polyptych` for a page |
| `structure="flashback"` | also `cold_open`, `crosscut`, `dream`, `time_loop`, `linear` |
| `drafts=3` | keep the draft that code had to correct least |
| `polish=2` | extra tries for a page that reads thinner than a published one |
| `on_page=`, `resume=` | save and continue a long book |

Balloon kinds: speech, shout, whisper, weak, electronic, off-panel, thought, caption, on-screen text, and drawn sound effects.

## How It Works

<p align="center"><img src="https://github.com/mastersubhajit/tracescript/blob/main/docs/how-it-works.svg?raw=true" width="900" alt="Six steps from brief to checked script"></p>

1. **Cast and timeline.** Code cuts your text into anchors and reads its time words. A director step finds the cast and marks each sentence now, past, meanwhile, dream or loop, and whose eyes it is seen through. Your own words about time, and your edits, win.
2. **Page plan.** Code gives each page its anchors in story order; the model plans a beat and a pace.
3. **Dialogue and staging.** The model writes one page: the conversation, then the panels.
4. **Checks.** Code checks the page, repairs what it safely can (and counts each repair), or asks again. Then it derives the time relations and lays out the page.

## Benchmark

_Not finished yet: no results are claimed._


`scripts/benchmark_scripts.py` compares one direct prompt, page by page without checks, and tracescript on the same model. Several measures are things tracescript checks by construction, so they show the checks work, not that its writing is better.

## Limitations

- The checks cannot tell whether an adapted line keeps your meaning, or whether the writing is good.
- Small local models often fail the checks and write thinner pages than published work.
- Long-story coherence has not been measured.
- Time words outside English are a short, unreviewed list.
- It writes scripts and layout previews, not artwork.

## Contributing

See [CONTRIBUTING.md](https://github.com/mastersubhajit/tracescript/blob/main/CONTRIBUTING.md) and the [code of conduct](https://github.com/mastersubhajit/tracescript/blob/main/CODE_OF_CONDUCT.md). Tests use stand-in models, so they need no GPU or key:

```bash
pip install -e ".[test]" && pytest
```

Releases go to PyPI through [Trusted Publishing](https://github.com/mastersubhajit/tracescript/blob/main/docs/publishing.md). Changes are listed in the [changelog](https://github.com/mastersubhajit/tracescript/blob/main/CHANGELOG.md).

## Citation

Use **Cite this repository** on GitHub, or [CITATION.cff](https://github.com/mastersubhajit/tracescript/blob/main/CITATION.cff).

## Disclaimer

Research software under the [Apache 2.0 licence](https://github.com/mastersubhajit/tracescript/blob/main/LICENSE). Model output is unreviewed: check it before publishing anything made from it, and do not use it to copy other authors' work.
