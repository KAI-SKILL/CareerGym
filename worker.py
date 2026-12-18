"""Execute one learner function in a child process.

This is process isolation for trusted, self-authored local exercises. It is not
a security sandbox for hostile Python programs.
"""
from __future__ import annotations

import contextlib
import io
import json
import os
from pathlib import Path
import sys
import traceback

OUTPUT_LIMIT = 32 * 1024
RETURN_LIMIT = 32 * 1024


class OutputLimitExceeded(Exception):
    pass


class MissingFunctionError(Exception):
    pass


class ReturnFormatError(Exception):
    pass


class BoundedOutput(io.TextIOBase):
    """UTF-8 byte-capped captured output; no unbounded StringIO growth."""

    def __init__(self, limit: int = OUTPUT_LIMIT, capture_path: Path | None = None):
        super().__init__()
        self.limit = limit
        self.data = bytearray()
        self.exceeded = False
        self.capture_path = capture_path
        if capture_path is not None:
            capture_path.write_bytes(b"")

    @property
    def encoding(self):
        return "utf-8"

    def writable(self):
        return True

    def write(self, value):
        if not isinstance(value, str):
            raise TypeError("write() argument must be str")
        encoded = value.encode("utf-8", errors="replace")
        remaining = max(0, self.limit - len(self.data))
        portion = encoded[:remaining]
        self.data.extend(portion)
        if self.capture_path is not None and portion:
            with self.capture_path.open("ab") as capture:
                capture.write(portion)
        if len(encoded) > remaining:
            self.exceeded = True
            raise OutputLimitExceeded("输出超过32 KiB，请减少打印内容后重试。")
        return len(value)

    def value(self):
        return self.data.decode("utf-8", errors="replace")


def error_info(exc: BaseException, code_path: Path) -> dict:
    try:
        message = str(exc)[:2000]
    except BaseException:
        message = "异常无法转换为文字。"
    result = {"type": type(exc).__name__, "message": message}
    if isinstance(exc, SyntaxError):
        result["line"] = exc.lineno
        result["offset"] = exc.offset
    else:
        frames = traceback.extract_tb(exc.__traceback__)
        for frame in reversed(frames):
            if frame.filename == str(code_path):
                result["line"] = frame.lineno
                break
    return result


def serializable_result(value):
    """Preserve int/bool distinctions while bounding returned JSON size."""
    encoder = json.JSONEncoder(ensure_ascii=False, allow_nan=False)
    fragments = []
    byte_count = 0
    try:
        for fragment in encoder.iterencode(value):
            byte_count += len(fragment.encode("utf-8"))
            if byte_count > RETURN_LIMIT:
                raise ReturnFormatError("返回内容超过32 KiB；本课只需要两个整数。")
            fragments.append(fragment)
        return json.loads("".join(fragments))
    except ReturnFormatError:
        raise
    except (TypeError, ValueError, RecursionError) as exc:
        raise ReturnFormatError("返回值无法表示为JSON；请返回包含两个整数的字典。") from exc


def execute(request: dict) -> dict:
    code_path = Path(request["code_path"])
    input_path = Path(request["input_path"])
    output = BoundedOutput(capture_path=Path(request["output_path"]))
    result = {"actual": None, "stdout": "", "error": None}
    try:
        # A resource limit is a guard against accidental allocation on platforms
        # that support it, not an assertion of secure code confinement.
        if os.name == "posix":
            try:
                import resource
                resource.setrlimit(resource.RLIMIT_AS, (512 * 1024 * 1024,) * 2)
            except (ImportError, ValueError, OSError):
                pass
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            namespace = {"__name__": "__learner__", "__file__": str(code_path)}
            code = code_path.read_text(encoding="utf-8")
            exec(compile(code, str(code_path), "exec"), namespace, namespace)
            name = "summarize_orders" if request["kind"] == "practice" else "summarize_large_orders"
            function = namespace.get(name)
            if not callable(function):
                raise MissingFunctionError(f"请定义函数 {name}，保留题目给出的函数名。")
            if request["kind"] == "practice":
                value = function(str(input_path))
            else:
                value = function(str(input_path), request["minimum_qty"])
            if output.exceeded:
                raise OutputLimitExceeded("输出超过32 KiB，请减少打印内容后重试。")
            result["actual"] = serializable_result(value)
    except BaseException as exc:
        result["error"] = error_info(exc, code_path)
    result["stdout"] = output.value()
    return result


def main():
    if len(sys.argv) != 3:
        return 2
    request_path, report_path = map(Path, sys.argv[1:])
    try:
        request = json.loads(request_path.read_text(encoding="utf-8"))
        result = execute(request)
        report_path.write_text(json.dumps(result, ensure_ascii=False, allow_nan=False), encoding="utf-8")
        return 0
    except BaseException as exc:
        # Startup/reporting errors are infrastructure failures. Exceptions from
        # learner execution have already been captured in execute().
        try:
            sys.__stderr__.write("worker infrastructure failure: " + type(exc).__name__ + "\n")
        except BaseException:
            pass
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
