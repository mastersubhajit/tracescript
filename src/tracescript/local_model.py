"""`generator`s for scriptwriter.write_script that keep the brief on this machine: a checkpoint on local disk (GPU runs) or a model
already pulled into the local Ollama server (laptops). Nothing is downloaded and no remote code runs."""
from __future__ import annotations

import json
import urllib.request
from pathlib import Path


class LocalChatModel:
    """Transformers inference on a local checkpoint: CUDA, Apple MPS or CPU. `load_in_4bit` needs CUDA and bitsandbytes."""

    def __init__(self, path, *, max_new_tokens: int = 8192, temperature: float = 0.7, top_p: float = 0.9, seed: int = 0,
                 load_in_4bit: bool = False):
        path = Path(path).expanduser()
        if not (path / 'config.json').is_file():
            raise FileNotFoundError(f'no model checkpoint at {path} (config.json is missing)')
        try:
            import torch
            from transformers import AutoModelForCausalLM, AutoTokenizer
        except ImportError as error:  # pragma: no cover - needs the GPU environment
            raise RuntimeError('writing scripts with a local model needs torch and transformers') from error
        self.torch, self.max_new_tokens, self.temperature, self.top_p, self.seed = torch, max_new_tokens, temperature, top_p, seed
        local = {'local_files_only': True, 'trust_remote_code': False}
        self.tokenizer = AutoTokenizer.from_pretrained(path, **local)
        if self.tokenizer.pad_token_id is None:
            self.tokenizer.pad_token = self.tokenizer.eos_token
        device = 'cuda' if torch.cuda.is_available() else 'mps' if torch.backends.mps.is_available() else 'cpu'
        if load_in_4bit:
            if device != 'cuda':
                raise RuntimeError('4-bit loading needs a CUDA GPU')
            from transformers import BitsAndBytesConfig
            compute = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
            config = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type='nf4', bnb_4bit_compute_dtype=compute)
            self.model = AutoModelForCausalLM.from_pretrained(path, quantization_config=config, device_map={'': 0}, **local).eval()
        else:
            self.model = AutoModelForCausalLM.from_pretrained(path, dtype='auto', **local).to(device).eval()

    def __call__(self, prompt: dict) -> str:
        inputs = self.tokenizer.apply_chat_template(
            [{'role': 'system', 'content': prompt['system']}, {'role': 'user', 'content': prompt['user']}],
            add_generation_prompt=True, return_tensors='pt', return_dict=True).to(self.model.device)
        length = inputs['input_ids'].shape[1]
        window = getattr(self.model.config, 'max_position_embeddings', None)
        room = self.max_new_tokens if window is None else min(self.max_new_tokens, window - length)
        if room < 1:
            raise ValueError(f'the prompt ({length} tokens) does not fit the model window ({window}); use a shorter brief')
        self.torch.manual_seed(self.seed + prompt.get('attempt', 0))     # reproducible, and a retry does not repeat itself
        sampling = ({'do_sample': True, 'temperature': self.temperature, 'top_p': self.top_p} if self.temperature > 0
                    else {'do_sample': False})
        with self.torch.inference_mode():
            out = self.model.generate(**inputs, max_new_tokens=room, pad_token_id=self.tokenizer.pad_token_id, **sampling)
        return self.tokenizer.decode(out[0][length:], skip_special_tokens=True)


class OllamaModel:
    """A model in the Ollama server on this machine. The address is fixed to the loopback interface; `-cloud` models, which Ollama
    runs remotely, are refused."""
    URL = 'http://127.0.0.1:11434/api/chat'

    def __init__(self, name: str, *, temperature: float = 0.7, seed: int = 0, context: int = 16384, max_new_tokens: int = 8192):
        if name.endswith('cloud'):
            raise ValueError('cloud models would send the brief off this machine')
        self.name = name
        self.options = {'temperature': temperature, 'seed': seed, 'num_ctx': context, 'num_predict': max_new_tokens}

    def __call__(self, prompt: dict) -> str:
        body = {'model': self.name, 'stream': False, 'format': prompt.get('schema', 'json'), 'options': {**self.options, 'seed': self.options['seed'] + prompt.get('attempt', 0)},   # a retry must not repeat itself
                'messages': [{'role': 'system', 'content': prompt['system']}, {'role': 'user', 'content': prompt['user']}]}
        request = urllib.request.Request(self.URL, json.dumps(body).encode(), {'Content-Type': 'application/json'})
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))   # a system proxy must not see local traffic
        with opener.open(request, timeout=900) as response:
            return json.load(response)['message']['content']
