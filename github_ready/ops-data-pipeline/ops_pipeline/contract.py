"""CSV boundary: strict columns, exact integer cents, explicit quarantine."""
from __future__ import annotations
import csv
from dataclasses import dataclass, asdict
from datetime import date
import hashlib
import io
import json
from pathlib import Path
import re

COLUMNS = ['order_id', 'revision', 'customer_id', 'order_date', 'status', 'amount_cents']
STATUSES = {'paid', 'pending', 'cancelled', 'refunded'}
IDENTIFIER = re.compile(r'[A-Za-z0-9_-]{1,64}\Z')
INTEGER = re.compile(r'(?:0|[1-9][0-9]*)\Z')
MAX_AMOUNT_CENTS = 10**12

class ContractError(ValueError):
    """The file as a whole cannot safely be interpreted."""

@dataclass(frozen=True)
class Order:
    order_id: str
    revision: int
    customer_id: str
    order_date: str
    status: str
    amount_cents: int

    def payload(self):
        return asdict(self)

    def digest(self):
        raw = json.dumps(self.payload(), sort_keys=True, separators=(',', ':'))
        return hashlib.sha256(raw.encode()).hexdigest()


def validate_row(row):
    if set(row) != set(COLUMNS) or any(value is None for value in row.values()):
        return None, 'column_count'
    values = {key: value.strip() for key, value in row.items()}
    if not IDENTIFIER.fullmatch(values['order_id']):
        return None, 'invalid_order_id'
    if not IDENTIFIER.fullmatch(values['customer_id']):
        return None, 'invalid_customer_id'
    if not INTEGER.fullmatch(values['revision']) or len(values['revision']) > 10 or not 1 <= int(values['revision']) <= 2_147_483_647:
        return None, 'invalid_revision'
    if not INTEGER.fullmatch(values['amount_cents']) or len(values['amount_cents']) > 13 or int(values['amount_cents']) > MAX_AMOUNT_CENTS:
        return None, 'invalid_amount_cents'
    try:
        parsed = date.fromisoformat(values['order_date'])
        if parsed.isoformat() != values['order_date']:
            raise ValueError('non-canonical date')
    except ValueError:
        return None, 'invalid_order_date'
    if values['status'] not in STATUSES:
        return None, 'invalid_status'
    return Order(values['order_id'], int(values['revision']), values['customer_id'],
                 values['order_date'], values['status'], int(values['amount_cents'])), None


def read_orders(path):
    source = Path(path)
    raw = source.read_bytes()
    try:
        content = raw.decode('utf-8-sig')
    except UnicodeDecodeError as exc:
        raise ContractError('Input must be UTF-8 CSV; no rows were imported.') from exc
    reader = csv.DictReader(io.StringIO(content, newline=''), strict=True)
    if reader.fieldnames != COLUMNS:
        raise ContractError('CSV header must be exactly: ' + ','.join(COLUMNS))
    valid, rejected = [], []
    try:
        for row in reader:
            line = reader.line_num  # Physical end line, meaningful with quoted multiline values.
            order, reason = validate_row(row)
            if reason:
                rejected.append({'line': line, 'reason': reason, 'raw': row})
            else:
                valid.append({'line': line, 'order': order, 'raw': row})
    except csv.Error as exc:
        raise ContractError('Malformed CSV; no rows were imported.') from exc
    return {'source_name': source.name, 'source_sha256': hashlib.sha256(raw).hexdigest(),
            'byte_count': len(raw), 'valid': valid, 'rejected': rejected,
            'input_rows': len(valid) + len(rejected)}


def inspect_file(path):
    parsed = read_orders(path)
    reasons = {}
    for row in parsed['rejected']:
        reasons[row['reason']] = reasons.get(row['reason'], 0) + 1
    return {key: parsed[key] for key in ('source_name', 'source_sha256', 'byte_count', 'input_rows')} | {
        'shape_valid_rows': len(parsed['valid']), 'rejected_rows': len(parsed['rejected']),
        'rejection_reasons': reasons,
        'note': 'Inspection validates file fields only; customer existence and version conflicts are checked during ingest.'}
