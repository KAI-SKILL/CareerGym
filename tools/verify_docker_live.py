"""Run B3's two real Docker workflows in a fresh, separate developer workspace.

This is a release verification entry point, not learner credit. It creates two
isolated Compose projects, builds/pulls the pinned images, and writes synthetic
notes. At the end it stops those containers without deleting their volumes.
No transport doubles, invented HTTP results, or existing learner state are used.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import secrets
import sys
import time

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))
from docker_engine import DockerEngine  # noqa: E402
from engine import atomic_write  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace', type=Path, help='New/empty directory; never point at user_data.')
    parser.add_argument('--main-port', type=int, default=28280)
    parser.add_argument('--variant-port', type=int, default=28281)
    args = parser.parse_args()
    if not all(1024 <= port <= 65535 for port in (args.main_port, args.variant_port)) or args.main_port == args.variant_port:
        parser.error('Choose two distinct ports in 1024..65535.')
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    root = (args.workspace or APP / 'docker_validation_runs' / (stamp + '-' + secrets.token_hex(3))).resolve()
    if root.exists() and (not root.is_dir() or any(root.iterdir())):
        parser.error('The verification directory must be new or empty; existing files were not changed.')
    root.mkdir(parents=True, exist_ok=True)
    report = {'purpose': 'developer_validation_only', 'learner_credit': False,
              'status': 'incomplete', 'started_at': stamp, 'workspace': str(root),
              'cases': [], 'cleanup': [], 'notice': 'Real Docker only. Containers are stopped; volumes and evidence are retained.'}
    report_path = root / 'report.json'
    engine = DockerEngine(root / 'state')
    projects = []

    def persist():
        atomic_write(report_path, json.dumps(report, ensure_ascii=False, indent=2))

    def action(pid, name, expected=('passed', 'observed')):
        print(f'{pid or "environment"}: {name}', flush=True)
        result = engine.action({'expected_revision': engine.get_state()['revision'],
                                'project_id': pid, 'action': name, 'actor': 'developer_validation'})
        deadline = time.monotonic() + 420
        while time.monotonic() < deadline:
            result = engine.get_job(result['job']['id'])
            if result['job']['status'] in ('completed', 'failed'):
                attempt = result.get('attempt', {})
                if result['job']['status'] != 'completed' or attempt.get('status') not in expected:
                    raise RuntimeError(f'{name}: {attempt.get("status", result["job"]["status"])}: {attempt.get("summary", "see job evidence")}')
                return attempt
            time.sleep(.2)
        raise RuntimeError(f'{name}: job exceeded its verification budget; inspect retained evidence.')

    try:
        environment = engine.bootstrap()['environment']
        report['environment'] = environment
        if environment['status'] != 'ready':
            report.update(status='blocked', reason=environment['summary'])
            persist()
            print('BLOCKED: no usable real Docker engine. No container workflow was run.')
            return 2

        for variant, port in (('main', args.main_port), ('new_condition', args.variant_port)):
            payload = {'expected_revision': engine.get_state()['revision'], 'port': port}
            out = engine.prepare(payload) if variant == 'main' else engine.new_task(payload)
            project = out['project']; pid = project['id']; projects.append(pid)
            case = {'variant': variant, 'project_id': pid, 'path': project['path'],
                    'service': project['service'], 'port': port, 'status': 'incomplete', 'attempts': []}
            report['cases'].append(case); persist()

            def run(name, expected=('passed', 'observed')):
                attempt = action(pid, name, expected)
                case['attempts'].append({'id': attempt['id'], 'action': name, 'status': attempt['status']})
                persist()
                return attempt

            run('validate_config', ('observed',))
            run('start', ('observed',))
            observed = run('observe', ('passed',))
            evidence = [r['id'] for r in observed['records'] if r.get('role') in ('ready_failure', 'direct_sql')]
            if len(evidence) < 2:
                raise RuntimeError('Initial observation did not provide two actual diagnostic records.')
            fixed = re.sub(r'^(\s*DB_HOST:\s*)[^\r\n]+',
                           lambda m: m.group(1) + project['service'], project['compose'], flags=re.M)
            engine.save({'expected_revision': engine.get_state()['revision'], 'project': {
                'id': pid, 'compose': fixed, 'selected_evidence': evidence,
                'prediction': 'Developer fixture: the API container must use the database service name.',
                'explanation': 'Developer fixture: initial ready fails while direct SQL succeeds; localhost is the API container itself. This text is not learner evidence.'}})
            run('validate_config', ('observed',))
            run('restart_api', ('observed',))
            stale = run('refresh', ('observed',))
            runtime = [r.get('data', {}) for r in stale['records'] if r.get('role') == 'container_identity' and r.get('data', {}).get('service') == 'api']
            if not runtime or runtime[0].get('db_host') == project['service']:
                raise RuntimeError('Expected restart to retain the old DB_HOST, but actual runtime did not demonstrate that.')
            for name in ('apply', 'check_ready', 'write_note', 'recreate_api', 'check_api_persistence',
                         'down', 'up', 'check_stack_persistence', 'stop_db', 'check_outage',
                         'start_db', 'check_recovery', 'verify'):
                expected = ('observed',) if name in ('apply', 'recreate_api', 'down', 'up', 'stop_db', 'start_db') else ('passed',)
                run(name, expected)
            final = engine.get_state()['projects'][pid]
            case.update(status='passed', validation=final['validation'], note_id=final['attempt_note']['NoteId'])
            persist()
        report['status'] = 'passed'
        return 0
    except Exception as exc:
        report.update(status='failed', reason=str(exc))
        print('FAILED: ' + str(exc), file=sys.stderr)
        return 1
    finally:
        for pid in projects:
            try:
                attempt = action(pid, 'pause', ('observed',))
                report['cleanup'].append({'project_id': pid, 'status': 'stopped', 'attempt_id': attempt['id']})
            except Exception as exc:
                report['cleanup'].append({'project_id': pid, 'status': 'needs_review', 'reason': str(exc)})
        report['evidence'] = engine.export()
        engine.close()
        persist()
        print('Report: ' + str(report_path))
        print('This report does not mark any learner task complete. Volumes have not been deleted.')


if __name__ == '__main__':
    raise SystemExit(main())
