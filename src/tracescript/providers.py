"""Hosted models. Choosing one of these sends the brief to that service; the local backends never do. Keys are read from
the environment only, never from arguments, so they do not end up in shell history or saved settings."""
from __future__ import annotations

import json
import os
import urllib.request

# name -> (endpoint, environment variable holding the key). Gemini offers the same request shape as OpenAI.
ENDPOINTS = {'openai': ('https://api.openai.com/v1', 'OPENAI_API_KEY'),
             'gemini': ('https://generativelanguage.googleapis.com/v1beta/openai', 'GEMINI_API_KEY'),
             'hfapi': ('https://router.huggingface.co/v1', 'HF_TOKEN')}      # Hugging Face Inference Providers


class OpenAICompatibleModel:
    """Any /chat/completions server: OpenAI, Gemini, or your own (vLLM, LM Studio, llama.cpp) through `base_url`."""

    def __init__(self, name: str, *, provider: str = 'openai', base_url: str | None = None, temperature: float | None = None,
                 timeout: int = 900):
        url, variable = ENDPOINTS[provider]
        custom = base_url or (os.environ.get('OPENAI_BASE_URL') if provider == 'openai' else None)
        self.url = (custom or url).rstrip('/') + '/chat/completions'
        self.key = os.environ.get(variable, '')
        if not self.key and not custom:
            raise ValueError(f'set the {variable} environment variable to use {provider}')
        if self.key and self.url.startswith('http://') and not self.url.startswith(('http://127.0.0.1', 'http://localhost')):
            raise ValueError('refusing to send an API key over plain http')
        self.name, self.temperature, self.timeout = name, temperature, timeout

    def __call__(self, prompt: dict) -> str:
        body = {'model': self.name, 'response_format': {'type': 'json_object'},
                'messages': [{'role': 'system', 'content': prompt['system']}, {'role': 'user', 'content': prompt['user']}]}
        if self.temperature is not None:
            body['temperature'] = self.temperature
        headers = {'Content-Type': 'application/json', **({'Authorization': f'Bearer {self.key}'} if self.key else {})}
        request = urllib.request.Request(self.url, json.dumps(body).encode(), headers)
        with urllib.request.urlopen(request, timeout=self.timeout) as response:
            choice = json.load(response)['choices'][0]
        return choice['message'].get('content') or ''


class AnthropicModel:
    """Claude, through the official SDK (`pip install "tracescript[anthropic]"`, key in ANTHROPIC_API_KEY)."""

    def __init__(self, name: str = 'claude-opus-5-5', *, max_tokens: int = 16000):
        try:
            import anthropic
        except ImportError as error:
            raise RuntimeError('install the anthropic package to use Claude: pip install anthropic') from error
        self.anthropic, self.client, self.name, self.max_tokens = anthropic, anthropic.Anthropic(), name, max_tokens

    def __call__(self, prompt: dict) -> str:
        try:
            with self.client.messages.stream(model=self.name, max_tokens=self.max_tokens, system=prompt['system'],
                                             messages=[{'role': 'user', 'content': prompt['user']}]) as stream:
                message = stream.get_final_message()
        except self.anthropic.APIError as error:
            raise ValueError(f'Claude request failed: {error}') from error
        if message.stop_reason in ('refusal', 'max_tokens'):
            raise ValueError(f'Claude stopped early: {message.stop_reason}')
        return ''.join(block.text for block in message.content if block.type == 'text')
