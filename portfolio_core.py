"""Read-only project catalog and explicit local project construction commands.

Copying course files is recorded as supplied material, never learner mastery.
No command in this module logs in, creates a remote, commits, or pushes.
"""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import uuid

ROOT = Path(__file__).resolve().parent
TEMPLATES = ROOT / 'portfolio' / 'templates'
PROJECTS = ('ops-data-pipeline', 'support-ticket-api', 'delivery-risk-ml',
            'shift-quality-lab', 'shift-allocation-pg', 'roster-optimizer')
SKIP_DIRS = {'.git', '.venv', 'venv', '__pycache__', '.pytest_cache', '.mypy_cache',
             '.careergym', 'node_modules', 'runtime', 'artifacts', 'evidence'}
SKIP_NAMES = {'.DS_Store', 'LOCAL_VERIFICATION.json'}


class PortfolioError(Exception):
    pass


class JsonArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        raise PortfolioError(message)


def now():
    return datetime.now(timezone.utc).isoformat()


def read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        raise PortfolioError(f'无法读取完整JSON文件：{Path(path).name}') from exc


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    try:
        temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def relative_path(value):
    if not isinstance(value, str) or not value or '\\' in value or ':' in value:
        raise PortfolioError('需要包内相对文件路径。')
    path = PurePosixPath(value)
    if path.is_absolute() or any(p in ('..', '.') for p in path.parts):
        raise PortfolioError('文件路径不能离开项目。')
    return path


def inside(root, relative, must_exist=False):
    part = relative_path(relative)
    root = Path(root).resolve()
    candidate = root.joinpath(*part.parts)
    current = root
    for component in part.parts:
        current = current / component
        if current.is_symlink():
            raise PortfolioError('不跟随项目中的符号链接。')
    if not candidate.resolve().is_relative_to(root):
        raise PortfolioError('文件路径不能离开项目。')
    if must_exist and not candidate.is_file():
        raise PortfolioError(f'缺少项目文件：{relative}')
    return candidate


def template(project_id):
    if project_id not in PROJECTS:
        raise PortfolioError('未知实操项目。')
    return TEMPLATES / project_id


def load_guide(project_id):
    base = template(project_id)
    guide = read_json(base / 'handbook.json')
    if guide.get('schema_version') != 1 or guide.get('id') != project_id:
        raise PortfolioError('项目手册身份或版本不匹配。')
    seen = set()
    for phase in guide.get('phases', []):
        pid = phase.get('id')
        if not isinstance(pid, str) or not re.fullmatch(r'[a-zA-Z0-9_-]+', pid) or pid in seen:
            raise PortfolioError('阶段编号无效或重复。')
        seen.add(pid)
        for path in phase.get('copy_files', []):
            inside(base / 'reference', path, True)
    if not seen:
        raise PortfolioError('项目缺少构建阶段。')
    return guide


def reference_files(project_id):
    base = template(project_id) / 'reference'
    files = []
    for path in sorted(base.rglob('*')):
        rel = path.relative_to(base)
        if any(p in SKIP_DIRS for p in rel.parts) or path.name in SKIP_NAMES or path.suffix == '.pyc':
            continue
        if path.is_symlink():
            raise PortfolioError('参考项目包含符号链接。')
        if path.is_file():
            files.append(rel.as_posix())
    return files


def catalog():
    from workspace import APP_VERSION
    guides = [load_guide(i) for i in PROJECTS]
    market_path = ROOT / 'portfolio' / 'market.json'
    market = read_json(market_path) if market_path.exists() else {'summary': '岗位资料正在整理。', 'roles': [], 'sources': []}
    return {'schema_version': 1, 'version': APP_VERSION, 'projects': [
        {k: guide[k] for k in ('id', 'title', 'title_en', 'goal', 'role_targets')} |
        {'phases_count': len(guide['phases']), 'href': '/projects?project=' + guide['id'],
         'provider_supplied': True, 'full_scope_completed': False}
        for guide in guides], 'market': market,
        'publication_guide': '/portfolio-publish.html', 'automatic_mastery': False}


def project_file(project_id, path):
    if path not in reference_files(project_id):
        raise PortfolioError('只能查看手册项目内已登记的参考文件。')
    file = inside(template(project_id) / 'reference', path, True)
    if file.stat().st_size > 500_000:
        raise PortfolioError('此文件过大，请在解压目录中查看。')
    try:
        content = file.read_text(encoding='utf-8')
    except UnicodeError as exc:
        raise PortfolioError('此文件不是可预览的UTF-8文本。') from exc
    return {'path': path, 'content': content, 'kind': 'text', 'provided': True}


