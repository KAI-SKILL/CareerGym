"""Bounded real-process and loopback-HTTP transport for the Docker lab.

No simulated Docker implementation is provided here. Tests may inject a
transport explicitly; that does not create container execution evidence.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener, ProxyHandler

MAX_OUTPUT = 96_000


def _stop_process(process):
    """Stop this command's process group, including a Compose plugin child."""
    if os.name == 'nt':
        if process.poll() is None:
            try:
                subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               timeout=2, check=False)
            except (OSError, subprocess.SubprocessError):
                pass
            if process.poll() is None:
                try:process.kill()
                except ProcessLookupError:pass
    else:
        try:os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:pass
        except OSError:
            if process.poll() is None:
                try:process.kill()
                except ProcessLookupError:pass
    try:process.wait(timeout=2)
    except subprocess.TimeoutExpired:pass


def redact(value, secrets=()):
    if isinstance(value, dict):
        return {k: ('[REDACTED]' if re.search(r'password|secret|token', str(k), re.I)
                    else redact(v, secrets)) for k, v in value.items()}
    if isinstance(value, list):
        return [redact(v, secrets) for v in value]
    if not isinstance(value, str):
        return value
    for secret in secrets:
        if secret:
            value = value.replace(str(secret), '[REDACTED]')
    value = re.sub(r'(?i)(password\s*[:=]\s*)([^\s,;]+)', r'\1[REDACTED]', value)
    return value


