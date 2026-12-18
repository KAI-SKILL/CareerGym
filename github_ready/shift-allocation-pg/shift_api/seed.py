"""Creates only a NEW explicitly named synthetic schema; never resets existing data."""
import hashlib
import json
import os
import secrets
from pathlib import Path
from psycopg import sql
from .db import connect, settings

ACTORS = {
    'manager_a': ('org-a', 'manager', None, 'a-console', ['site-a1']),
    'manager_a2': ('org-a', 'manager', None, 'a-console', ['site-a1']),
    'importer_a': ('org-a', 'manager', None, 'a-import', ['site-a1']),
    'manager_other_site': ('org-a', 'manager', None, 'a-other', ['site-a2']),
    'manager_b': ('org-b', 'manager', None, 'b-console', ['site-b1']),
    'employee_a': ('org-a', 'employee', 'employee-a1', 'a-employee', ['site-a1']),
    'employee_a2': ('org-a', 'employee', 'employee-a2', 'a-employee-2', ['site-a1']),
}

def initialize():
    _, schema = settings()
    tokens = {name: secrets.token_urlsafe(32) for name in ACTORS}
    with connect() as connection:
        connection.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(schema)))
        connection.execute(Path(__file__).with_name('schema.sql').read_text(encoding='utf-8'))
        with connection.cursor() as cursor:
            cursor.executemany('INSERT INTO sites VALUES (%s,%s,%s)', [
                ('site-a1','org-a','Synthetic A North'), ('site-a2','org-a','Synthetic A South'),
                ('site-b1','org-b','Synthetic B North')])
            cursor.executemany('INSERT INTO employees VALUES (%s,%s,%s)', [
                ('employee-a1','site-a1','Synthetic Alex'), ('employee-a2','site-a1','Synthetic Bo'),
                ('employee-a3','site-a1','Synthetic Casey'), ('employee-a4','site-a2','Synthetic Dana'),
                ('employee-b1','site-b1','Synthetic Evan')])
            cursor.executemany('INSERT INTO shifts VALUES (%s,%s,%s,%s)', [
                ('shift-a1','site-a1',1,1), ('shift-a2','site-a1',1,2),
                ('shift-other-site','site-a2',0,2), ('shift-b1','site-b1',1,1)])
            for name, (tenant, role, employee, source, sites) in ACTORS.items():
                cursor.execute('''INSERT INTO principals(principal_id,tenant_id,role,employee_id,source_system,token_hash,expires_at)
                    VALUES (%s,%s,%s,%s,%s,%s,now()+interval '8 hours')''',
                    (name,tenant,role,employee,source,hashlib.sha256(tokens[name].encode()).hexdigest()))
                cursor.executemany('INSERT INTO principal_sites VALUES (%s,%s)', [(name,site) for site in sites])
    return tokens

def write_tokens(tokens, filename='runtime/demo_tokens.json'):
    path = Path(filename).resolve()
    root = Path('runtime').resolve()
    if root not in path.parents:
        raise ValueError('demo token files must be inside runtime/')
    path.parent.mkdir(parents=True, exist_ok=True)
    # Open exclusively; refuse to overwrite another project's demo identities.
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, 'w', encoding='utf-8') as stream:
        json.dump(tokens, stream, indent=2)
    return path
