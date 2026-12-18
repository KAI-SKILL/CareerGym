"""Finite CLI commands with JSON output and nonzero failure exits."""
from __future__ import annotations
import argparse
import json
import sqlite3
import sys
from .contract import ContractError, inspect_file
from .storage import initialize, ingest
from .reporting import report, snapshot, verify


def main(argv=None):
    parser=argparse.ArgumentParser(description='Synthetic operations CSV -> SQLite -> auditable report')
    commands=parser.add_subparsers(dest='command',required=True)
    init=commands.add_parser('init',help='Initialize immutable customer registry')
    init.add_argument('--db',required=True);init.add_argument('--customers',required=True)
    inspect=commands.add_parser('inspect',help='Inspect CSV field quality without writing')
    inspect.add_argument('--input',required=True)
    load=commands.add_parser('ingest',help='Transactionally ingest one file')
    load.add_argument('--db',required=True);load.add_argument('--input',required=True)
    export=commands.add_parser('report',help='Export a consistent report to a new directory')
    export.add_argument('--db',required=True);export.add_argument('--out',required=True)
    stats=commands.add_parser('summary',help='Read current metrics')
    stats.add_argument('--db',required=True)
    check=commands.add_parser('verify',help='Verify DB identity and accounting')
    check.add_argument('--db',required=True)
    args=parser.parse_args(argv)
    try:
        if args.command=='init': result=initialize(args.db,args.customers)
        elif args.command=='inspect': result=inspect_file(args.input)
        elif args.command=='ingest': result=ingest(args.db,args.input)
        elif args.command=='report': result=report(args.db,args.out)
        elif args.command=='summary': result=snapshot(args.db)['summary']
        else: result=verify(args.db)
    except (ContractError,OSError,sqlite3.Error) as exc:
        print(json.dumps({'status':'failed','error_type':type(exc).__name__,'message':str(exc)},ensure_ascii=True),file=sys.stderr)
        return 2
    # ASCII JSON survives redirected Windows consoles; JSON readers restore Unicode.
    print(json.dumps(result,ensure_ascii=True,indent=2))
    return 0 if result.get('ok',True) else 1

if __name__=='__main__':
    raise SystemExit(main())
