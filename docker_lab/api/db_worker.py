"""One bounded database operation. stdout is a safe JSON envelope only."""
from __future__ import annotations

import json
import os
import re
import sys


def target():
    host = os.environ.get('DB_HOST', 'localhost')
    host = host if re.fullmatch(r'[a-zA-Z0-9_.:-]{1,253}', host) else '[invalid-host]'
    try:
        port = int(os.environ.get('DB_PORT', '5432'))
    except ValueError:
        port = 0
    return {'db_host': host, 'db_port': port if 1 <= port <= 65535 else 0}


def classify(error):
    state = getattr(error, 'sqlstate', None) or ''
    if state.startswith('28'):
        return 'authentication_failed'
    if state == '42P01':
        return 'schema_missing'
    if state in {'57014', '55P03'}:
        return 'connection_timeout'
    # Inspect a private exception only to choose a fixed category. Never return
    # the raw text, DSN, username, password, or server-supplied diagnostic.
    detail = str(error).lower()
    # libpq connection establishment errors may not expose sqlstate on the
    # exception even when the server refused authentication.
    if any(p in detail for p in ('password authentication failed', 'no password supplied', 'authentication failed')):
        return 'authentication_failed'
    if any(p in detail for p in ('could not translate host', 'name or service not known', 'name resolution', 'nodename nor servname')):
        return 'dns_error'
    if 'connection refused' in detail:
        return 'connection_refused'
    if 'timeout' in detail or 'timed out' in detail:
        return 'connection_timeout'
    return 'database_unavailable'


def perform(request):
    try:
        import psycopg
    except ImportError:
        return 503, {'error': {'category': 'dependency_missing', **target()}}
    operation = request.get('operation')
    if operation not in {'ready', 'read', 'create'}:
        return 400, {'error': {'category': 'invalid_operation'}}
    if operation != 'ready':
        note_id = request.get('id')
        if not isinstance(note_id, str) or not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,79}', note_id):
            return 400, {'error': {'category': 'invalid_note_id'}}
    if operation == 'create' and (not isinstance(request.get('text'), str) or not 1 <= len(request['text']) <= 2000 or '\x00' in request['text']):
        return 400, {'error': {'category': 'invalid_note'}}
    try:
        # Context manager commits before returning to the HTTP handler; any
        # exception rolls back and the connection is closed for every request.
        with psycopg.connect(
            host=os.environ.get('DB_HOST', 'localhost'),
            port=int(os.environ.get('DB_PORT', '5432')),
            user=os.environ.get('DB_USER', 'learner'),
            password=os.environ.get('DB_PASSWORD', ''),
            dbname=os.environ.get('DB_NAME', 'lab'),
            connect_timeout=2,
            options='-c statement_timeout=1500 -c lock_timeout=1000',
            application_name='careergym-d01',
        ) as connection:
            with connection.cursor() as cursor:
                if operation == 'ready':
                    cursor.execute('SELECT id, text FROM notes LIMIT 1')
                    cursor.fetchone()
                    status, body = 200, {'database_query': 'ok'}
                elif operation == 'read':
                    cursor.execute('SELECT id, text FROM notes WHERE id = %s', (request['id'],))
                    row = cursor.fetchone()
                    if row is None:
                        status, body = 404, {'error': {'category': 'note_not_found'}}
                    else:
                        status, body = 200, {'id': row[0], 'text': row[1]}
                else:
                    cursor.execute('INSERT INTO notes (id, text) VALUES (%s, %s) ON CONFLICT (id) DO NOTHING RETURNING id, text',
                                   (request['id'], request['text']))
                    row = cursor.fetchone()
                    if row is not None:
                        status, body = 201, {'id': row[0], 'text': row[1], 'created': True}
                    else:
                        cursor.execute('SELECT id, text FROM notes WHERE id = %s', (request['id'],))
                        row = cursor.fetchone()
                        if row and row[1] == request['text']:
                            status, body = 200, {'id': row[0], 'text': row[1], 'created': False}
                        else:
                            status, body = 409, {'error': {'category': 'note_conflict'}}
        return status, body
    except Exception as error:
        body = {'error': {'category': classify(error), **target()}}
        if operation == 'create':
            body['write_outcome'] = 'unknown_retry_same_id_and_text'
        return 503, body


if __name__ == '__main__':
    try:
        request = json.loads(sys.stdin.read(16_385))
        if not isinstance(request, dict):
            raise ValueError('invalid shape')
        status, body = perform(request)
    except Exception:
        status, body = 503, {'error': {'category': 'worker_error', **target()}}
    sys.stdout.write(json.dumps({'status': status, 'body': body}, ensure_ascii=False))
