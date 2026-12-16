"""A small JSON HTTP API over tracescript.api, on the standard library only: `tracescript serve`.

    POST /v1/write     {"brief", "model"?, "medium"?, "pages"?, "characters"?, "structure"?, "format"?, ...} -> {"script"} or the format
    POST /v1/plan      {"brief"}                    -> anchors, story times and the default page count (no model)
    POST /v1/render    {"script", "format"}         -> {format: screenplay, storyboard or graph} (no model)
    POST /v1/check     {"script"}                   -> {"ok", "problems", "report"} (no model)
    POST /v1/check_page {"script", "detections", "page"?, "size"?, "lettered"?} -> a drawn page read back (no model)
    GET  /v1/models                                 -> the model prefixes this install knows
    GET  /openapi.json                              -> this API as OpenAPI 3.1, for ChatGPT GPT Actions, Gemini and others
    GET  /health

It listens on 127.0.0.1 unless told otherwise. Set TRACESCRIPT_API_TOKEN to require "Authorization: Bearer <token>", or
give --keys keys.json for per-user keys with monthly token budgets (tracescript.keys; GET /v1/usage shows the budget). The
model a request may use is the server's (--model) unless the server was started with --allow-any-model, because a model id
can point at a paid service or at a path on this machine.
"""
from __future__ import annotations

import hmac
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from tracescript import __version__, api, keys
from tracescript.scriptwriter import STRUCTURES as _STRUCTURES

MAX_BODY = 2_000_000

_SCRIPT = {'type': 'object', 'description': 'A script as /v1/write returned it. Pass it back unchanged.', 'additionalProperties': True}


def openapi(url: str = 'https://YOUR-HOST') -> dict:
    """This API as an OpenAPI 3.1 document. ChatGPT GPT Actions, Gemini and most agent frameworks import it as tools."""
    def post(op, summary, about, body, required, returns):
        return {'post': {'operationId': op, 'summary': summary, 'description': about, 'x-openai-isConsequential': False,
                         'requestBody': {'required': True, 'content': {'application/json': {'schema': {
                             'type': 'object', 'properties': body, 'required': required}}}},
                         'responses': {'200': {'description': 'OK', 'content': {'application/json': {'schema': returns}}},
                                       '400': {'description': 'A field is missing or wrong'}}}}
    brief = {'type': 'string', 'description': 'A few sentences or a screenplay. Lines in quotes are kept word for word.'}
    obj = {'type': 'object', 'additionalProperties': True}
    return {
        'openapi': '3.1.0',
        'info': {'title': 'tracescript', 'version': __version__,
                 'description': 'A chronological, non-linear story script writer: turns a brief into a paged comic or manga '
                                'script whose panels keep their place in story time.'},
        'servers': [{'url': url}],
        'components': {'securitySchemes': {'bearer': {'type': 'http', 'scheme': 'bearer'}}},
        'security': [{'bearer': []}],
        'paths': {
            '/v1/write': post('writeScript', 'Write a comic or manga script from a brief',
                              'Use this to write a story as a paged script that keeps its timeline (flashbacks, flash-forwards, '
                              'parallel scenes, dreams, loops). Leave pages and characters out to let tracescript choose.',
                              {'brief': brief, 'medium': {'type': 'string', 'enum': ['manga', 'comic']},
                               'pages': {'type': 'integer', 'minimum': 1}, 'characters': {'type': 'array', 'items': {'type': 'string'}},
                               'structure': {'type': 'string', 'enum': list(_STRUCTURES)},
                               'descriptions': {'type': 'object', 'additionalProperties': {'type': 'string'},
                                                'description': 'How each named character looks and behaves'},
                               'format': {'type': 'string', 'enum': list(api.FORMATS),
                                          'description': 'Also return the script in this form'}},
                              ['brief'], {'type': 'object', 'properties': {'script': _SCRIPT, 'screenplay': {'type': 'string'},
                                                                           'storyboard': obj, 'graph': obj}}),
            '/v1/plan': post('planStory', 'Read the story times in a brief, without a model',
                             'Use this first to see which story times (now, past, future, meanwhile, dream, loop) a brief moves '
                             'through, its anchors and the default page count.', {'brief': brief}, ['brief'], obj),
            '/v1/render': post('renderScript', 'Render a script as a screenplay, storyboard or story-time graph',
                               'Use this to turn a script from writeScript into readable screenplay text, a storyboard for an '
                               'image pipeline, or the story-time graph.',
                               {'script': _SCRIPT, 'format': {'type': 'string', 'enum': ['screenplay', 'storyboard', 'graph']}},
                               ['script', 'format'], {'type': 'object', 'description': 'One key, the format asked for',
                                                      'properties': {'screenplay': {'type': 'string'}, 'storyboard': obj, 'graph': obj}}),
            '/v1/check': post('checkScript', 'Check a script against its brief',
                              'Use this to check that a script still holds against its brief, and to summarise it.',
                              {'script': _SCRIPT}, ['script'], obj),
            '/v1/check_page': post('checkPage', 'Read a drawn page back against its script',
                                   'Use this after a page is drawn: give the boxes a detector found and get panel, cast, '
                                   'lettering and shot checks per panel, a score and the problems.',
                                   {'script': _SCRIPT, 'detections': obj, 'page': {'type': 'integer', 'minimum': 1},
                                    'size': {'type': 'array', 'items': {'type': 'number'}}, 'lettered': {'type': 'boolean'}},
                                   ['script', 'detections'], obj),
            '/v1/models': {'get': {'operationId': 'listModels', 'summary': 'Model prefixes this server knows',
                                   'responses': {'200': {'description': 'OK', 'content': {'application/json': {'schema': obj}}}}}},
        },
    }


