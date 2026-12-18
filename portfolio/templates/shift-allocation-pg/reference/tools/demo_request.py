"""Finite local HTTP client. Reads a token privately; never prints it."""
import _bootstrap
import argparse
import json
from pathlib import Path
import httpx

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['create','read','cancel','restore'])
    parser.add_argument('--actor', default='manager_a')
    parser.add_argument('--assignment-id')
    parser.add_argument('--event-id', default='manual-create-1')
    parser.add_argument('--employee-id', default='employee-a1')
    parser.add_argument('--shift-id', default='shift-a1')
    parser.add_argument('--version', type=int, default=1)
    parser.add_argument('--port', type=int, default=8767)
    args = parser.parse_args()
    tokens = json.loads(Path('runtime/demo_tokens.json').read_text(encoding='utf-8'))
    if args.actor not in tokens:
        parser.error('unknown local demo actor')
    headers = {'Authorization':'Bearer ' + tokens[args.actor]}
    base = 'http://127.0.0.1:' + str(args.port)
    with httpx.Client(timeout=12, trust_env=False) as client:
        if args.action == 'create':
            response = client.post(base + '/assignments', headers=headers, json={
                'event_id':args.event_id,'shift_id':args.shift_id,'employee_id':args.employee_id})
        else:
            if not args.assignment_id:
                parser.error('--assignment-id is required')
            url = base + '/assignments/' + args.assignment_id
            response = client.get(url,headers=headers) if args.action == 'read' else client.post(
                url + '/' + args.action,headers=headers,json={'event_id':args.event_id,'expected_version':args.version})
    print(json.dumps({'status_code':response.status_code,'body':response.json()}, ensure_ascii=True, indent=2))
    raise SystemExit(0 if response.status_code < 400 else 1)