class DockerTransport:
    """Arguments are constructed by the engine, never taken from a shell box."""
    real_docker = True

    def __init__(self, docker=None):
        self.docker = docker or os.environ.get('CAREERGYM_DOCKER') or shutil.which('docker')
        self.processes = set()
        self.lock = threading.Lock()
        self.closed = threading.Event()

    def command(self, args, cwd=None, timeout=15, env=None):
        started = time.monotonic()
        argv = [self.docker or 'docker'] + list(args)
        record = {'kind': 'command', 'argv': argv, 'command': subprocess.list2cmdline(argv),
                  'cwd': str(cwd) if cwd else None, 'exit_code': None, 'stdout': '', 'stderr': '',
                  'timeout': False, 'truncated': False}
        if not self.docker:
            record['stderr'] = '未找到Docker命令。请安装或启动Docker Desktop，并重新打开本程序。'
            record['error_category'] = 'docker_missing'
            record['duration_ms'] = 0
            return record
        if self.closed.is_set():
            record['stderr'] = '程序正在关闭，未执行命令。'
            record['error_category'] = 'cancelled'
            record['duration_ms'] = int((time.monotonic()-started)*1000)
            return record
        process_env = dict(os.environ)
        for key in list(process_env):
            if key.startswith('COMPOSE_') or key in {'APP_PORT','LAB_DB_PASSWORD'}:
                process_env.pop(key)
        process_env.update({'COMPOSE_ANSI': 'never', 'DOCKER_CLI_HINTS': 'false'})
        if env:
            process_env.update(env)
        group_options = ({'creationflags': subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW}
                         if os.name == 'nt' else {'start_new_session': True})
        try:
            # close() takes this same lock. It either prevents this launch, or
            # sees the registered child and stops it before returning.
            with self.lock:
                if self.closed.is_set():
                    record.update(stderr='程序正在关闭，未执行命令。', error_category='cancelled',
                                  duration_ms=int((time.monotonic()-started)*1000))
                    return record
                process = subprocess.Popen(argv, cwd=cwd, env=process_env, stdin=subprocess.DEVNULL,
                                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, **group_options)
                self.processes.add(process)
        except OSError as exc:
            record.update(stderr=f'{type(exc).__name__}: {exc}', error_category='process_unavailable')
            record['duration_ms'] = int((time.monotonic()-started)*1000)
            return record
        buffers = {'stdout': bytearray(), 'stderr': bytearray()}
        def consume(stream, key):
            while True:
                chunk = stream.read(8192)
                if not chunk:
                    break
                remain = MAX_OUTPUT-len(buffers[key])
                buffers[key].extend(chunk[:max(0, remain)])
                if len(chunk) > remain:
                    record['truncated'] = True
            stream.close()
        threads = [threading.Thread(target=consume, args=(getattr(process,k),k), daemon=True)
                   for k in buffers]
        for thread in threads:
            thread.start()
        try:
            process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            record['timeout'] = True
            record['error_category'] = 'command_timeout'
            _stop_process(process)
        finally:
            if os.name != 'nt':
                # A CLI/plugin descendant must not outlive its command or
                # hold its output pipes open after the CLI has exited.
                _stop_process(process)
            for thread in threads:
                thread.join(timeout=3)
            with self.lock:
                self.processes.discard(process)
        if self.closed.is_set() and process.returncode != 0:
            record['error_category'] = 'cancelled'
        record.update(exit_code=process.returncode,
                      stdout=buffers['stdout'].decode('utf-8', errors='replace'),
                      stderr=buffers['stderr'].decode('utf-8', errors='replace'),
                      duration_ms=int((time.monotonic()-started)*1000))
        return record

    def http(self, port, path, method='GET', payload=None, timeout=5):
        # Fixed loopback destination; no redirects or environment proxies.
        import http.client
        import socket
        if type(port) is not int or not 1024 <= port <= 65535 or not path.startswith('/'):
            raise ValueError('无效的实验HTTP目标')
        budget = max(0.01, min(float(timeout), 5))
        started = time.monotonic()
        deadline = started + budget
        record = {'kind': 'http', 'method': method,
                  'url': f'http://127.0.0.1:{port}{path}', 'http_status': None,
                  'body': None, 'text': '', 'timeout': False, 'truncated': False,
                  'complete': False}
        if payload is not None:
            record['request_body'] = payload
        connection = http.client.HTTPConnection('127.0.0.1', port, timeout=budget)
        finished = threading.Event()
        def request_body():
            try:
                connection.request(method, path,
                    body=None if payload is None else json.dumps(payload).encode(),
                    headers={'Content-Type':'application/json'})
                response = connection.getresponse()
                record['observed_http_status'] = response.status
                chunks = bytearray()
                while True:
                    remaining = deadline-time.monotonic()
                    if remaining <= 0:
                        raise TimeoutError('HTTP total deadline exceeded')
                    if connection.sock:
                        connection.sock.settimeout(remaining)
                    chunk = response.read1(min(8192, MAX_OUTPUT+1-len(chunks)))
                    if not chunk:
                        break
                    chunks.extend(chunk)
                    if len(chunks)>MAX_OUTPUT:
                        record['truncated']=True
                        break
                if time.monotonic() > deadline:
                    raise TimeoutError('HTTP total deadline exceeded')
                record['text']=chunks[:MAX_OUTPUT].decode('utf-8',errors='replace')
                record['http_status']=response.status
                record['complete']=not record['truncated']
                try:
                    record['body']=json.loads(record['text'])
                except ValueError:
                    pass
            except (OSError, http.client.HTTPException, TimeoutError) as exc:
                record['error']=f'{type(exc).__name__}: {exc}'
                record['timeout']=isinstance(exc,TimeoutError) or time.monotonic() >= deadline
                record['complete']=False
                record['http_status']=None
                record['body']=None
            finally:
                connection.close()
                finished.set()
        thread = threading.Thread(target=request_body, daemon=True)
        thread.start()
        if not finished.wait(budget):
            # A peer sending headers/body one byte at a time must not extend the
            # wall-clock budget. Interrupt the socket rather than waiting for EOF.
            sock=connection.sock
            if sock:
                try:sock.shutdown(socket.SHUT_RDWR)
                except OSError:pass
                try:sock.close()
                except OSError:pass
            result={k:v for k,v in record.items()}
            result.update(timeout=True,complete=False,http_status=None,body=None,
                          error='HTTP total deadline exceeded')
        else:
            result=dict(record)
        result['duration_ms']=int((time.monotonic()-started)*1000)
        return result

    def wait_http(self, port, path, expected=200, timeout=60, max_attempts=30):
        started = time.monotonic()
        records = []
        for _ in range(max_attempts):
            remaining = timeout-(time.monotonic()-started)
            if remaining <= 0 or self.closed.is_set():
                break
            record = self.http(port, path, timeout=min(5, remaining))
            records.append(record)
            if record['http_status'] == expected and record.get('complete') and not record.get('truncated') and not record.get('error') and not record.get('timeout'):
                return True, records
            remaining = timeout-(time.monotonic()-started)
            if remaining > 0:
                self.closed.wait(min(1, remaining))
        return False, records

    def environment(self):
        records = []
        version = self.command(['version', '--format', '{{json .}}'], timeout=5)
        records.append(version)
        if not self.docker:
            return {'status': 'blocked', 'installed': False, 'daemon': False, 'compose': False,
                    'linux': False, 'summary': '环境尚未就绪：没有Docker命令。可先准备实验和阅读文件，实作尚未执行。',
                    'records': records}
        compose = self.command(['compose', 'version', '--short'], timeout=5)
        records.append(compose)
        info = self.command(['info', '--format', '{{.OSType}}'], timeout=5)
        records.append(info)
        daemon = version['exit_code'] == 0 and bool(version['stdout'].strip())
        linux = info['exit_code'] == 0 and info['stdout'].strip() == 'linux'
        has_compose = compose['exit_code'] == 0 and bool(compose['stdout'].strip())
        status = 'ready' if daemon and linux and has_compose else 'blocked'
        reasons = []
        if not daemon:
            reasons.append('Docker服务端不可连接，请检查Docker Desktop和当前context')
        if not has_compose:
            reasons.append('Compose插件不可用')
        if daemon and not linux:
            reasons.append('需要Linux容器模式')
        return {'status': status, 'installed': True, 'daemon': daemon, 'compose': has_compose,
                'linux': linux, 'docker_path': str(self.docker),
                'summary': 'Docker服务端、Compose和Linux容器模式可用。' if status=='ready' else '；'.join(reasons),
                'records': records}

    def close(self):
        with self.lock:
            self.closed.set()
            processes = list(self.processes)
        for process in processes:
            _stop_process(process)
