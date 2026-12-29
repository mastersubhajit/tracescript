<p align="center">
  <a href="https://huggingface.co/spaces/mastersubhajit/tracescript"><img src="https://github.com/mastersubhajit/tracescript/blob/main/docs/logo.svg?raw=true" alt="tracescript" width="620"></a>
</p>

<p align="center">
  <b>A chronological, non-linear story script writer for comics and manga, with any LLM.</b>
</p>

<p align="center">
  <a href="https://huggingface.co/spaces/mastersubhajit/tracescript"><img alt="Open in Hugging Face Spaces" src="https://huggingface.co/datasets/huggingface/badges/resolve/main/open-in-hf-spaces-md-dark.svg"></a>
</p>

<p align="center">
  <a href="https://pypi.org/project/tracescript/"><img alt="PyPI" src="https://img.shields.io/pypi/v/tracescript?color=39ff6a&amp;labelColor=06140b"></a>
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
- [Python API](#python-api)
- [HTTP API](#http-api)
- [MCP Server](#mcp-server)
- [Use It in AI Assistants](#use-it-in-ai-assistants)
- [Benchmark](#benchmark)
- [Limitations](#limitations)
- [Contributing](#contributing)
- [Citation](#citation)
- [Disclaimer](#disclaimer)

## Introduction

`tracescript` is a chronological, non-linear story script writer. It uses an LLM to turn a short brief, or a screenplay, into a paged comic or manga script an artist (or an image model) can draw from, and it keeps the story's timeline while doing it. A story can be told out of order, with flashbacks, flash-forwards, parallel scenes, dreams and time loops, and every panel still knows where it sits in story time and how it relates to an earlier one.

That timeline is a graph you can read: panels in reading order, each placed in story time (`now`, `past`, `future`, `meanwhile`, `dream`, `loop`), with a derived relation (`NEXT`, `FLASHBACK`, `FLASHFORWARD`, `CONCURRENT`, `PERSPECTIVE`) and the evidence for it. The storyboard export hands the same timeline to an image pipeline, so continuity follows story time rather than page order.

<p align="center"><img src="https://github.com/mastersubhajit/tracescript/blob/main/docs/story-time.svg?raw=true" width="900" alt="Panels in reading order, placed in now, past, meanwhile and future, with flashback, concurrent and flash-forward relations"></p>

## Why tracescript?

1. **Non-linear by design.** Flashbacks, flash-forwards, cross-cuts, cold opens, dreams and time loops are planned per panel, and code checks the time order.
2. **A story-time graph.** Every panel has a place in story time and a relation to an earlier panel, with evidence. `tracescript.story_graph(script)` gives it as nodes and edges.
3. **A director step.** Leave the cast out and the model finds it; it also marks which sentences are now, past, meanwhile, dream or loop, and whose viewpoint each part is told from. Your own words about time, and your edits, win.
4. **Built to be drawn.** Each panel has shot, camera angle, setting, time of day, light, mood, effects, transition and acting; each line has a balloon style; sound effects say what makes the sound.
5. **Comic and manga craft.** Panel count follows the pacing of each page, with polyptychs and splash pages; manga reads right to left.
6. **Faithful to your text.** Your quoted lines appear exactly once and every part of the brief is used. Each line is marked `verbatim`, `adapted` or `invented`, with character positions into your text. Code checks that every mark is well formed, not that it is true: see [Limitations](#limitations).
7. **Use it anywhere.** A Python library, a command line, a JSON HTTP API and an MCP server, with ready plugins for Claude, ChatGPT and Gemini.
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
graph = tracescript.story_graph(script)          # panels and time relations, as JSON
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
tracescript intro                                # say hello (also played when you run tracescript on its own)
tracescript write story.txt --model ollama:gemma3 --medium manga --out out   # add --characters mei,ren to fix the cast
tracescript verify out/scripts.jsonl
tracescript draw out/scripts.jsonl --out pages
tracescript serve --model ollama:gemma3          # JSON HTTP API on 127.0.0.1:8765
tracescript mcp --model ollama:gemma3            # MCP server for assistants
```

## Installation

```bash
pip install tracescript                  # core, no dependencies
pip install "tracescript[hf]"            # local Transformers checkpoints
pip install "tracescript[anthropic]"     # Claude
pip install "tracescript[mcp]"           # the MCP server, local or remote
```

From a clone, for development:

```bash
git clone https://github.com/mastersubhajit/tracescript
cd tracescript
pip install -e ".[test]"
```

Run `tracescript` with no arguments (or `tracescript intro`) to see it say hello in your terminal. It stays quiet when output is piped, or when `NO_COLOR` or `TRACESCRIPT_NO_ANIM` is set.

Or skip the install entirely: the hosted [tracescript Space](https://huggingface.co/spaces/mastersubhajit/tracescript) lets you sign in with Hugging Face, make an API key, and use tracescript from your own tools over MCP or the JSON API — see [Use It in AI Assistants](#use-it-in-ai-assistants).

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

`when` places the panel in story time and `relation` says how it follows the earlier panel it is placed against. Every `anchor` names a span of your brief (`"a2"` is characters 38 to 90 above), and `tracescript.verify(script)` checks the whole script against it.

<p align="center"><img src="https://github.com/mastersubhajit/tracescript/blob/main/docs/source-tracing.svg?raw=true" width="900" alt="Each line of a script linked to the words of the brief it came from"></p>

`tracescript.report(script)` counts your words, adapted and invented lines, repairs and time relations.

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
| `polish=2` | with `words_first`: extra tries for a page that reads thinner than a published one |
| `editor=False` | skip the editor's reading of each page (fewer calls) |
| `flow="words_first"` | write the conversation before the panels, as versions up to 0.1.1 did |
| `on_page=`, `resume=` | save and continue a long book |

Balloon kinds: speech, shout, whisper, weak, electronic, off-panel, thought, caption, on-screen text, and drawn sound effects.

## How It Works

<p align="center"><img src="https://github.com/mastersubhajit/tracescript/blob/main/docs/how-it-works.svg?raw=true" width="900" alt="Six steps from brief to checked script"></p>

1. **Cast and timeline.** Code cuts your text into anchors and reads its time words. A director step finds the cast and marks each sentence now, past, meanwhile, dream or loop, and whose eyes it is seen through. Your own words about time, and your edits, win.
2. **Page plan.** Code gives each page its anchors in story order; the model plans a beat and a pace.
3. **Pictures, then words.** For each page the model first stages the panels, one instant each, then writes the lettering with those pictures in view, and finally reads the page once as an editor. `flow="words_first"` writes the conversation before the panels, as versions up to 0.1.1 did.
4. **Checks.** Code checks the page, repairs what it safely can (and counts each repair), or asks again. Then it derives the time relations and lays out the page.

## Python API

Every function below takes and returns plain JSON-ready values. Only `write` calls a model.

```python
import tracescript

plan = tracescript.plan(brief)                    # anchors, the story times found, default page count
script = tracescript.write(brief, "ollama:gemma3", medium="manga", structure="flashback")
graph = tracescript.story_graph(script)           # {"nodes": [...], "edges": [...]}
board = tracescript.render_script(script, "storyboard")   # also "screenplay", "graph"
result = tracescript.check(script)                # {"ok", "problems", "report"}
```

`story_graph` returns panels as nodes (`page_0_p0`, `page_0_p1`, ..., counted from 0 like the storyboard's ids) with their story time, cast and anchors, a `reads_next` edge for reading order, and a `time` edge from each panel to the earlier one it is placed against. For a jump in time, the evidence is the sentence of your brief that set it:

```json
{"from": "page_0_p1", "to": "page_0_p2", "kind": "time", "relation": "FLASHBACK", "evidence": "Ten years earlier, Ren hid it."}
```

## HTTP API

`tracescript serve` runs a small JSON API on the standard library, with no extra dependencies.

```bash
tracescript serve --model ollama:gemma3 --port 8765
curl -s localhost:8765/v1/write -d '{"brief": "Mei finds a letter. Ten years earlier, Ren hid it.", "medium": "manga", "format": "graph"}'
```

| Route | Body | Returns |
|---|---|---|
| `POST /v1/write` | `brief`, and any of `medium`, `pages`, `characters`, `structure`, `paces`, `descriptions`, `drafts`, `polish`, `format` | `{"script"}`, plus the chosen `format` |
| `POST /v1/plan` | `brief` | anchors, story times, page count |
| `POST /v1/render` | `script`, `format` (`screenplay`, `storyboard`, `graph`) | `{format: rendering}` |
| `POST /v1/check` | `script` | `{"ok", "problems", "report"}` |
| `GET /v1/models` | | known model prefixes |
| `GET /openapi.json` | | this API as OpenAPI 3.1 (set `TRACESCRIPT_PUBLIC_URL` to the address clients use) |
| `GET /health` | | version |

It listens on `127.0.0.1` by default and writes with the server's own model. Set `TRACESCRIPT_API_TOKEN` to require `Authorization: Bearer <token>`; it is required before listening on any other address. `--allow-any-model` lets a request name its own `model`. Briefs are not logged.

## MCP Server

`tracescript mcp` lets an assistant plan, write and read non-linear scripts through the [Model Context Protocol](https://modelcontextprotocol.io). Install `tracescript[mcp]`, then add it to your client, for example Claude Desktop's `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "tracescript": {"command": "tracescript", "args": ["mcp", "--model", "ollama:gemma3"]}
  }
}
```

or Claude Code: `claude mcp add tracescript -- tracescript mcp --model ollama:gemma3`.

| Tool | Needs the model | Does |
|---|---|---|
| `plan_story` | no | the story times a brief moves through, its anchors and page count |
| `write_script` | yes | writes the script; `output` can be `script`, `screenplay`, `storyboard` or `graph` |
| `story_graph` | no | panels and time relations of a script |
| `render_script` | no | screenplay, storyboard or graph |
| `check_script` | no | problems and a summary |
| `list_models` | no | model prefixes and the server's model |

It runs over stdio by default; `--transport streamable-http --port 8766` serves it over HTTP on `127.0.0.1`.

## Use It in AI Assistants

| Platform | Add tracescript |
|---|---|
| Hosted — no install | sign in to the [tracescript Space](https://huggingface.co/spaces/mastersubhajit/tracescript), make a key under **Your API keys**, then use `https://mastersubhajit-tracescript.hf.space/mcp?key=<key>` in any MCP client, or the JSON API at `https://mastersubhajit-tracescript.hf.space/v1/…` (OpenAPI at `/v1/openapi.json`) |
| Claude Desktop | one-click extension: `python scripts/build_mcpb.py`, then open `dist/tracescript-0.1.2.mcpb` |
| Claude Code | `claude plugin marketplace add mastersubhajit/tracescript` then `claude plugin install tracescript@tracescript` |
| Gemini CLI | `gemini extensions install https://github.com/mastersubhajit/tracescript` |
| ChatGPT | custom MCP server at `https://YOUR-HOST/mcp?key=<token>`, or a GPT Action from `/openapi.json` |
| Claude on the web, Gemini app | custom connector or custom app at the same MCP URL |
| OpenAI and Gemini APIs | remote MCP tool, or an MCP session in `google-genai` |
| Cursor, VS Code, Windsurf | the `mcpServers` entry above |
| Le Chat, Open WebUI, LM Studio, Zed, Cline, Goose, LangChain, LlamaIndex, OpenAI Agents SDK | MCP, OpenAPI or function calling: [docs/platforms.md](https://github.com/mastersubhajit/tracescript/blob/main/docs/platforms.md) |
| Any model API with tools (DeepSeek, Grok, Mistral, Qwen, Groq, OpenRouter, Ollama, vLLM) | `tracescript.tools.schemas("openai")` and `tracescript.tools.call(name, arguments)`, no MCP needed |

The hosted Space in the first row already serves this over HTTPS with per‑user keys, so most people need no server. To run your own, the web apps need tracescript on a server with HTTPS: `tracescript mcp --transport streamable-http --host 0.0.0.0` with `TRACESCRIPT_MCP_TOKEN` set, or the `Dockerfile`. Step-by-step setup for each platform is in [docs/integrations.md](https://github.com/mastersubhajit/tracescript/blob/main/docs/integrations.md), and the API's OpenAPI description is [docs/openapi.json](https://github.com/mastersubhajit/tracescript/blob/main/docs/openapi.json).

## Benchmark

tracescript 0.1.2 against two single prompts, on the openings of 42 published folk and fairy tales that were not used to tune it. Three writers (Qwen 3.8 27B, GPT-OSS 120B, Claude Sonnet 5.6) wrote one two-page script per tale each, 126 scripts per column. The *short prompt* asks for the script in a few lines. The *full prompt* carries the instructions tracescript gives its steps, in one request, and is asked again, up to five times in all, until pages, panels and quotes are right.

| | Short prompt | Full prompt | tracescript |
|---|---|---|---|
| Model calls per script | 1.0 | 1.2 | 10.3 |
| Tokens per script | 2,000 | 4,900 | 30,300 |
| Lines of speech and thought per page | 3.5 | 3.2 | 5.3 |
| Sentences of the story told | 67% | 87% | 90% |
| ... without counting captions | 45% | 46% | 58% |
| Quotes kept as one exact line | 53% | 99% | 100% |
| Quotes with their words kept in order | 90% | 100% | 100% |
| Lines taken from the story that name their source | not asked | 88% | 76% |

Another language model compared the scripts in pairs, blind and in both orders. Each cell gives the pairs won by tracescript, won by the prompt, and drawn.

| | Against the short prompt | Against the full prompt |
|---|---|---|
| Better dialogue | 58 : 14 (54 drawn) | 39 : 26 (61 drawn), not significant |
| Better overall | 34 : 5 (87 drawn) | 16 : 15 (95 drawn) |
| Clearer about when things happen | 38 : 13 (75 drawn) | 13 : 33 (80 drawn) |
| Easier to draw from | 19 : 57 (50 drawn) | 7 : 91 (28 drawn) |

How to read this:

- **One careful prompt does about as well on dialogue**, for a tenth of the calls, and its panels are judged easier to draw. The gain over the short prompt comes from the instructions, not from working in steps.
- tracescript tells more of the story in speech; the full prompt leaves more of it to narration boxes alone. Its scripts are also longer, about twice the words of the short prompt, and that may sway the judge.
- Part of the lead over the short prompt comes from the framing, place and time that open each picture description. Without them, clarity is even (28 : 29) and the overall lead shrinks to 22 : 11; dialogue holds at 47 : 18.
- The short prompt rarely loses a quote. It mostly splits it over two balloons.
- **No person rated these scripts.**

`scripts/benchmark_scripts.py` compares one direct prompt, page by page without checks, and tracescript on the same model. Several measures are things tracescript checks by construction, so they show the checks work, not that its writing is better.

## Limitations

- The checks cannot tell whether an adapted line keeps your meaning, or whether the writing is good.
- **`invented` does not prove that a line is new.** A line that restates your story can be marked `invented` and still pass every check, because that mark needs no source. In the benchmark above, 24% of the lines taken from the story named no source. In 0.1.1 it was worse, 71% in our tests, because one prompt never showed the model the source ids; 0.1.2 fixes that. If the record matters, have the finished script labelled a second time and compare.
- Its panels are harder to draw from than those of a single prompt.
- Small local models often fail the checks and write thinner pages than published work.
- Long-story coherence has not been measured.
- Time words outside English are a short, unreviewed list.
- It writes scripts and layout previews, not artwork.

## Contributing

See [CONTRIBUTING.md](https://github.com/mastersubhajit/tracescript/blob/main/CONTRIBUTING.md) and the [code of conduct](https://github.com/mastersubhajit/tracescript/blob/main/CODE_OF_CONDUCT.md). Tests use stand-in models, so they need no GPU or key:

```bash
pip install -e ".[test]" && pytest
```

Changes are listed in the [changelog](https://github.com/mastersubhajit/tracescript/blob/main/CHANGELOG.md).

## Citation

Use **Cite this repository** on GitHub, or [CITATION.cff](https://github.com/mastersubhajit/tracescript/blob/main/CITATION.cff).

## Disclaimer

Research software under the [Apache 2.0 licence](https://github.com/mastersubhajit/tracescript/blob/main/LICENSE). Model output is unreviewed: check it before publishing anything made from it, and do not use it to copy other authors' work.