def metadata(project_dir):
    root = Path(project_dir).resolve()
    path = inside(root, '.careergym/project.json', True)
    record = read_json(path)
    if (not isinstance(record, dict) or type(record.get('schema_version')) is not int
            or record.get('schema_version') != 1 or record.get('project_id') not in PROJECTS
            or not isinstance(record.get('materials_applied'), list)
            or not isinstance(record.get('supplied_hashes'), dict)
            or not isinstance(record.get('history'), list)):
        raise PortfolioError('项目身份不完整；原文件未更改。')
    return root, record


def create(project_id, destination):
    guide = load_guide(project_id)
    dest = Path(destination).absolute()
    if dest.exists() or dest.is_symlink():
        raise PortfolioError('目标目录已经存在；请选择新的项目目录，不覆盖已有项目。')
    dest.parent.mkdir(parents=True, exist_ok=True)
    pending = Path(tempfile.mkdtemp(prefix='.careergym-new-', dir=dest.parent))
    try:
        starter = template(project_id) / 'starter'
        if not starter.is_dir():
            raise PortfolioError('项目起点文件缺失。')
        for file in sorted(starter.rglob('*')):
            rel = file.relative_to(starter).as_posix()
            if file.is_symlink():
                raise PortfolioError('起点材料不能包含符号链接。')
            if file.is_file() and not any(p in SKIP_DIRS for p in file.relative_to(starter).parts) and file.suffix != '.pyc':
                target = inside(pending, rel)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(file, target)
        record = {'schema_version': 1, 'project_id': project_id, 'created_at': now(),
                  'materials_applied': [], 'supplied_hashes': {}, 'history': [],
                  'provider_supplied': True, 'learner_mastery': False, 'independent_change_verified': False}
        atomic_json(pending / '.careergym/project.json', record)
        pending.rename(dest)
    finally:
        if pending.exists():
            shutil.rmtree(pending)
    return {'ok': True, 'project_id': project_id, 'project_dir': str(dest),
            'provided': True, 'learner_mastery': False, 'next_phase': guide['phases'][0]['id']}


def apply(project_dir, phase_id, replace_with_backup=False):
    root, record = metadata(project_dir)
    guide = load_guide(record['project_id'])
    phase = next((p for p in guide['phases'] if p['id'] == phase_id), None)
    if phase is None:
        raise PortfolioError('未知构建阶段。')
    changes, conflicts, identical = [], [], []
    for rel in dict.fromkeys(phase.get('copy_files', [])):
        source = inside(template(record['project_id']) / 'reference', rel, True)
        target = inside(root, rel)
        if target.exists() and not target.is_file():
            raise PortfolioError(f'目标不是普通文件：{rel}')
        payload = source.read_bytes()
        if target.exists() and target.read_bytes() == payload:
            identical.append(rel)
            continue
        if target.exists():
            conflicts.append(rel)
        changes.append((rel, target, payload))
    if conflicts and not replace_with_backup:
        raise PortfolioError('以下文件已有不同内容，未复制任何材料：' + ', '.join(conflicts) +
                             '。先比较自己的修改；确认保留备份再替换时增加 --replace-with-backup。')
    operation = uuid.uuid4().hex
    backup = inside(root, '.careergym/backups/' + operation)
    before = {rel: target.read_bytes() if target.exists() else None for rel, target, _ in changes}
    for rel in conflicts:
        file = inside(root, '.careergym/backups/' + operation + '/' + rel)
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(before[rel])
    try:
        for rel, target, payload in changes:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(payload)
            record['supplied_hashes'][rel] = hashlib.sha256(payload).hexdigest()
        if phase_id not in record['materials_applied']:
            record['materials_applied'].append(phase_id)
        record['history'].append({'at': now(), 'phase': phase_id, 'action': 'provided_materials_copied',
                                  'files': [r for r, _, _ in changes], 'backup': operation if conflicts else None})
        atomic_json(root / '.careergym/project.json', record)
    except BaseException:
        for rel, target, _ in changes:
            if before[rel] is None:
                target.unlink(missing_ok=True)
            else:
                target.write_bytes(before[rel])
        raise
    return {'ok': True, 'project_id': record['project_id'], 'phase': phase_id,
            'copied': [r for r, _, _ in changes], 'already_identical': identical,
            'backup_directory': str(backup) if conflicts else None, 'phase_completed': False,
            'learner_mastery': False, 'message': '仅复制课程提供材料；请继续执行手册命令、检查和独立修改。'}


def source_files(root):
    root = Path(root)
    result = []
    for file in sorted(root.rglob('*')):
        rel = file.relative_to(root)
        if any(p in SKIP_DIRS for p in rel.parts) or file.name in SKIP_NAMES or file.suffix == '.pyc':
            continue
        if file.is_symlink():
            raise PortfolioError('源文件不能包含符号链接：' + rel.as_posix())
        if file.is_file():
            result.append((rel.as_posix(), file))
    return result


