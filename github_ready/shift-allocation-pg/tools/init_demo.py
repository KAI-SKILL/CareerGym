import _bootstrap
from pathlib import Path
from shift_api.db import EnvironmentBlocked
from shift_api.seed import initialize, write_tokens
import psycopg

if __name__ == '__main__':
    try:
        if Path('runtime/demo_tokens.json').exists():
            raise EnvironmentBlocked('Existing runtime/demo_tokens.json; keep it and choose a new project folder for a separate demo')
        tokens = initialize()
        write_tokens(tokens)
        print('Created synthetic schema and runtime/demo_tokens.json (private; never commit).')
    except (EnvironmentBlocked, psycopg.Error) as error:
        # No DSN, token or database error payload is printed.
        print('Initialization blocked: check environment/schema name; existing schemas are never overwritten.')
        raise SystemExit(2)
