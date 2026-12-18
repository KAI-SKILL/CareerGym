"""Every active-count writer takes the same shift row lock before checking capacity."""
import hashlib
import json
import os
import time
import uuid
from pathlib import Path
from fastapi import HTTPException
from psycopg.types.json import Jsonb
from .auth import authenticate, authorize
from .db import connect

def shift_row(connection, shift_id, lock=False):
    return connection.execute('''SELECT s.shift_id,s.site_id,s.required_headcount,s.capacity,t.tenant_id
        FROM shifts s JOIN sites t USING(site_id) WHERE s.shift_id=%s''' + (' FOR UPDATE OF s' if lock else ''),
        (shift_id,)).fetchone()

def public_assignment(row):
    return {k: row[k] for k in ('assignment_id','shift_id','employee_id','site_id','state','version')}

def test_gate(event_id):
    """Owned smoke process only; no HTTP header/body can enable this instrumentation."""
    directory = os.environ.get('B8_TEST_GATE_DIR')
    gated = json.loads(os.environ.get('B8_TEST_GATE_EVENTS', '[]'))
    if not directory or event_id not in gated:
        return
    root = Path(directory)
    root.mkdir(parents=True, exist_ok=True)
    (root / (event_id + '-' + uuid.uuid4().hex + '.entered')).write_text(str(time.monotonic()), encoding='utf-8')
    deadline = time.monotonic() + 5
    while not (root / 'release').exists():
        if time.monotonic() > deadline:
            raise HTTPException(503, 'test synchronization timed out')
        time.sleep(0.01)

def receipt(connection, principal, operation, event_id, payload):
    # Global event lock protects the underlying compound identity even across principals.
    compound = principal['source_system'] + ':' + event_id
    connection.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))', (compound,))
    previous = connection.execute('SELECT * FROM event_receipts WHERE source_system=%s AND event_id=%s',
        (principal['source_system'],event_id)).fetchone()
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(',',':')).encode()).hexdigest()
    if previous:
        if (previous['principal_id'] != principal['principal_id'] or previous['operation'] != operation
                or previous['payload_hash'] != digest):
            raise HTTPException(409, 'event key conflict')
        return digest, previous['response']
    return digest, None

def commit_receipt(connection, principal, operation, event_id, digest, result):
    # A real NOT NULL violation at the second write proves the first write rolls back.
    response = None if event_id == os.environ.get('B8_TEST_FAULT_EVENT') else Jsonb(result)
    connection.execute('''INSERT INTO event_receipts(source_system,event_id,principal_id,operation,
        payload_hash,assignment_id,response) VALUES (%s,%s,%s,%s,%s,%s,%s)''',
        (principal['source_system'],event_id,principal['principal_id'],operation,digest,result['assignment_id'],response))

def require_capacity(connection, shift):
    count = connection.execute("SELECT count(*) AS n FROM assignments WHERE shift_id=%s AND state='active'",
                               (shift['shift_id'],)).fetchone()['n']
    if count >= shift['capacity']:
        raise HTTPException(409, 'shift capacity exhausted')

def create(authorization, body):
    with connect() as connection:
        principal = authenticate(connection, authorization)
        shift = shift_row(connection, body.shift_id)
        authorize(connection, principal, shift, write=True)
        if body.site_id is not None and body.site_id != shift['site_id']:
            raise HTTPException(409, 'site does not match stored shift')
        employee = connection.execute('SELECT site_id FROM employees WHERE employee_id=%s', (body.employee_id,)).fetchone()
        if not employee or employee['site_id'] != shift['site_id']:
            raise HTTPException(404, 'resource not found')
        test_gate(body.event_id)
        shift = shift_row(connection, body.shift_id, lock=True)
        principal = authenticate(connection, authorization)
        authorize(connection, principal, shift, write=True)
        digest, previous = receipt(connection, principal, 'create', body.event_id, body.model_dump())
        if previous is not None:
            return previous
        existing = connection.execute('SELECT assignment_id FROM assignments WHERE shift_id=%s AND employee_id=%s',
                                      (body.shift_id,body.employee_id)).fetchone()
        if existing:
            raise HTTPException(409, 'assignment already exists; use its state operation')
        require_capacity(connection, shift)
        row = connection.execute('''INSERT INTO assignments VALUES (%s,%s,%s,%s,'active',1) RETURNING *''',
             ('asg_' + uuid.uuid4().hex,body.shift_id,body.employee_id,shift['site_id'])).fetchone()
        result = public_assignment(row)
        commit_receipt(connection, principal, 'create', body.event_id, digest, result)
        return result

def read(authorization, assignment_id):
    with connect() as connection:
        principal = authenticate(connection, authorization)
        row = connection.execute('SELECT * FROM assignments WHERE assignment_id=%s', (assignment_id,)).fetchone()
        if not row:
            raise HTTPException(404, 'resource not found')
        authorize(connection, principal, shift_row(connection,row['shift_id']), row['employee_id'])
        return public_assignment(row)

def change(authorization, assignment_id, operation, body):
    with connect() as connection:
        principal = authenticate(connection, authorization)
        initial = connection.execute('SELECT * FROM assignments WHERE assignment_id=%s', (assignment_id,)).fetchone()
        if not initial:
            raise HTTPException(404, 'resource not found')
        shift = shift_row(connection, initial['shift_id'])
        authorize(connection, principal, shift, write=True)
        test_gate(body.event_id)
        shift = shift_row(connection, initial['shift_id'], lock=True)
        principal = authenticate(connection, authorization)
        authorize(connection, principal, shift, write=True)
        payload = dict(body.model_dump(), assignment_id=assignment_id)
        digest, previous = receipt(connection, principal, operation, body.event_id, payload)
        if previous is not None:
            return previous
        row = connection.execute('SELECT * FROM assignments WHERE assignment_id=%s FOR UPDATE', (assignment_id,)).fetchone()
        if body.expected_version != row['version']:
            raise HTTPException(409, 'version conflict')
        target = 'cancelled' if operation == 'cancel' else 'active'
        if row['state'] != target:
            if target == 'active':
                require_capacity(connection, shift)
            row = connection.execute('UPDATE assignments SET state=%s,version=version+1 WHERE assignment_id=%s RETURNING *',
                                     (target,assignment_id)).fetchone()
        # Same-state new event is a recorded no-op, keeping identity and version stable.
        result = public_assignment(row)
        commit_receipt(connection, principal, operation, body.event_id, digest, result)
        return result
