"""A small JSON HTTP API over tracescript.api, on the standard library only: `tracescript serve`.

    POST /v1/write     {"brief", "model"?, "medium"?, "pages"?, "characters"?, "structure"?, "format"?, ...} -> {"script"} or the format
    POST /v1/plan      {"brief"}                    -> anchors, story times and the default page count (no model)
    POST /v1/render    {"script", "format"}         -> screenplay, storyboard or graph (no model)
    POST /v1/check     {"script"}                   -> {"ok", "problems", "report"} (no model)
    GET  /v1/models                                 -> the model prefixes this install knows
    GET  /health

It listens on 127.0.0.1 unless told otherwise. Set TRACESCRIPT_API_TOKEN to require "Authorization: Bearer <token>". The
model a request may use is the server's (--model) unless the server was started with --allow-any-model, because a model id
can point at a paid service or at a path on this machine.
"""
from __future__ import annotations

import hmac
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from tracescript import __version__, api

MAX_BODY = 2_000_000


class Handler(BaseHTTPRequestHandler):
    server_version = f'tracescript/{__version__}'
    model = None                   # set by make_server
    allow_any_model = False
    token = ''

    def log_message(self, format, *args):          # briefs are the user's: keep them out of logs
        pass

    def _send(self, status: int, body) -> None:
        data = (body if isinstance(body, str) else json.dumps(body, ensure_ascii=False)).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'text/markdown; charset=utf-8' if isinstance(body, str) else 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _allowed(self) -> bool:
        if not self.token:
            return True
        given = self.headers.get('Authorization', '')
        return hmac.compare_digest(given.encode(), f'Bearer {self.token}'.encode())

    def do_GET(self):
        if self.path == '/health':
            return self._send(200, {'ok': True, 'version': __version__})
        if not self._allowed():
            return self._send(401, {'error': 'missing or wrong bearer token'})
        if self.path == '/v1/models':
            return self._send(200, {'prefixes': api.models(), 'default': self.model, 'any_model': self.allow_any_model})
        self._send(404, {'error': 'not found'})

    def do_POST(self):
        if not self._allowed():
            return self._send(401, {'error': 'missing or wrong bearer token'})
        length = int(self.headers.get('Content-Length') or 0)
        if length > MAX_BODY:
            return self._send(413, {'error': f'body over {MAX_BODY} bytes'})
        try:
            body = json.loads(self.rfile.read(length) or b'{}')
            if not isinstance(body, dict):
                raise ValueError('the body must be a JSON object')
            route = {'/v1/write': self._write, '/v1/plan': lambda b: api.plan(b['brief']),
                     '/v1/render': lambda b: api.render(b['script'], b.get('format', 'screenplay')),
                     '/v1/check': lambda b: api.check(b['script'])}.get(self.path)
            if route is None:
                return self._send(404, {'error': 'not found'})
            self._send(200, route(body))
        except KeyError as missing:
            self._send(400, {'error': f'missing field {missing}'})
        except (ValueError, TypeError, RuntimeError) as error:
            self._send(400, {'error': str(error)[:2000]})
        except OSError as error:                    # the model server could not be reached
            self._send(502, {'error': f'the model could not be reached: {type(error).__name__}'})

    def _write(self, body: dict):
        model = body.pop('model', None) or self.model
        if model is None:
            raise ValueError('no model: send "model", or start the server with --model')
        if model != self.model and not self.allow_any_model:
            raise ValueError('this server only writes with its own model; leave "model" out')
        brief, format = body.pop('brief'), body.pop('format', 'script')
        script = api.write(brief, model, **body)
        return {'script': script} if format == 'script' else {'script': script, format: api.render(script, format)}


def make_server(host: str = '127.0.0.1', port: int = 8765, model=None, allow_any_model: bool = False) -> ThreadingHTTPServer:
    handler = type('BoundHandler', (Handler,), {'model': model, 'allow_any_model': allow_any_model,
                                                'token': os.environ.get('TRACESCRIPT_API_TOKEN', '')})
    return ThreadingHTTPServer((host, port), handler)


def serve(host: str = '127.0.0.1', port: int = 8765, model=None, allow_any_model: bool = False) -> None:
    if host not in ('127.0.0.1', 'localhost', '::1') and not os.environ.get('TRACESCRIPT_API_TOKEN'):
        raise RuntimeError('set TRACESCRIPT_API_TOKEN before listening on a non-local address')
    server = make_server(host, port, model, allow_any_model)
    print(f'tracescript API on http://{host}:{server.server_address[1]}  (model: {model or "per request"})', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
