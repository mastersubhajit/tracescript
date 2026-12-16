# tracescript on more platforms

[docs/integrations.md](integrations.md) covers Claude, ChatGPT and Gemini. Every other platform takes one of four
things tracescript offers. Find yours below, or pick the matching route.

| Route | What it is | Use it for |
|---|---|---|
| **MCP over stdio** | `tracescript mcp` (or `uv run --extra mcp tracescript mcp` from a clone) | desktop apps, editors, agent CLIs on your computer |
| **MCP over HTTP** | `tracescript mcp --transport streamable-http`, or `--transport sse` for older clients, at `https://YOUR-HOST/mcp` | web apps and hosted agents |
| **OpenAPI** | `tracescript serve`, described at `/openapi.json` | apps that import OpenAPI tools |
| **Function calling** | `tracescript.tools.schemas(...)` and `tracescript.tools.call(...)`, or [docs/tools/](tools/) | any model API that calls tools, with no MCP at all |

The model that writes the script is tracescript's own (`TRACESCRIPT_MODEL`, e.g. `ollama:gemma3`). The platform's model
only decides when to call the tools. Remote setup and the token are described in
[integrations.md](integrations.md#run-a-remote-server). Sending the token as `?key=` in the URL works on every platform
that takes only a URL.

## Any model API: function calling

Every API that follows OpenAI's `tools` format works the same way: DeepSeek, Grok (xAI), Mistral, Qwen (DashScope),
Kimi, GLM, Groq, Together, Fireworks, OpenRouter, and local servers such as Ollama, vLLM, llama.cpp and LM Studio.

```python
import tracescript.tools as tt

tools = tt.schemas("openai")                    # send with your chat request
result = tt.call(name, arguments)               # when the model calls one (arguments: dict or JSON text)
```

[examples/tool_calling.py](../examples/tool_calling.py) is a complete loop. Set `CHAT_BASE_URL` and `CHAT_MODEL` to switch
providers. Other shapes: `tt.schemas("anthropic")` for Claude's Messages API, `"gemini"` for Gemini's function
declarations, `"responses"` for OpenAI's Responses API, and `"mcp"` for raw MCP tool listings. The same JSON is in
`docs/tools/`, and `tracescript tools --format openai` prints it. From a shell, `tracescript call write_script '{"brief": "..."}'`
runs one tool. That suits agents that can only run commands.

## Chat apps

| App | How to add tracescript |
|---|---|
| **Mistral Le Chat** | **Connectors > Add connector > Custom MCP connector** with `https://YOUR-HOST/mcp?key=<token>` ([Mistral docs](https://docs.mistral.ai/le-chat/knowledge-integrations/connectors/mcp-connectors)). Needs admin rights in a workspace. |
| **Open WebUI** | **Admin Settings > External Tools**: add `https://YOUR-HOST/mcp` as an MCP (Streamable HTTP) server with the token as a bearer key, or add the JSON API as an OpenAPI tool server from `https://YOUR-API-HOST/openapi.json`. |
| **LibreChat** | in `librechat.yaml`, under `mcpServers:`, add `tracescript:` with `command: tracescript` and `args: ["mcp"]` (local), or `type: streamable-http` and `url:` (remote). |
| **AnythingLLM** | its MCP servers file (`anythingllm_mcp_servers.json`) takes the [standard `mcpServers` entry](#the-standard-entry). |
| **LM Studio** | **Program > Install > Edit mcp.json**, then add the [standard entry](#the-standard-entry). |
| **Msty, Jan, Cherry Studio, 5ire, Chatbox** | each has an MCP server setting: use the standard entry, or the remote URL. |
| **Perplexity (Mac app)** | add a local MCP connector in its settings: command `tracescript`, arguments `mcp`. |
| **Poe, Coze, Dify, Flowise, n8n** | import `/openapi.json` as a custom tool or plugin, or use their MCP client node with the remote URL. |

## Editors and coding agents

| Tool | How to add tracescript |
|---|---|
| **Cursor, Windsurf, Cline, Roo Code, Kilo Code, Trae** | the [standard entry](#the-standard-entry) in the tool's MCP settings file |
| **VS Code (Copilot)** | `.vscode/mcp.json`: `{"servers": {"tracescript": {"type": "stdio", "command": "tracescript", "args": ["mcp"]}}}` |
| **Zed** | `settings.json`: `"context_servers": {"tracescript": {"command": "tracescript", "args": ["mcp"], "env": {}}}`, or `{"url": "https://YOUR-HOST/mcp", "headers": {"Authorization": "Bearer <token>"}}` ([Zed docs](https://zed.dev/docs/ai/mcp)) |
| **Continue** | in `config.yaml`, under `mcpServers:`, add `- name: tracescript` with `command: tracescript` and `args: [mcp]` |
| **Goose** | `goose configure` > **Add Extension** > **Command-line Extension**, command `tracescript mcp` |
| **OpenAI Codex CLI** | `~/.codex/config.toml`: `[mcp_servers.tracescript]` with `command = "tracescript"` and `args = ["mcp"]` |
| **Claude Code, Gemini CLI** | see [integrations.md](integrations.md) |

### The standard entry

```json
{
  "mcpServers": {
    "tracescript": {
      "command": "tracescript",
      "args": ["mcp"],
      "env": {"TRACESCRIPT_MODEL": "ollama:gemma3"}
    }
  }
}
```

Add the API key your writing model needs (`GEMINI_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`) to `env`. Where
`tracescript` is not on the app's `PATH`, give its full path (`which tracescript`), or use
`"command": "uv", "args": ["run", "--directory", "/path/to/tracescript", "--extra", "mcp", "tracescript", "mcp"]`.

## Agent frameworks

All of these load MCP servers directly. With stdio, they start tracescript themselves.

```python
# LangChain / LangGraph (langchain-mcp-adapters)
from langchain_mcp_adapters.client import MultiServerMCPClient
client = MultiServerMCPClient({"tracescript": {"command": "tracescript", "args": ["mcp"], "transport": "stdio"}})
tools = await client.get_tools()

# LlamaIndex (llama-index-tools-mcp)
from llama_index.tools.mcp import BasicMCPClient, McpToolSpec
tools = await McpToolSpec(client=BasicMCPClient("tracescript", args=["mcp"])).to_tool_list_async()

# OpenAI Agents SDK
from agents.mcp import MCPServerStdio
server = MCPServerStdio(params={"command": "tracescript", "args": ["mcp"]})   # Agent(..., mcp_servers=[server])

# Pydantic AI
from pydantic_ai.mcp import MCPServerStdio
server = MCPServerStdio("tracescript", args=["mcp"])                         # Agent(..., toolsets=[server])

# Hugging Face smolagents
from mcp import StdioServerParameters
from smolagents import ToolCollection
with ToolCollection.from_mcp(StdioServerParameters(command="tracescript", args=["mcp"]), trust_remote_code=True) as tc:
    tools = tc.tools
```

Vercel AI SDK, Mastra, CrewAI, AutoGen, Semantic Kernel, Spring AI and Google ADK each have an MCP client too: give
them the same command, or the remote URL. A framework without MCP can use the [function-calling route](#any-model-api-function-calling).

These snippets follow each project's documentation as of December 2026. Menu names in apps change often. If one has
moved, the route in the first table still applies.
