"""Run trusted learner Python in a disposable process; this is not a security sandbox."""
from __future__ import annotations
import copy
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time

MAX_OUTPUT = 65536
MAX_CODE = 50000


def _same(a, b):
    if type(a) is not type(b):
        return False
    if type(a) is dict:
        return a.keys() == b.keys() and all(_same(a[k], b[k]) for k in a)
    if type(a) in (list, tuple):
        return len(a) == len(b) and all(_same(x,y) for x,y in zip(a,b))
    return a == b


def _json_value(value):
    if value is None or type(value) in (bool, int, str):
        return True
    if type(value) is float:
        return math.isfinite(value)
    if type(value) is list:
        return all(_json_value(v) for v in value)
    if type(value) is dict:
        return all(type(k) is str and _json_value(v) for k,v in value.items())
    return False


class ConsumptionProbe:
    """An advertised iterable: pulling an element beyond the contract fails."""
    def __init__(self, values, maximum):
        self.values = copy.deepcopy(values)
        self.maximum = maximum
        self.consumed = 0

    def __iter__(self):
        for value in self.values:
            if self.consumed >= self.maximum:
                raise AssertionError('读取了停止边界之后的记录')
            self.consumed += 1
            yield value


def _child(request_path, response_path):
    request = json.loads(Path(request_path).read_text(encoding='utf-8'))
    try:
        if os.name == 'posix':
            import resource
            resource.setrlimit(resource.RLIMIT_FSIZE, (262144, 262144))
            seconds = max(1, math.ceil(request['timeout']) + 1)
            resource.setrlimit(resource.RLIMIT_CPU, (seconds, seconds))
            resource.setrlimit(resource.RLIMIT_AS, (512 * 1024 * 1024, 512 * 1024 * 1024))
    except (ImportError, OSError, ValueError):
        pass
    namespace = {'__name__': 'learner_solution'}
    try:
        exec(compile(request['code'], 'learner_solution.py', 'exec'), namespace)
        function = namespace.get(request['entrypoint'])
        if not callable(function):
            raise TypeError('缺少可调用函数 ' + request['entrypoint'])
    except Exception as exc:
        response = {'error': {'code': 'code_load_error', 'type': type(exc).__name__, 'message': str(exc)[:2000]}, 'observations': []}
        Path(response_path).write_text(json.dumps(response, ensure_ascii=False), encoding='utf-8')
        return 1
    observations = []
    for case in request['cases']:
        calls = []
        for repeat in range(2):
            inputs = copy.deepcopy(case['input'])
            before = copy.deepcopy(inputs)
            probe = None
            if 'max_consumed' in case:
                probe = ConsumptionProbe(inputs['records'], case['max_consumed'])
            try:
                if request['entrypoint'] == 'summarize':
                    actual = function(inputs['values'])
                elif request['entrypoint'] == 'classify':
                    actual = function(inputs['ticket'])
                else:
                    actual = function(probe if probe is not None else inputs['records'], inputs.get('limit'))
                if not _json_value(actual):
                    raise TypeError('返回值必须是有限、严格JSON类型的合同结构')
                # Cap the evidence itself before writing the protocol file.
                if len(json.dumps(actual, ensure_ascii=False, allow_nan=False)) > 12000:
                    raise ValueError('返回结构超过本练习证据长度限制')
                call = {'actual': actual, 'exception': None}
            except Exception as exc:
                call = {'actual': None, 'exception': {'type': type(exc).__name__, 'message': str(exc)[:1500]}}
            call['input_unchanged'] = _same(inputs, before)
            if probe is not None:
                call['input_unchanged'] = call['input_unchanged'] and _same(probe.values, before['records'])
                call['consumed'] = probe.consumed
            calls.append(call)
        observations.append({'id': case['id'], 'calls': calls})
    Path(response_path).write_text(json.dumps({'observations': observations, 'error': None}, ensure_ascii=False, allow_nan=False), encoding='utf-8')
    return 0


