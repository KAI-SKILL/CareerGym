"""Connection lifecycle and isolated teaching schemas. No fallback database."""
import os
import re
from contextlib import contextmanager
import psycopg
from psycopg import sql
from psycopg.rows import dict_row

class EnvironmentBlocked(RuntimeError):
    pass

def settings():
    dsn = os.environ.get('B8_PG_DSN', '')
    schema = os.environ.get('B8_PG_SCHEMA', 'careergym_shift_demo')
    if not dsn:
        raise EnvironmentBlocked('B8_PG_DSN is required; PostgreSQL 17 is mandatory')
    if not re.fullmatch(r'careergym_shift_[a-z0-9_]{1,48}', schema):
        raise EnvironmentBlocked('B8_PG_SCHEMA must start careergym_shift_ and contain lowercase letters, digits, underscores')
    return dsn, schema

@contextmanager
def connect():
    dsn, schema = settings()
    try:
        connection = psycopg.connect(dsn, connect_timeout=5, row_factory=dict_row, application_name="careergym_shift_api")
    except psycopg.Error:
        raise EnvironmentBlocked('PostgreSQL connection unavailable; check local service and credentials privately') from None
    with connection:
        if connection.info.server_version // 10000 != 17:
            raise EnvironmentBlocked('This exercise requires PostgreSQL major version 17')
        connection.execute(sql.SQL('SET LOCAL search_path TO {}, pg_catalog').format(sql.Identifier(schema)))
        connection.execute("SET LOCAL lock_timeout = '3000ms'")
        connection.execute("SET LOCAL statement_timeout = '8000ms'")
        connection.execute("SET LOCAL idle_in_transaction_session_timeout = '12000ms'")
        yield connection

def drop_owned_schema():
    _, schema = settings()
    if not schema.startswith('careergym_shift_test_'):
        raise EnvironmentBlocked('Automated cleanup only accepts careergym_shift_test_* schemas')
    with connect() as connection:
        connection.execute(sql.SQL('DROP SCHEMA IF EXISTS {} CASCADE').format(sql.Identifier(schema)))