def digest(root):
    h = hashlib.sha256()
    for rel, file in source_files(root):
        h.update(rel.encode('utf-8') + b'\0' + hashlib.sha256(file.read_bytes()).digest())
    return h.hexdigest()


def execute(argv, root, timeout=120):
    started = time.monotonic()
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        kw = {'start_new_session': True} if os.name != 'nt' else {'creationflags': subprocess.CREATE_NEW_PROCESS_GROUP}
        proc = subprocess.Popen(argv, cwd=root, stdout=out, stderr=err, env={**os.environ, 'PYTHONIOENCODING': 'utf-8', 'PYTHONDONTWRITEBYTECODE': '1'}, **kw)
        timed_out = False
        try:
            proc.wait(timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            if os.name == 'nt':
                subprocess.run(['taskkill', '/PID', str(proc.pid), '/T', '/F'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                try: os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError: pass
            proc.wait()
        streams = []
        truncated = False
        for stream in (out, err):
            stream.seek(0)
            data = stream.read(100_001)
            truncated |= len(data) > 100_000
            streams.append(data[:100_000].decode('utf-8', errors='replace'))
    return {'argv': argv[1:], 'returncode': proc.returncode, 'stdout': streams[0], 'stderr': streams[1],
            'timed_out': timed_out, 'output_truncated': truncated, 'seconds': round(time.monotonic() - started, 3)}


def verify(project_dir, python=None):
    root, record = metadata(project_dir)
    guide = load_guide(record['project_id'])
    missing = [p for p in reference_files(record['project_id']) if not inside(root, p).is_file()]
    if missing:
        raise PortfolioError('项目尚未构建完整，先按阶段补齐：' + ', '.join(missing))
    candidate = root / '.venv' / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
    # Resolving a venv's python symlink selects the base interpreter and loses
    # its site-packages. Preserve the executable's venv location when provided.
    interpreter = str(Path(python).absolute()) if python else str(candidate if candidate.is_file() else Path(sys.executable))
    commands = guide.get('verification', {}).get('commands', [])
    if not commands:
        raise PortfolioError('没有登记真实验收命令。')
    before = digest(root)
    results = []
    for argv in commands:
        if not isinstance(argv, list) or not argv or not all(isinstance(a, str) and a for a in argv):
            raise PortfolioError('验收命令格式无效。')
        if argv[0] != '-m':
            inside(root, argv[0], True)
        result = execute([interpreter, *argv], root)
        results.append(result)
        if result['returncode'] != 0 or result['timed_out']:
            break
    missing_outputs = [p for p in guide['verification'].get('expected_artifacts', []) if not inside(root, p).is_file()]
    after = digest(root)
    passed = len(results) == len(commands) and all(r['returncode'] == 0 and not r['timed_out'] for r in results) and not missing_outputs and before == after
    report = {'schema_version': 1, 'project_id': record['project_id'], 'at': now(),
              'status': 'passed' if passed else 'failed', 'commands': results,
              'source_digest': after, 'source_changed_during_run': before != after,
              'missing_artifacts': missing_outputs, 'python': interpreter,
              'platform': sys.platform, 'provided_reference_validation': True,
              'learner_mastery': False, 'independent_change_verified': False,
              'github_uploaded': False, 'github_ci_verified': False}
    path = inside(root, '.careergym/verification/' + uuid.uuid4().hex + '.json')
    atomic_json(path, report)
    record['last_verification'] = path.relative_to(root).as_posix()
    atomic_json(root / '.careergym/project.json', record)
    result = {'ok': passed, 'report_path': str(path), 'report': report}
    if not passed:
        result['error'] = {'message': '真实验收未通过；请查看报告中的命令、缺失产物和源码变化。'}
    return result


SECRET_PATTERNS = [re.compile(r'(?:gh[pousr]_[A-Za-z0-9]{25,}|github_pat_[A-Za-z0-9_]{35,})'),
                   re.compile(r'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----'),
                   re.compile(r'\bAKIA[0-9A-Z]{16}\b'), re.compile(r'\bsk-[A-Za-z0-9_-]{30,}')]


def publish_check(project_dir):
    root, record = metadata(project_dir)
    files, findings = source_files(root), []
    for rel, file in files:
        if file.name == '.env' or file.name.startswith('.env.') and file.name not in {'.env.example', '.env.template'}:
            findings.append({'path': rel, 'reason': '私有环境文件'})
        if file.suffix.lower() in {'.pem', '.key', '.p12', '.sqlite', '.sqlite3', '.db', '.joblib', '.pkl', '.pyc'}:
            findings.append({'path': rel, 'reason': '私有密钥、运行数据库或可重建模型不进入源码交付'})
        if file.stat().st_size > 5_000_000:
            findings.append({'path': rel, 'reason': '大文件需要单独核对用途'})
        try: lines = file.read_text(encoding='utf-8').splitlines()
        except UnicodeError: continue
        for number, line in enumerate(lines, 1):
            if any(pattern.search(line) for pattern in SECRET_PATTERNS):
                findings.append({'path': rel, 'line': number, 'reason': '疑似凭据；内容不显示'})
    last = record.get('last_verification')
    report = read_json(inside(root, last, True)) if last else None
    current = bool(report and report.get('status') == 'passed' and report.get('source_digest') == digest(root))
    result = {'ok': current and not findings, 'project_id': record['project_id'],
            'verification_current': current, 'findings': findings, 'candidate_files': [r for r, _ in files],
            'excluded_directory_names': sorted(SKIP_DIRS), 'scan_is_exhaustive': False,
            'github_uploaded': False, 'learner_mastery': False,
            'message': '需人工查看文件清单与贡献说明；模式检查不能识别所有私人信息。'}
    if not result['ok']:
        result['error'] = {'message': '当前代码缺少有效验收或交付清单有待处理项。'}
    return result


def export(project_dir, destination):
    root, record = metadata(project_dir)
    check = publish_check(root)
    if not check['ok']:
        return {'ok': False, 'error': {'message': '当前代码缺少有效验收或交付清单有待处理项。'}, 'check': check}
    dest = Path(destination).absolute()
    if dest.exists() or dest.is_symlink() or dest.resolve().is_relative_to(root):
        raise PortfolioError('导出目标必须是项目外的新目录，不覆盖已有文件。')
    dest.parent.mkdir(parents=True, exist_ok=True)
    pending = Path(tempfile.mkdtemp(prefix='.careergym-export-', dir=dest.parent))
    try:
        for rel, file in source_files(root):
            target = inside(pending, rel)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(file, target)
        report = read_json(inside(root, record['last_verification'], True))
        public = {k: report[k] for k in ('schema_version', 'project_id', 'at', 'status', 'source_digest', 'platform', 'learner_mastery', 'independent_change_verified', 'github_uploaded', 'github_ci_verified')}
        public['commands'] = [{k: c[k] for k in ('argv', 'returncode', 'timed_out', 'seconds')} for c in report['commands']]
        public['meaning'] = '提供材料在此开发环境的真实验收；没有证明用户独立完成、真实业务收益或远端CI通过。'
        atomic_json(pending / 'docs/LOCAL_VERIFICATION.json', public)
        pending.rename(dest)
    finally:
        if pending.exists(): shutil.rmtree(pending)
    return {'ok': True, 'project_dir': str(dest), 'files': len(check['candidate_files']) + 1,
            'github_uploaded': False, 'learner_mastery': False,
            'message': '独立源码交付目录已准备；尚未创建Git仓库或上传。'}


def main(argv=None):
    parser = JsonArgumentParser(description='CareerGym：建立真实项目、逐步复制材料、验收与准备GitHub源码')
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('list')
    p = sub.add_parser('guide'); p.add_argument('id', choices=PROJECTS)
    p = sub.add_parser('create'); p.add_argument('id', choices=PROJECTS); p.add_argument('--dest', required=True)
    p = sub.add_parser('apply'); p.add_argument('--project', required=True); p.add_argument('--phase', required=True); p.add_argument('--replace-with-backup', action='store_true')
    p = sub.add_parser('verify'); p.add_argument('--project', required=True); p.add_argument('--python')
    p = sub.add_parser('publish-check'); p.add_argument('--project', required=True)
    p = sub.add_parser('export'); p.add_argument('--project', required=True); p.add_argument('--dest', required=True)
    try:
        args = parser.parse_args(argv)
        if args.command == 'list': result = {'ok': True, **catalog()}
        elif args.command == 'guide': result = {'ok': True, 'guide': load_guide(args.id)}
        elif args.command == 'create': result = create(args.id, args.dest)
        elif args.command == 'apply': result = apply(args.project, args.phase, args.replace_with_backup)
        elif args.command == 'verify': result = verify(args.project, args.python)
        elif args.command == 'publish-check': result = publish_check(args.project)
        else: result = export(args.project, args.dest)
    except (PortfolioError, OSError, ValueError) as exc:
        result = {'ok': False, 'error': {'message': str(exc)}, 'learner_mastery': False}
    print(json.dumps(result, ensure_ascii=True, indent=2))
    return 0 if result.get('ok') else 1


if __name__ == '__main__':
    raise SystemExit(main())