def _kill(process):
    if process.poll() is not None:
        return
    try:
        if os.name == 'posix':
            os.killpg(process.pid, signal.SIGKILL)
        elif os.name == 'nt':
            subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=2, check=False)
            if process.poll() is None:
                process.kill()
        else:
            process.kill()
    except (OSError, subprocess.SubprocessError):
        try:
            process.kill()
        except OSError:
            pass


def evaluate(task_id, code, timeout=3.0, mode='check', cancel_event=None, predictions=None):
    """Public cases for run; public + hidden for check; custom minute cases run too.

    timeout is one total process deadline, not a deadline per test. Expected values
    stay in this parent process. stdout never acts as the result protocol.
    """
    import rules_tasks
    start = time.monotonic()
    task = rules_tasks.get_task(task_id)
    cases = rules_tasks.validation_cases(task_id, mode)
    custom, custom_errors = rules_tasks.custom_validation_cases(task_id, predictions or [])
    cases += custom
    result = {'status': 'failed', 'case_results': [], 'stdout': '', 'stderr': '',
              'returncode': None, 'timed_out': False, 'cancelled': False,
              'output_truncated': False, 'stdout_truncated': False, 'stderr_truncated': False,
              'elapsed_ms': 0, 'planned_cases': len(cases), 'error': None,
              'custom_input_errors': custom_errors, 'mode': mode, 'task_id': task_id,
              'evidence_kind': task['evidence_kind'], 'provided_demo': task['provided_demo'],
              'understanding_verified': False, 'independent_mastery': False}
    def finish():
        result['elapsed_ms'] = round((time.monotonic() - start) * 1000)
        return result
    if not isinstance(code, str) or len(code) > MAX_CODE:
        result['error'] = {'code': 'invalid_code', 'message': '代码必须是最多50000字符的文本。'}
        return finish()
    if type(timeout) not in (int,float) or not math.isfinite(timeout) or timeout <= 0:
        raise ValueError('timeout must be a finite positive number')
    if cancel_event is not None and cancel_event.is_set():
        result.update(status='incomplete', cancelled=True, error={'code':'cancelled','message':'执行前已取消。'})
        return finish()
    wire_cases = [{k:v for k,v in c.items() if k in ('id','input','max_consumed')} for c in cases]
    request = {'code': code, 'entrypoint': task['entrypoint'], 'cases': wire_cases, 'timeout': timeout}
    try:
        with tempfile.TemporaryDirectory(prefix='careergym-rules-') as directory:
            root = Path(directory)
            request_path, response_path = root/'request.json', root/'response.json'
            out_path, err_path = root/'stdout.txt', root/'stderr.txt'
            request_path.write_text(json.dumps(request, ensure_ascii=False, allow_nan=False), encoding='utf-8')
            environment = {k:v for k,v in os.environ.items() if not k.startswith('PYTHON')}
            environment.update(PYTHONDONTWRITEBYTECODE='1', PYTHONIOENCODING='utf-8')
            with out_path.open('wb') as out, err_path.open('wb') as err:
                process = subprocess.Popen([sys.executable, '-I', '-B', str(Path(__file__).resolve()),
                                            '--child', str(request_path), str(response_path)],
                                           cwd=root, env=environment, stdout=out, stderr=err,
                                           start_new_session=os.name == 'posix')
                deadline = start + timeout
                try:
                    while process.poll() is None:
                        if cancel_event is not None and cancel_event.is_set():
                            result['cancelled'] = True
                            _kill(process)
                            break
                        if time.monotonic() >= deadline:
                            result['timed_out'] = True
                            _kill(process)
                            break
                        if out_path.stat().st_size > MAX_OUTPUT or err_path.stat().st_size > MAX_OUTPUT:
                            result['output_truncated'] = True
                            _kill(process)
                            break
                        try:
                            process.wait(timeout=min(.025, max(.001, deadline - time.monotonic())))
                        except subprocess.TimeoutExpired:
                            pass
                finally:
                    if process.poll() is None:
                        _kill(process)
                    process.wait(timeout=3)
                result['returncode'] = process.returncode
            for name, path in (('stdout',out_path),('stderr',err_path)):
                with path.open('rb') as stream:
                    data = stream.read(MAX_OUTPUT + 1)
                result[name + '_truncated'] = len(data) > MAX_OUTPUT
                result[name] = data[:MAX_OUTPUT].decode('utf-8','replace')
            result['output_truncated'] = result['output_truncated'] or result['stdout_truncated'] or result['stderr_truncated']
            if result['cancelled'] or result['timed_out'] or result['output_truncated']:
                cause = 'cancelled' if result['cancelled'] else 'timeout' if result['timed_out'] else 'output_limit'
                result.update(status='incomplete', error={'code':cause, 'message':'执行未得到完整结果；保留代码与输出，不计通过。'})
                return finish()
            if response_path.exists() and response_path.stat().st_size <= 262144:
                try:
                    response = json.loads(response_path.read_text(encoding='utf-8'))
                except (ValueError, UnicodeError):
                    response = None
            else:
                response = None
            if result['returncode'] != 0:
                result['error'] = (response or {}).get('error') or {'code':'process_exit','message':'Python进程非零退出，未认证任何案例。'}
                return finish()
            if not isinstance(response, dict) or not isinstance(response.get('observations'), list):
                result['error'] = {'code':'invalid_protocol','message':'缺少完整执行回执，不能用终端文字当返回值。'}
                return finish()
            observations = response['observations']
            if len(observations) != len(cases) or any(o.get('id') != c['id'] for o,c in zip(observations,cases)):
                result['error'] = {'code':'invalid_protocol','message':'案例回执不完整或身份不匹配。'}
                return finish()
            for case, observation in zip(cases, observations):
                calls = observation.get('calls', [])
                correct = len(calls) == 2
                messages = []
                for call in calls:
                    if case.get('expected_exception'):
                        matches = isinstance(call.get('exception'),dict) and call['exception'].get('type') == case['expected_exception']
                    else:
                        matches = call.get('exception') is None and rules_tasks.strict_equal(call.get('actual'), case['expected'])
                    if not matches:
                        correct = False
                        messages.append('实际返回/异常与合同不符（字段与类型也需一致）。')
                    if call.get('input_unchanged') is not True:
                        correct = False
                        messages.append('调用修改了原输入。')
                repeat_same = len(calls) == 2 and _same(calls[0], calls[1])
                if not repeat_same:
                    correct = False
                    messages.append('同一输入重复调用结果或消费行为不一致。')
                first = calls[0] if calls else {}
                result['case_results'].append({'id':case['id'], 'case_id':case['id'], 'title':case['title'],
                    'visibility':case.get('visibility','custom'), 'input':case['input'],
                    'input_text':json.dumps(case['input'],ensure_ascii=False),
                    'expected':case.get('expected'), 'expected_exception':case.get('expected_exception'),
                    'actual':first.get('actual'), 'error':first.get('exception'),
                    'status':'passed' if correct else 'failed', 'message':' '.join(dict.fromkeys(messages)) or '两次真实调用与合同一致；输入未改变。',
                    'input_unchanged':all(c.get('input_unchanged') is True for c in calls),
                    'repeat_consistent':repeat_same, 'consumed':first.get('consumed'),
                    'max_consumed':case.get('max_consumed')})
            result['status'] = 'passed' if result['case_results'] and all(c['status']=='passed' for c in result['case_results']) else 'failed'
            if custom_errors:
                result['status'] = 'failed'
                result['error'] = {'code':'custom_input_invalid','message':'有自选输入未能执行；请查看逐行错误，不能把忽略这些行当作全部通过。'}
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        result.update(status='incomplete', error={'code':'runner_error','message':str(exc)[:2000]})
    return finish()


if __name__ == '__main__':
    if len(sys.argv) != 4 or sys.argv[1] != '--child':
        raise SystemExit('This module is invoked by the local rules runner.')
    raise SystemExit(_child(sys.argv[2], sys.argv[3]))
