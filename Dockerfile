# tracescript's remote MCP server (for ChatGPT, Claude and Gemini on the web) or its JSON API, in one small image.
#   docker build -t tracescript .
#   docker run -p 8766:8766 -e TRACESCRIPT_MCP_TOKEN=... -e TRACESCRIPT_MODEL=gemini:gemini-2.5-flash -e GEMINI_API_KEY=... tracescript
#   docker run -p 8765:8765 -e TRACESCRIPT_API_TOKEN=... ... tracescript serve --host 0.0.0.0 --port 8765 --model gemini:gemini-2.5-flash
# Put it behind HTTPS (a reverse proxy, a tunnel, or your host's TLS): the apps only connect to https URLs.
FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install --no-cache-dir ".[mcp,anthropic]" && useradd --create-home tracescript
USER tracescript
EXPOSE 8766 8765
ENTRYPOINT ["tracescript"]
CMD ["mcp", "--transport", "streamable-http", "--host", "0.0.0.0", "--port", "8766"]
