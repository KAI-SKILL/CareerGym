"""Atomic and replay-safe loading, with immutable versions and explicit conflicts."""
from __future__ import annotations
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3
from .contract import ContractError, IDENTIFIER, read_orders

class VersionConflict(ContractError):
    pass


def connect(path, *, require_initialized=False):
    path = Path(path)
    if require_initialized and not path.is_file():
        raise ContractError('Database not found. Run the init command first.')
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, isolation_level=None, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute('PRAGMA foreign_keys=ON')
    if require_initialized:
        try:
            row = con.execute("SELECT value FROM metadata WHERE key='schema_version'").fetchone()
        except sqlite3.Error:
            con.close()
            raise ContractError('Database is not an initialized operations project.')
        if row is None or row[0] != '1':
            con.close()
            raise ContractError('Unsupported schema. Preserve the database; do not overwrite it.')
    return con


def initialize(db, customer_file):
    raw = Path(customer_file).read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    try:
        with Path(customer_file).open(encoding='utf-8-sig', newline='') as file:
            reader = csv.DictReader(file, strict=True)
            if reader.fieldnames != ['customer_id', 'name', 'region']:
                raise ContractError('Customer header must be customer_id,name,region.')
            customers = []
            seen = set()
            for row in reader:
                if set(row) != {'customer_id','name','region'} or any(value is None for value in row.values()):
                    raise ContractError('Every customer row requires exactly three columns.')
                cid, name, region = (row[key].strip() for key in ('customer_id', 'name', 'region'))
                if not IDENTIFIER.fullmatch(cid) or not name or not region or cid in seen:
                    raise ContractError('Customer ids must be valid and unique; name/region cannot be blank.')
                customers.append((cid, name, region)); seen.add(cid)
    except (UnicodeDecodeError, csv.Error) as exc:
        raise ContractError('Customer file is not valid UTF-8 CSV.') from exc
    con = connect(db)
    try:
        tables = {row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if tables and 'metadata' not in tables:
            raise ContractError('Existing database is not this project; choose a new path.')
        con.executescript(Path(__file__).with_name('schema.sql').read_text(encoding='utf-8'))
        con.execute('BEGIN IMMEDIATE')
        prior = con.execute("SELECT value FROM metadata WHERE key='customer_source_sha256'").fetchone()
        if prior:
            if prior[0] != digest:
                raise ContractError('Customer registry differs. Use a new database or design a separate migration.')
            con.rollback()
            return {'status':'already_initialized','customer_count':len(customers),'customer_source_sha256':digest}
        con.executemany('INSERT INTO customers VALUES (?,?,?)', customers)
        con.executemany('INSERT INTO metadata VALUES (?,?)', [('schema_version','1'),('customer_source_sha256',digest)])
        con.commit()
        return {'status':'initialized','customer_count':len(customers),'customer_source_sha256':digest}
    except Exception:
        if con.in_transaction: con.rollback()
        raise
    finally:
        con.close()


def ingest(db, source):
    parsed = read_orders(source)  # Malformed file/header must not start a write transaction.
    con = connect(db, require_initialized=True)
    try:
        con.execute('BEGIN IMMEDIATE')
        prior = con.execute('SELECT * FROM ingestion_runs WHERE source_sha256=?',
                            (parsed['source_sha256'],)).fetchone()
        if prior:
            con.rollback()
            return dict(prior) | {'status':'already_ingested'}
        known = {row[0] for row in con.execute('SELECT customer_id FROM customers')}
        rejected = list(parsed['rejected'])
        counts = {key:0 for key in ('accepted_rows','inserted_rows','updated_rows','unchanged_rows','stale_rows')}
        now = datetime.now(timezone.utc).isoformat()
        cursor = con.execute('''INSERT INTO ingestion_runs(source_sha256,source_name,input_rows,
            accepted_rows,rejected_rows,inserted_rows,updated_rows,unchanged_rows,stale_rows,created_at)
            VALUES (?,?,?,0,0,0,0,0,0,?)''',
            (parsed['source_sha256'], parsed['source_name'], parsed['input_rows'], now))
        run_id = cursor.lastrowid
        for record in parsed['valid']:
            order = record['order']
            if order.customer_id not in known:
                rejected.append({'line':record['line'],'reason':'unknown_customer','raw':record['raw']})
                continue
            digest = order.digest()
            stored = con.execute('SELECT payload_sha256 FROM order_versions WHERE order_id=? AND revision=?',
                                 (order.order_id, order.revision)).fetchone()
            if stored and stored[0] != digest:
                raise VersionConflict(f'{order.order_id} revision {order.revision} conflicts with an existing payload; the whole batch was rolled back.')
            current = con.execute('SELECT revision FROM current_orders WHERE order_id=?', (order.order_id,)).fetchone()
            counts['accepted_rows'] += 1
            if not stored:
                con.execute('INSERT INTO order_versions VALUES (?,?,?,?,?,?,?,?)',
                    (order.order_id,order.revision,order.customer_id,order.order_date,order.status,
                     order.amount_cents,digest,run_id))
            if current is None:
                con.execute('INSERT INTO current_orders VALUES (?,?)', (order.order_id,order.revision))
                counts['inserted_rows'] += 1
            elif order.revision > current[0]:
                con.execute('UPDATE current_orders SET revision=? WHERE order_id=?', (order.revision,order.order_id))
                counts['updated_rows'] += 1
            elif order.revision == current[0]:
                counts['unchanged_rows'] += 1
            else:
                counts['stale_rows'] += 1
        con.executemany('INSERT INTO quarantine VALUES (?,?,?,?)',
            [(run_id,row['line'],row['reason'],json.dumps(row['raw'],ensure_ascii=False)) for row in rejected])
        con.execute('''UPDATE ingestion_runs SET accepted_rows=?,rejected_rows=?,inserted_rows=?,
            updated_rows=?,unchanged_rows=?,stale_rows=? WHERE run_id=?''',
            (counts['accepted_rows'],len(rejected),counts['inserted_rows'],counts['updated_rows'],
             counts['unchanged_rows'],counts['stale_rows'],run_id))
        con.commit()
        return dict(con.execute('SELECT * FROM ingestion_runs WHERE run_id=?', (run_id,)).fetchone()) | {'status':'ingested'}
    except Exception:
        if con.in_transaction: con.rollback()
        raise
    finally:
        con.close()
