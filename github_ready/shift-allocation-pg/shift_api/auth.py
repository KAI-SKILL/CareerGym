"""Local teaching tokens: random bearer secret, current server-side DB principal."""
import hashlib
from fastapi import HTTPException

def authenticate(connection, authorization):
    if not authorization or not authorization.startswith('Bearer '):
        raise HTTPException(401, 'authentication required')
    token = authorization[7:]
    if not 20 <= len(token) <= 256:
        raise HTTPException(401, 'invalid or expired credential')
    digest = hashlib.sha256(token.encode()).hexdigest()
    principal = connection.execute('''SELECT principal_id,tenant_id,role,employee_id,source_system
        FROM principals WHERE token_hash=%s AND enabled AND expires_at>now()''', (digest,)).fetchone()
    if not principal:
        raise HTTPException(401, 'invalid or expired credential')
    return principal

def authorize(connection, principal, shift, employee_id=None, write=False):
    # Resource ownership always comes from the stored shift joined to its site.
    if not shift or shift['tenant_id'] != principal['tenant_id']:
        raise HTTPException(404, 'resource not found')
    grant = connection.execute('SELECT 1 FROM principal_sites WHERE principal_id=%s AND site_id=%s',
                               (principal['principal_id'], shift['site_id'])).fetchone()
    if not grant:
        raise HTTPException(404, 'resource not found')
    if principal['role'] == 'employee':
        if write:
            raise HTTPException(403, 'manager permission required')
        if employee_id != principal['employee_id']:
            raise HTTPException(404, 'resource not found')
