"""Finite, real-file Python execution for CareerGym's local CSV exercise.

User-written code runs in a child process as the local user. This runner limits
accidental hangs and output, but must not be advertised as a hostile-code sandbox.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import threading
import time

OUTPUT_LIMIT = 32 * 1024
REPORT_LIMIT = 160 * 1024
WORKER = Path(__file__).resolve().with_name("worker.py")
_ACTIVE_PROCESSES = {}
_PROCESS_LOCK = threading.Lock()


def cancel_active_runs(cancel_event):
    """Terminate only runs owned by this exact cancellation event.

    The owner sets the event before calling this function, which also prevents
    its pending runs from starting. There is deliberately no global default:
    closing one workspace must not cancel another workspace in this process.
    """
    if cancel_event is None:
        return
    with _PROCESS_LOCK:
        active = [process for process, owner in _ACTIVE_PROCESSES.items()
                  if owner is cancel_event]
    for process in active:
        _stop(process)


def _fingerprint(path: Path):
    try:
        if path.stat().st_size > 8 * 1024 * 1024:
            return None
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(65536), b""):
                digest.update(chunk)
        return digest.hexdigest()
    except OSError:
        return None


def _stop(process: subprocess.Popen):
    if os.name == "nt":
        if process.poll() is not None:
            return
        try:
            subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           timeout=2, check=False)
        except (OSError, subprocess.TimeoutExpired):
            pass
        if process.poll() is None:
            process.kill()
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        except OSError:
            process.kill()
    try:
        process.wait(timeout=2)
    except subprocess.TimeoutExpired:
        pass


def _health_check():
    try:
        completed = subprocess.run([sys.executable, "-I", "-c", "print('ready')"],
                                   capture_output=True, timeout=1.5, check=False)
        return completed.returncode == 0 and completed.stdout.strip() == b"ready"
    except (OSError, subprocess.SubprocessError):
        return False


def run_code(code: str, csv_text: str, kind: str, minimum_qty: int = 3,
             filename: str = "input.csv", timeout: float = 3.0, cancel_event=None) -> dict:
    """Execute a source snapshot on one real UTF-8 CSV file.

    The engine owns input validation, expected results and grading. This function
    reports raw execution evidence, never an assertion that a learner passed.
    """
    started = time.monotonic()
    result = {"actual": None, "stdout": "", "error": None, "duration_ms": 0,
              "timed_out": False, "environment_failure": False,
              "input_unchanged": False, "execution_path": "",
              "runner_healthy": None, "output_truncated": False,
              "time_budget_seconds": timeout}
    if cancel_event is not None and cancel_event.is_set():
        result['error'] = {'type':'ExecutionCancelled','message':'程序正在关闭，本次验证未完成。'}
        return result
    if kind not in ("practice", "challenge"):
        result.update(error={"type": "RunnerConfigurationError", "message": "未知任务种类。"}, environment_failure=True)
        return result
    # Only a simple file name is accepted; an attempt never writes a supplied
    # absolute or traversing path. A fresh parent directory changes on each run.
    if not isinstance(filename, str) or not filename or filename in (".", "..") or any(c in filename for c in ("/", "\\", ":", "\x00")):
        filename = "input.csv"
    timeout = min(15.0, max(0.05, float(timeout)))
    result['time_budget_seconds'] = timeout
    captured = bytearray()
    exceeded = threading.Event()
    lock = threading.Lock()
    process = None
    try:
        with tempfile.TemporaryDirectory(prefix="careergym-run-") as folder:
            directory = Path(folder)
            input_path = directory / filename
            code_path = directory / "learner.py"
            request_path = directory / "request.json"
            report_path = directory / "report.json"
            output_path = directory / "captured-output.txt"
            input_path.write_text(csv_text, encoding="utf-8", newline="")
            code_path.write_text(code, encoding="utf-8", newline="")
            before = _fingerprint(input_path)
            result["execution_path"] = str(input_path)
            request = {"code_path": str(code_path), "input_path": str(input_path),
                       "kind": kind, "minimum_qty": minimum_qty, "output_path": str(output_path)}
            request_path.write_text(json.dumps(request, ensure_ascii=False), encoding="utf-8")
            kwargs = {"cwd": str(directory), "stdin": subprocess.DEVNULL,
                      "stdout": subprocess.PIPE, "stderr": subprocess.STDOUT}
            if os.name == "nt":
                kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
            else:
                kwargs["start_new_session"] = True
            with _PROCESS_LOCK:
                # Register atomically with cancellation, including a second
                # check after writing the temporary source/input files.
                if cancel_event is not None and cancel_event.is_set():
                    result['error'] = {'type':'ExecutionCancelled','message':'程序正在关闭，本次验证未完成。'}
                    return result
                process = subprocess.Popen([sys.executable, "-I", str(WORKER), str(request_path), str(report_path)], **kwargs)
                _ACTIVE_PROCESSES[process] = cancel_event
            if cancel_event is not None and cancel_event.is_set():
                _stop(process)
                result['error'] = {'type':'ExecutionCancelled','message':'程序正在关闭，本次验证未完成。'}

            def drain():
                try:
                    while True:
                        chunk = process.stdout.read(4096)
                        if not chunk:
                            break
                        with lock:
                            room = max(0, OUTPUT_LIMIT - len(captured))
                            captured.extend(chunk[:room])
                            if len(chunk) > room:
                                exceeded.set()
                except (OSError, ValueError):
                    pass

            reader = threading.Thread(target=drain, daemon=True)
            reader.start()
            deadline = time.monotonic() + timeout
            while process.poll() is None:
                if cancel_event is not None and cancel_event.is_set():
                    _stop(process)
                    result['error'] = {'type':'ExecutionCancelled','message':'程序正在关闭，本次验证未完成。'}
                    break
                if exceeded.is_set():
                    _stop(process)
                    result["output_truncated"] = True
                    result["error"] = {"type": "OutputLimitExceeded", "message": "输出超过32 KiB，请减少打印内容后重试。"}
                    break
                if time.monotonic() >= deadline:
                    _stop(process)
                    result["timed_out"] = True
                    result["runner_healthy"] = _health_check()
                    result["error"] = {
                        "type": "ExecutionTimeout",
                        "message": "本次执行超出时间预算；运行器健康检查正常。请检查循环是否能结束。" if result["runner_healthy"] else "执行超时，原因待判；运行器健康检查未通过，请稍后重试。",
                    }
                    break
                time.sleep(0.01)
            if cancel_event is not None and cancel_event.is_set() and not result['error']:
                result['error'] = {'type':'ExecutionCancelled','message':'程序正在关闭，本次验证未完成。'}
            if os.name != "nt":
                # The child owns its process group; clean up descendants even
                # when a learner-spawned child outlives a completed function.
                _stop(process)
            result['exit_code'] = process.poll()
            # A child inheriting stdout must not block this process indefinitely.
            reader.join(timeout=0.3)
            with lock:
                pipe_output = bytes(captured).decode("utf-8", errors="replace")
            if not result["error"]:
                if exceeded.is_set():
                    result["output_truncated"] = True
                    result["error"] = {"type": "OutputLimitExceeded", "message": "输出超过32 KiB，请减少打印内容后重试。"}
                elif report_path.is_file() and report_path.stat().st_size <= REPORT_LIMIT:
                    try:
                        report = json.loads(report_path.read_text(encoding="utf-8"))
                        if not isinstance(report, dict) or not all(k in report for k in ("actual", "stdout", "error")):
                            raise ValueError("invalid worker report")
                        result["actual"] = report["actual"]
                        result["error"] = report["error"]
                        result["stdout"] = str(report["stdout"])
                        result["output_truncated"] = bool(result["error"] and result["error"].get("type") == "OutputLimitExceeded")
                    except (OSError, ValueError, UnicodeError):
                        result["environment_failure"] = True
                        result["error"] = {"type": "RunnerReportError", "message": "运行器未能读取执行报告，本次验证未完成。"}
                else:
                    # os._exit or a native crash has no valid learner report.
                    # Its cause is unknown; don't assert an infrastructure fault.
                    result["runner_healthy"] = _health_check()
                    result["environment_failure"] = not result["runner_healthy"]
                    result["error"] = {"type": "ExecutionTerminated", "message": f"子进程结束但没有完整报告（退出码 {process.returncode}），本次验证未完成。"}
            if not result["stdout"] and output_path.is_file():
                with output_path.open("rb") as handle:
                    result["stdout"] = handle.read(OUTPUT_LIMIT).decode("utf-8", errors="replace")
            combined = (result["stdout"] + pipe_output).encode("utf-8", errors="replace")
            if len(combined) > OUTPUT_LIMIT:
                result["output_truncated"] = True
            result["stdout"] = combined[:OUTPUT_LIMIT].decode("utf-8", errors="replace")
            result["input_unchanged"] = before is not None and _fingerprint(input_path) == before
            if process.stdout and not reader.is_alive():
                process.stdout.close()
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        if process is not None:
            _stop(process)
        result["environment_failure"] = True
        result["error"] = {"type": "RunnerUnavailable", "message": f"运行环境无法完成本次执行：{type(exc).__name__}。草稿已保留。"}
    finally:
        if process is not None:
            with _PROCESS_LOCK:
                _ACTIVE_PROCESSES.pop(process, None)
        result["duration_ms"] = round((time.monotonic() - started) * 1000)
    return result
