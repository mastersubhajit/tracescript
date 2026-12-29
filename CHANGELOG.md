# Changelog
## 0.1.3

- README only, no change in behaviour: the benchmark now has three writers and adds one prompt that carries tracescript's instructions, which does about as well on dialogue and gives panels that are easier to draw. The limitations say that a line marked `invented` can still come from the story.

## 0.1.2

- Pages are now written pictures first: the model stages a page as panels of one instant each, writes the lettering with those pictures in view, then reads the page once as an editor (`tracescript.pages`). On 84 test runs with two hosted models every run gave a script. `flow="words_first"` keeps the earlier order and `editor=False` skips the last reading.
- Code settles more instead of asking again: it fits panels to the planned story times, matches names to the cast, splits long lines, joins a quote that was cut into pieces, and adds a quoted line or a passage that is still missing at the end.
- The director names who says each quoted line, and code keeps to it.
- Picture descriptions open with the framing, and with the place and time of day where they change.
- "Long ago" at the start of a story no longer makes it a flashback. A story told in the past tense stays in the present of the story.
- The outline's pace is a plan and no longer a reason to reject a page. A pace or splash page that you set is still a rule.
- `words_first` fixes: the dialogue step is shown the ids it has to cite, and refuses unusable labels early.
- `verify` also checks the source panel and the evidence of every time relation, and that pages follow the plan made from the brief. Scripts saved by an earlier version may be reported because of this.
- Replies with words around the JSON are accepted.
## 0.1.1

- Clearer comments; no change in behaviour.

## 0.1.0

- `tracescript.recorder`: keep every request, answer and checker verdict as JSON lines (`tracescript write --record calls.jsonl`), and turn accepted answers into chat-format fine-tuning rows with `training_rows()`. Each prompt now names its task (director, outline, talk or page) and carries the checkers' verdict. Answers from services whose terms forbid training other models (Claude, GPT, Gemini) are recorded but never become training rows.
- Per-person API keys with monthly token budgets: `tracescript keys create|list|revoke|usage|limit` and `--keys keys.json` on `tracescript serve` and `tracescript mcp`. Keys are stored only as SHA-256 hashes; a revoked key stops working at once; a person over budget gets HTTP 429. `GET /v1/usage` shows the budget left. The Hugging Face Space uses the same store, so people can sign in there and make their own keys.
- `hfapi:` provider for Hugging Face Inference Providers (`HF_TOKEN`).
- `tracescript.tools`: the tools as function-calling schemas for OpenAI-compatible, Anthropic, Gemini, Responses and MCP shapes (`docs/tools/`), with `call()` to run them; `tracescript tools` and `tracescript call` on the command line. The MCP server now runs through the same code.
- `tracescript mcp --transport sse` for clients that only speak the older SSE transport. Setup for Le Chat, Open WebUI, LibreChat, LM Studio, Zed, Continue, Goose, Codex, agent frameworks and any tool-calling model API in `docs/platforms.md`.
- Plugins for AI assistants: a Claude Desktop extension (`scripts/build_mcpb.py`), a Claude Code plugin and marketplace, a Gemini CLI extension, and setup for ChatGPT, Claude on the web, the Gemini app and the OpenAI and Gemini APIs (`docs/integrations.md`).
- `tracescript mcp --transport streamable-http` serves a remote MCP endpoint at `/mcp`, protected by `TRACESCRIPT_MCP_TOKEN` (bearer header or `?key=`); tools carry read-only hints. A `Dockerfile` runs it.
- `tracescript serve` publishes `/openapi.json` (also `docs/openapi.json`) for GPT Actions and other OpenAPI importers; `/v1/render` now returns `{format: rendering}` as JSON.
- Positioning: tracescript is a chronological, non-linear story script writer. The README, package description, logo and docstrings now lead with story time; source tracing is described as what keeps the script faithful to your text.
- `tracescript.plan`, `story_graph`, `render_script` and `check`: plain functions on JSON values. `story_graph` gives panels in reading order with their story time and the derived time relations as edges.
- `tracescript serve`: a JSON HTTP API on the standard library (`/v1/write`, `/v1/plan`, `/v1/render`, `/v1/check`, `/v1/models`), local by default, with an optional bearer token.
- `tracescript mcp`: an MCP server (`pip install "tracescript[mcp]"`) with tools to plan, write, graph, render and check scripts.
- Ready for PyPI: full package metadata and project links, the version read from `tracescript.__version__`, an sdist that carries its tests, a packaging check in CI and a TestPyPI dry run.
- README: a new logo in the Space's style, a Hugging Face Space badge and live demo section, diagrams of source tracing and the six steps, and the shape of a script.
- A director step: cast, story time and viewpoint are chosen by the model when you leave them out; no cap on characters or pages.
First version: chronological, non-linear scripts for manga and comics with source tracing, art direction, eight balloon styles and sound effects, pacing, polyptychs, non-linear time, screenplay input, page previews, five model providers, plugins and a command line.
