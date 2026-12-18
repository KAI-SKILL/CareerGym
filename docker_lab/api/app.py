"""Provided laboratory API: real PostgreSQL transactions, bounded requests.

No in-memory or file-backed replacement database is used. Each database request
is delegated to a short-lived worker so DNS, connection, and query delays share
a four-second wall-clock budget. A timed-out write has an unknown outcome;
repeating the same note ID/text is safe by the API's idempotency contract.
"""
from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import uuid
from urllib.parse import unquote, urlsplit

INSTANCE_ID = uuid.uuid4().hex
WORKER = Path(__file__).with_name('db_worker.py')
MAX_BODY = 16_384
MAX_TEXT = 2_000
NOTE_ID = re.compile(r'[a-z0-9][a-z0-9-]{0,79}\Z')
WORKER_SLOTS = threading.BoundedSemaphore(16)


def safe_target():
    host = os.environ.get('DB_HOST', 'localhost')
    if not re.fullmatch(r'[a-zA-Z0-9_.:-]{1,253}', host):
        host = '[invalid-host]'
    try:
        port = int(os.environ.get('DB_PORT', '5432'))
        if not 1 <= port <= 65535:
            port = 0
    except ValueError:
        port = 0
    return {'db_host': host, 'db_port': port}


def database_request(operation, **payload):
    if not WORKER_SLOTS.acquire(blocking=False):
        return 503, {'error': {'category': 'busy', **safe_target()}}
    try:
        try:
            completed = subprocess.run(
                [sys.executable, '-I', str(WORKER)],
                input=json.dumps({'operation': operation, **payload}),
                capture_output=True, text=True, encoding='utf-8', timeout=4.0,
                check=False,
            )
            if completed.returncode != 0 or len(completed.stdout) > 32_768:
                return 503, {'error': {'category': 'worker_error', **safe_target()}}
            reply = json.loads(completed.stdout)
            if not isinstance(reply, dict) or not isinstance(reply.get('status'), int) or not isinstance(reply.get('body'), dict):
                raise ValueError('worker response shape')
            return reply['status'], reply['body']
        except subprocess.TimeoutExpired:
            body = {'error': {'category': 'connection_timeout', **safe_target()}}
            if operation == 'create':
                body['write_outcome'] = 'unknown_retry_same_id_and_text'
            return 503, body
        except (OSError, ValueError):
            return 503, {'error': {'category': 'worker_error', **safe_target()}}
    finally:
        WORKER_SLOTS.release()


class Handler(BaseHTTPRequestHandler):
    server_version = 'CareerGymLab/1.0'
    protocol_version = 'HTTP/1.0'

    def setup(self):
        super().setup()
        self.connection.settimeout(4.5)

    def log_message(self, fmt, *args):
        # Do not print body, credential values, driver messages, or user text.
        pass

    def send_json(self, status, payload):
        raw = json.dumps(payload, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(raw)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.end_headers()
        try:
            self.wfile.write(raw)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def database(self, operation, **payload):
        status, body = database_request(operation, **payload)
        if status == 503:
            error = body.get('error', {'category': 'database_unavailable'})
            print(json.dumps({'event': 'db_error', 'category': error['category'],
                              **safe_target(), 'instance_id': INSTANCE_ID}), flush=True)
            body.update({'status': 'not_ready', 'instance_id': INSTANCE_ID})
        elif operation == 'ready':
            body.update({'status': 'ready', 'instance_id': INSTANCE_ID, **safe_target()})
        self.send_json(status, body)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == '/health/live':
            self.send_json(200, {'status': 'live', 'instance_id': INSTANCE_ID})
        elif path == '/health/ready':
            self.database('ready')
        elif path.startswith('/api/notes/'):
            note_id = unquote(path.removeprefix('/api/notes/'))
            if not NOTE_ID.fullmatch(note_id):
                self.send_json(400, {'error': {'category': 'invalid_note_id'}})
            else:
                self.database('read', id=note_id)
        else:
            self.send_json(404, {'error': {'category': 'not_found'}})

    def do_POST(self):
        if urlsplit(self.path).path != '/api/notes':
            self.send_json(404, {'error': {'category': 'not_found'}})
            return
        try:
            if self.headers.get('Content-Type', '').split(';')[0].strip().lower() != 'application/json':
                raise ValueError('content type')
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= MAX_BODY:
                raise ValueError('body size')
            body = json.loads(self.rfile.read(length).decode('utf-8'))
            if not isinstance(body, dict) or set(body) != {'id', 'text'}:
                raise ValueError('shape')
            if not isinstance(body['id'], str) or not NOTE_ID.fullmatch(body['id']):
                raise ValueError('id')
            if not isinstance(body['text'], str) or not 1 <= len(body['text']) <= MAX_TEXT or '\x00' in body['text']:
                raise ValueError('text')
        except (ValueError, UnicodeError, TimeoutError, OSError):
            self.send_json(400, {'error': {'category': 'invalid_note'}})
            return
        self.database('create', **body)


def main():
    host = os.environ.get('LISTEN_HOST', '0.0.0.0')
    port = int(os.environ.get('LISTEN_PORT', '8000'))
    server = ThreadingHTTPServer((host, port), Handler)
    server.daemon_threads = True
    print(json.dumps({'event': 'api_started', 'instance_id': INSTANCE_ID, **safe_target()}), flush=True)
    try:
        server.serve_forever(poll_interval=0.2)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
