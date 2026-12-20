# Use tracescript in AI assistants

tracescript runs as an [MCP](https://modelcontextprotocol.io) server and as a JSON API with an OpenAPI description, so
assistants can plan, write and read non-linear comic and manga scripts with it. Every route below exposes the same tools:

| Tool | Needs a model | Does |
|---|---|---|
| `plan_story` | no | the story times a brief moves through, its anchors and page count |
| `write_script` | yes | writes the script; `output` can be `script`, `screenplay`, `storyboard` or `graph` |
| `story_graph` | no | panels and the time relations between them |
| `render_script` | no | screenplay, storyboard or graph |
| `check_script` | no | problems and a summary |
| `list_models` | no | model prefixes and the server's model |

The model that writes the script is yours to choose (`ollama:gemma3`, `gemini:gemini-2.5-flash`, `openai:gpt-4.1-mini`,
`anthropic:claude-sonnet-4-5`, ...). It is not the assistant's own model. API keys come from the environment only.

| Platform | How | Runs on |
|---|---|---|
| [Claude Desktop](#claude-desktop) | one-click extension (`.mcpb`) | your computer |
| [Claude Code](#claude-code) | plugin, or `claude mcp add` | your computer |
| [Gemini CLI](#gemini-cli) | extension | your computer |
| [Cursor, VS Code, Windsurf and others](#other-mcp-clients) | MCP config | your computer |
| [ChatGPT](#chatgpt) | custom MCP server, or GPT Action | a [remote server](#run-a-remote-server) |
| [Claude on the web and mobile](#claude-on-the-web) | custom connector | a remote server |
| [Gemini app](#gemini-app) | custom app (MCP) | a remote server |
| [OpenAI and Gemini APIs](#from-the-openai-and-gemini-apis) | remote MCP tool, or an MCP session | a remote server, or your computer |
| Mistral Le Chat, Open WebUI, LM Studio, Zed, Cline, Goose, LangChain, DeepSeek, Grok and more | see [platforms.md](platforms.md) | either |

The local routes need [uv](https://docs.astral.sh/uv/), which installs tracescript's dependencies on first start (the
first start can take a minute). tracescript is on PyPI, so `pip install tracescript` and `uvx` work for anyone; no
install at all is needed for the [hosted Space](#hosted-on-the-tracescript-space).

## Local

### Claude Desktop

1. Build the extension: `python scripts/build_mcpb.py` writes `dist/tracescript-0.1.0.mcpb`.
2. Double-click it, or open **Settings > Extensions** in Claude Desktop and install it from there.
3. Pick the model, and add the API key it needs, in the extension's settings.

### Claude Code

```bash
claude plugin marketplace add mastersubhajit/tracescript
claude plugin install tracescript@tracescript
```

Claude Code asks for the model and API keys when the plugin is enabled. Without the plugin, add the server directly:

```bash
claude mcp add tracescript -e TRACESCRIPT_MODEL=ollama:gemma3 -- uvx --from "tracescript[mcp]" tracescript mcp
```

(`uvx --from "tracescript[mcp]" tracescript mcp` runs it straight from PyPI with no clone. From a checkout, use `tracescript mcp` after `pip install -e ".[mcp]"`.)

### Gemini CLI

```bash
gemini extensions install https://github.com/mastersubhajit/tracescript
```

It asks for the model (`TRACESCRIPT_MODEL`) and API keys; change them later with `gemini extensions config tracescript`.
The extension's `GEMINI.md` tells Gemini when to use each tool.

### Other MCP clients

Most clients (Cursor, Windsurf, Zed, LM Studio, Claude Desktop's own config) take the same `mcpServers` entry:

```json
{
  "mcpServers": {
    "tracescript": {
      "command": "tracescript",
      "args": ["mcp", "--model", "ollama:gemma3"],
      "env": {"GEMINI_API_KEY": "only for gemini: models"}
    }
  }
}
```

VS Code (GitHub Copilot) uses `.vscode/mcp.json` with a `servers` key instead of `mcpServers`, and `"type": "stdio"`.

## Remote

ChatGPT, Claude on the web and the Gemini app connect only to servers on the internet, over HTTPS.

### Hosted on the tracescript Space

The easiest remote route is the hosted [tracescript Space](https://huggingface.co/spaces/mastersubhajit/tracescript):
there is no server to run. Sign in with Hugging Face, open **Your API keys**, and make a key (each account gets its own
monthly token budget, shared by MCP and the JSON API). Then point your client at:

| Use | Endpoint |
|---|---|
| MCP client (Claude, ChatGPT, Gemini, Cursor, …) | `https://mastersubhajit-tracescript.hf.space/mcp?key=<key>` |
| JSON API | `https://mastersubhajit-tracescript.hf.space/v1/write`, `/v1/plan`, `/v1/render`, `/v1/check`, `/v1/usage` — with `Authorization: Bearer <key>` |
| GPT Action / OpenAPI import | `https://mastersubhajit-tracescript.hf.space/v1/openapi.json` |

Scripts written through a key use the Space's own model (Qwen3-235B-A22B-Instruct-2507, through Hugging Face
Inference Providers), so you do not supply one. Treat the `?key=` URL like a
password. To run a different model, or your own server, use the sections below.

### Run a remote server

```bash
pip install "tracescript[mcp]"
export TRACESCRIPT_MCP_TOKEN=$(python -c "import secrets; print(secrets.token_urlsafe(32))")
export TRACESCRIPT_MODEL=gemini:gemini-2.5-flash GEMINI_API_KEY=...
tracescript mcp --transport streamable-http --host 0.0.0.0 --port 8766
```

Or with Docker: `docker build -t tracescript . && docker run -p 8766:8766 -e TRACESCRIPT_MCP_TOKEN -e TRACESCRIPT_MODEL -e GEMINI_API_KEY tracescript`.

Put it behind HTTPS: your host's TLS, a reverse proxy, or a tunnel such as `cloudflared tunnel --url http://localhost:8766`.
The MCP endpoint is `https://YOUR-HOST/mcp`.

The server refuses to listen on a public address without `TRACESCRIPT_MCP_TOKEN`. A client sends the token as
`Authorization: Bearer <token>`, or, where the connector form only takes a URL, in the URL:
`https://YOUR-HOST/mcp?key=<token>`. Treat that URL as a password. Requests are not logged. The model here is the
server's, so every script written through it uses your API key: share the URL only with people you trust.

### Keys for many people

To let other people in without sharing one token, give each person their own key with a monthly budget:

```bash
tracescript keys create alice --name laptop --store keys.json   # prints the key once
tracescript keys list alice --store keys.json
tracescript keys usage alice --store keys.json
tracescript keys limit alice 2000000 --store keys.json          # tokens a month
tracescript keys revoke alice <key-id> --store keys.json
tracescript mcp --transport streamable-http --host 0.0.0.0 --keys keys.json
```

`tracescript serve --keys keys.json` does the same for the JSON API, and adds `GET /v1/usage`. The file holds only
hashes of the keys. A key works as a bearer token or as `?key=`. Tokens are counted as about one for every four
characters sent to and received from the model; a person over budget gets HTTP 429 until the 1st of next month (UTC).
The default budget is 1,000,000 tokens a month and five keys a person.

The hosted [tracescript Space](#hosted-on-the-tracescript-space) does exactly this for you: people sign in with Hugging
Face and make, see and revoke their own keys under **Your API keys**, with no `keys.json` to manage.

### ChatGPT

**As an MCP plugin** (where your plan allows custom MCP servers):

1. Open [ChatGPT Plugins](https://chatgpt.com/plugins), select **+**, then **Add custom MCP server**.
2. Name it `tracescript`. Under **Connection**, enter `https://YOUR-HOST/mcp?key=<token>`.
3. Set authentication to **No authentication** (the key in the URL is the check), accept the warning, and create it.
4. In a chat, type `@tracescript`. Every tool is marked read-only, so ChatGPT runs them without asking each time.

**As a GPT Action**, with the JSON API instead of MCP:

1. Run `TRACESCRIPT_API_TOKEN=<token> TRACESCRIPT_PUBLIC_URL=https://YOUR-API-HOST tracescript serve --host 0.0.0.0 --model ...` behind HTTPS.
2. In the GPT editor, open **Configure > Create new action > Import from URL** and enter `https://YOUR-API-HOST/openapi.json`.
3. Set **Authentication** to **API Key**, type **Bearer**, with the token.

[`docs/openapi.json`](openapi.json) is the same description, for any tool that imports OpenAPI.

### Claude on the web

In Claude, open **Settings > Connectors > Add custom connector**, and enter `https://YOUR-HOST/mcp?key=<token>`.
Connectors added there also reach Claude Desktop and mobile.

### Gemini app

On a personal Google Account, Gemini on the web and mobile can add a custom app by its MCP server URL: use
`https://YOUR-HOST/mcp?key=<token>`. See Google's [Connect & manage custom apps](https://support.google.com/gemini/answer/17209137).
Gemini Enterprise has its own custom MCP server connector for organisations.

### From the OpenAI and Gemini APIs

OpenAI Responses API, with the remote server:

```python
from openai import OpenAI

response = OpenAI().responses.create(
    model="gpt-4.1",
    tools=[{"type": "mcp", "server_label": "tracescript", "server_url": "https://YOUR-HOST/mcp",
            "headers": {"Authorization": "Bearer <token>"}, "require_approval": "never"}],
    input="Write a two-page manga script: Mei finds a letter. Ten years earlier, Ren hid it.",
)
```

Gemini API (`google-genai`), with tracescript running locally over stdio:

```python
import asyncio
from google import genai
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

async def main():
    server = StdioServerParameters(command="tracescript", args=["mcp", "--model", "gemini:gemini-2.5-flash"])
    async with stdio_client(server) as (read, write), ClientSession(read, write) as session:
        await session.initialize()
        response = await genai.Client().aio.models.generate_content(
            model="gemini-2.5-flash",
            contents="Write a two-page manga script: Mei finds a letter. Ten years earlier, Ren hid it.",
            config=genai.types.GenerateContentConfig(tools=[session]),
        )
        print(response.text)

asyncio.run(main())
```