class Handler(BaseHTTPRequestHandler):
    server_version = f'tracescript/{__version__}'
    model = None                   # set by make_server
    allow_any_model = False
    token = ''
    store = None                  # a tracescript.keys.KeyStore: per-user keys and budgets instead of the one token
    account = None
    public_url = ''               # TRACESCRIPT_PUBLIC_URL: the https address clients see, for openapi.json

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
        route, _, query = self.path.partition('?')
        self.route = route
        given = keys.bearer(self.headers, query)
        if self.store is not None:
            self.account = self.store.verify(given)
            keys.CURRENT.set(self.account)
            return self.account is not None
        if not self.token:
            return True
        return bool(given) and hmac.compare_digest(given.encode(), self.token.encode())

    def do_GET(self):
        self.route = self.path.partition('?')[0]
        if self.route == '/health':
            return self._send(200, {'ok': True, 'version': __version__})
        if self.route == '/openapi.json':
            return self._send(200, openapi(self.public_url or f'http://{self.headers.get("Host", "127.0.0.1")}'))
        if not self._allowed():
            return self._send(401, {'error': 'missing, wrong or revoked key'})
        if self.route == '/v1/models':
            return self._send(200, {'prefixes': api.models(), 'default': self.model, 'any_model': self.allow_any_model})
        if self.route == '/v1/usage' and self.store is not None:
            return self._send(200, self.store.usage(self.account['user']))
        self._send(404, {'error': 'not found'})

    def do_POST(self):
        if not self._allowed():
            return self._send(401, {'error': 'missing, wrong or revoked key'})
        length = int(self.headers.get('Content-Length') or 0)
        if length > MAX_BODY:
            return self._send(413, {'error': f'body over {MAX_BODY} bytes'})
        try:
            body = json.loads(self.rfile.read(length) or b'{}')
            if not isinstance(body, dict):
                raise ValueError('the body must be a JSON object')
            route = {'/v1/write': self._write, '/v1/plan': lambda b: api.plan(b['brief']),
                     '/v1/render': lambda b: {b.get('format', 'screenplay'): api.render(b['script'], b.get('format', 'screenplay'))},
                     '/v1/check': lambda b: api.check(b['script']),
                     '/v1/check_page': lambda b: api.check_page(b['script'], b['detections'], page=int(b.get('page') or 1),
                                                                size=b.get('size'), lettered=bool(b.get('lettered')))}.get(self.route)
            if route is None:
                return self._send(404, {'error': 'not found'})
            self._send(200, route(body))
        except keys.QuotaExceeded as error:
            self._send(429, {'error': str(error)})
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
        if model != self.model and (not self.allow_any_model or self.store is not None):
            raise ValueError('this server only writes with its own model; leave "model" out')
        if self.store is not None:
            model = keys.metered(self.store, model, self.account)
        brief, format = body.pop('brief'), body.pop('format', 'script')
        script = api.write(brief, model, **body)
        return {'script': script} if format == 'script' else {'script': script, format: api.render(script, format)}


def make_server(host: str = '127.0.0.1', port: int = 8765, model=None, allow_any_model: bool = False,
                store=None) -> ThreadingHTTPServer:
    handler = type('BoundHandler', (Handler,), {'model': model, 'allow_any_model': allow_any_model, 'store': store,
                                                'token': os.environ.get('TRACESCRIPT_API_TOKEN', ''),
                                                'public_url': os.environ.get('TRACESCRIPT_PUBLIC_URL', '').rstrip('/')})
    return ThreadingHTTPServer((host, port), handler)


def serve(host: str = '127.0.0.1', port: int = 8765, model=None, allow_any_model: bool = False,
          keys_path: str | None = None) -> None:
    store = keys.KeyStore(keys_path) if keys_path else None
    if host not in ('127.0.0.1', 'localhost', '::1') and store is None and not os.environ.get('TRACESCRIPT_API_TOKEN'):
        raise RuntimeError('set TRACESCRIPT_API_TOKEN, or give --keys, before listening on a non-local address')
    server = make_server(host, port, model, allow_any_model, store)
    print(f'tracescript API on http://{host}:{server.server_address[1]}  (model: {model or "per request"})', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
