"""Let any OpenAI-compatible model use tracescript's tools, without MCP.

    pip install tracescript openai
    export TRACESCRIPT_MODEL=ollama:gemma3          # the model that writes the script
    python examples/tool_calling.py                 # the model that calls the tools: OpenAI by default

Point CHAT_BASE_URL and CHAT_MODEL at DeepSeek, Grok (xAI), Mistral, Qwen, Groq, Together, OpenRouter, Ollama, vLLM,
llama.cpp or LM Studio: they all take the same `tools` list.
"""
import json
import os

from openai import OpenAI

import tracescript.tools as tt

client = OpenAI(base_url=os.environ.get('CHAT_BASE_URL'), api_key=os.environ.get('CHAT_API_KEY') or os.environ.get('OPENAI_API_KEY'))
messages = [{'role': 'user', 'content': 'Write a one-page manga script: Mei finds a letter. Ten years earlier, Ren hid it. '
                                        'Show me the screenplay.'}]
while True:
    reply = client.chat.completions.create(model=os.environ.get('CHAT_MODEL', 'gpt-4.1-mini'), messages=messages,
                                           tools=tt.schemas('openai')).choices[0].message
    messages.append(reply)
    if not reply.tool_calls:
        print(reply.content)
        break
    for call in reply.tool_calls:
        try:
            result = tt.call(call.function.name, call.function.arguments)
        except ValueError as error:                  # tell the model what was wrong, so it can try again
            result = {'error': str(error)}
        messages.append({'role': 'tool', 'tool_call_id': call.id, 'content': json.dumps(result, ensure_ascii=False)})
