"""Nine distinct rules tasks with original drafts and immutable execution evidence.

This local trusted learning runner is not an isolation boundary for hostile Python.
Text artifacts are recorded, never machine-certified as learner understanding.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import sys
import threading
import time

from engine import AppError, atomic_write, now
import rules_tasks
import rules_worker

VERSION = "3.8.0-portfolio"
MAX_CODE = 50000
MAX_TEXT = 20000
MAX_TABLE = 50000
TASK_ID = re.compile(r"[a-z][a-z0-9-]{0,79}\Z")
ATTEMPT_ID = re.compile(r"[a-f0-9]{24}\Z")
DRAFT_FIELDS = ("code", "contract", "predictions", "trace", "notes")


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     allow_nan=False, separators=(",", ":")).encode()).hexdigest()


def _text(path, maximum=MAX_CODE):
    if path.is_symlink() or not path.is_file():
        raise OSError("草稿文件不存在、不是普通文件或是符号链接。")
    with path.open("r", encoding="utf-8", newline="") as stream:
        text = stream.read(maximum + 1)
    if len(text) > maximum:
        raise OSError("磁盘草稿超过本任务长度限制；原文件保留。")
    return text


class RulesEngine:
    def __init__(self, root, timeout=3.0):
        base = Path(root).resolve()
        self.root = base / "rules"
        if self.root.is_symlink():
            raise RuntimeError("规则工作区不能是符号链接。")
        self.root.mkdir(parents=True, exist_ok=True)
        self.identity = (self.root.stat().st_dev, self.root.stat().st_ino)
        self.state_path = self.root / "state.json"
        self.lock = threading.RLock()
        self.closed = threading.Event()
        self.running = set()
        self.timeout = timeout
        definitions = rules_tasks.list_tasks()
        if isinstance(definitions, dict):
            definitions = list(definitions.values())
        self.definitions = {item["id"]: copy.deepcopy(item) for item in definitions}
        if not self.definitions:
            raise RuntimeError("没有规则任务定义。")
        self._directory("tasks")
        self._directory("attempts")
        self._directory("requests")
        if self.state_path.exists():
            try:
                if self.state_path.is_symlink():
                    raise ValueError("记录文件不能是符号链接")
                state = json.loads(self.state_path.read_text(encoding="utf-8"))
                self._validate_state(state)
            except (OSError, ValueError, TypeError, KeyError) as exc:
                raise RuntimeError(f"不能读取规则学习记录；没有重置或覆盖原稿：{self.state_path}。{exc}") from exc
            self.state = state
            self._recover()
            self._refresh()
        else:
            tasks = {key: self._new_task(key) for key in self.definitions}
            self.state = {"schema_version": 1, "revision": 0, "stage": "welcome",
                          "active_task": next(iter(tasks)), "tasks": tasks, "history": [],
                          "created_at": now(), "saved_at": now()}
            self._persist(self.state)

    def _directory(self, name):
        stat = self.root.stat()
        if self.root.is_symlink() or (stat.st_dev, stat.st_ino) != self.identity:
            raise AppError("workspace_identity", "规则工作区被替换；已停止写入。", 409)
        path = self.root / name
        if path.is_symlink():
            raise AppError("unsafe_path", "规则工作区目录不能是符号链接。", 409)
        path.mkdir(exist_ok=True)
        return path

    def _code_path(self, task_id, create=False):
        if not isinstance(task_id, str) or not TASK_ID.fullmatch(task_id):
            raise AppError("task_not_found", "规则任务编号不正确。", 404)
        directory = self._directory("tasks") / task_id
        if directory.is_symlink():
            raise AppError("unsafe_path", "任务目录不能是符号链接。", 409)
        if create:
            directory.mkdir(exist_ok=True)
        if not directory.is_dir():
            raise OSError("任务目录不存在；没有新建空稿覆盖。")
        path = directory / "solution.py"
        if path.is_symlink():
            raise AppError("unsafe_path", "任务原稿不能是符号链接。", 409)
        return path

    def _definition(self, definition_id, private=False):
        if definition_id not in self.definitions:
            raise AppError("definition_unavailable", "该规则版本的任务定义不可用，原稿仍保留。", 409)
        return rules_tasks.get_task(definition_id, include_reference=private)

    def _binding(self, definition_id):
        definition = self._definition(definition_id)
        implementations = {}
        for module in (rules_tasks, rules_worker):
            path = Path(module.__file__)
            implementations[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
        return {"rule_version": definition["rule_version"],
                "input_version": definition["input_version"],
                "definition_digest": digest(definition), "executor_digest": digest(implementations)}

    def _new_task(self, definition_id, task_id=None):
        definition = self._definition(definition_id)
        task_id = task_id or definition_id
        path = self._code_path(task_id, create=True)
        if path.exists():
            raise AppError("draft_exists", "任务原稿已存在；没有覆盖已有文件。", 409)
        code = definition.get("starter_code", "")
        atomic_write(path, code)
        return {"id": task_id, "definition_id": definition_id,
                "unit_id": definition["unit_id"], "kind": definition["kind"],
                "title": definition["title"], "code": code, "code_path": str(path),
                "contract": "", "predictions": [], "trace": [], "notes": "",
                "revision": 0, "status": "draft", "help_level": 0,
                "answer_viewed": False, "comparison_available": False, "last_result": None, "validation": None,
                "binding": self._binding(definition_id), "created_at": now(), "saved_at": now()}

    def _validate_state(self, state):
        if not isinstance(state, dict) or state.get("schema_version") != 1:
            raise ValueError("不支持的记录版本")
        if type(state["revision"]) is not int or state["revision"] < 0:
            raise ValueError("记录版本号不正确")
        if not isinstance(state["tasks"], dict) or not isinstance(state["history"], list):
            raise ValueError("任务或尝试索引损坏")
        if state["active_task"] not in state["tasks"]:
            raise ValueError("当前任务不存在")
        for key, task in state["tasks"].items():
            if not TASK_ID.fullmatch(key) or task["id"] != key:
                raise ValueError("任务身份不一致")
            if task["definition_id"] not in self.definitions:
                raise ValueError("任务定义不存在")
            if type(task["revision"]) is not int or task["revision"] < 0:
                raise ValueError("任务版本不正确")
            for name in ("code", "contract", "notes"):
                if not isinstance(task[name], str):
                    raise ValueError("原稿字段损坏")
            for name in ("predictions", "trace"):
                if not isinstance(task[name], list) or any(not isinstance(row, dict) for row in task[name]):
                    raise ValueError("手工工件损坏")
        seen = set()
        for row in state["history"]:
            if not ATTEMPT_ID.fullmatch(row["id"]) or row["id"] in seen or row["task_id"] not in state["tasks"]:
                raise ValueError("尝试索引身份损坏")
            seen.add(row["id"])

    def _persist(self, state):
        self._directory("tasks")
        if self.state_path.is_symlink():
            raise AppError("unsafe_path", "规则记录文件不能是符号链接。", 409)
        state["saved_at"] = now()
        atomic_write(self.state_path, json.dumps(state, ensure_ascii=False, indent=2, allow_nan=False))
        self.state = state

    def _task(self, task_id, state=None):
        if not isinstance(task_id, str) or task_id not in (state or self.state)["tasks"]:
            raise AppError("task_not_found", "没有找到这道规则任务。", 404)
        return (state or self.state)["tasks"][task_id]

    def _payload(self, payload):
        if not isinstance(payload, dict):
            raise AppError("invalid_payload", "请求需要JSON对象。")

    def _ready(self):
        if self.closed.is_set():
            raise AppError("server_closing", "规则工作区正在关闭。", 503)

    def _stale(self, task):
        task["status"] = "needs_recheck" if task.get("last_result") or task.get("validation") else "draft"
        for key in ("last_result", "validation"):
            if task.get(key):
                task[key]["stale"] = True

    def _refresh(self):
        state = copy.deepcopy(self.state)
        changed = False
        for task in state["tasks"].values():
            try:
                code = _text(self._code_path(task["id"]))
                binding = self._binding(task["definition_id"])
            except (OSError, UnicodeError, AppError, KeyError, ValueError) as exc:
                error = {"code": getattr(exc, "code", "draft_unreadable"), "message": str(exc)}
                if task.get("read_error") != error:
                    task["read_error"] = error
                    task["revision"] += 1
                    self._stale(task)
                    changed = True
                continue
            if code != task["code"] or binding != task.get("binding") or task.get("read_error"):
                task["code"] = code
                task["binding"] = binding
                task["code_path"] = str(self._code_path(task["id"]))
                task.pop("read_error", None)
                task["revision"] += 1
                task["saved_at"] = now()
                self._stale(task)
                changed = True
        if changed:
            state["revision"] += 1
            self._persist(state)
        return changed

    def _revision(self, payload, task=None):
        expected = payload.get("expected_revision")
        actual = task["revision"] if task else self.state["revision"]
        if type(expected) is not int or expected != actual:
            raise AppError("version_conflict", "保存或执行前版本已变化；请保留当前内容并比较两份草稿。", 409,
                           {"state": copy.deepcopy(self.state), "task_id": task["id"] if task else None})

    def _editable(self, task):
        if task.get("read_error"):
            raise AppError("draft_unreadable", "原稿文件不可读取；没有用内存副本替代磁盘执行。", 409,
                           {"state": copy.deepcopy(self.state), "read_error": task["read_error"]})

    def _snapshot(self, task):
        snapshot = {key: copy.deepcopy(task[key]) for key in DRAFT_FIELDS}
        snapshot.update(copy.deepcopy(task["binding"]))
        snapshot.update(revision=task["revision"], help_level=task["help_level"],
                        answer_viewed=task["answer_viewed"], comparison_available=task.get("comparison_available", False), code_sha256=hashlib.sha256(task["code"].encode()).hexdigest())
        snapshot["reference_seen_for_definition"] = any(
            item["definition_id"] == task["definition_id"] and item["answer_viewed"]
            for item in self.state["tasks"].values())
        snapshot["fingerprint"] = self._fingerprint(task)
        return snapshot

    def _fingerprint(self, task):
        return digest({**{name: task[name] for name in DRAFT_FIELDS}, "binding": task["binding"],
                       "revision": task["revision"]})

    def get_state(self):
        with self.lock:
            self._refresh()
            return copy.deepcopy(self.state)

    def bootstrap(self):
        import rules_lesson
        with self.lock:
            return {"state": self.get_state(), "lesson": copy.deepcopy(rules_lesson.LESSON),
                    "tasks": [self._definition(key) for key in self.definitions], "version": VERSION,
                    "environment": {"engine": "Python", "python_version": sys.version.split()[0],
                                    "workspace": str(self.root), "timeout_seconds": self.timeout,
                                    "execution_scope": "本机可信练习代码；不是恶意代码安全沙箱。",
                                    "understanding_verified": False}}

    def save(self, payload):
        self._payload(payload)
        with self.lock:
            self._ready()
            changed = self._refresh()
            if changed:
                raise AppError("external_change", "磁盘原稿或规则版本已改变；已读取实际文件，未覆盖。", 409,
                               {"state": copy.deepcopy(self.state)})
            self._revision(payload)
            state = copy.deepcopy(self.state)
            if "stage" in payload:
                if payload["stage"] not in ("welcome", "workbench"):
                    raise AppError("invalid_stage", "规则学习阶段不正确。")
                state["stage"] = payload["stage"]
            if "active_task" in payload:
                self._task(payload["active_task"], state)
                state["active_task"] = payload["active_task"]
            task = None
            if "task" in payload:
                patch = payload["task"]
                if not isinstance(patch, dict):
                    raise AppError("invalid_task", "任务草稿需要对象。")
                task = self._task(patch.get("id"), state)
                if "expected_revision" in patch:
                    self._revision(patch, task)
                self._editable(task)
                before = copy.deepcopy(task)
                for key in ("code", "contract", "notes"):
                    if key in patch:
                        limit = MAX_CODE if key == "code" else MAX_TEXT
                        if not isinstance(patch[key], str) or len(patch[key]) > limit:
                            raise AppError("text_limit", f"{key}需要文本且不超过{limit}字符。")
                        try:
                            patch[key].encode("utf-8")
                        except UnicodeError as exc:
                            raise AppError("invalid_text", "草稿需要有效UTF-8文本；原稿未覆盖。") from exc
                        task[key] = patch[key]
                for key in ("predictions", "trace"):
                    if key in patch:
                        value = patch[key]
                        try:
                            valid = (isinstance(value, list) and len(value) <= 200 and
                                     all(isinstance(row, dict) for row in value) and
                                     len(json.dumps(value, ensure_ascii=False, allow_nan=False)) <= MAX_TABLE)
                        except (ValueError, TypeError, RecursionError):
                            valid = False
                        if not valid:
                            raise AppError("invalid_artifact", f"{key}需要不超过200行、50000字符的对象数组。")
                        task[key] = copy.deepcopy(value)
                if any(task[key] != before[key] for key in DRAFT_FIELDS):
                    task["revision"] += 1
                    task["saved_at"] = now()
                    self._stale(task)
                    if task["code"] != before["code"]:
                        atomic_write(self._code_path(task["id"]), task["code"])
            state["revision"] += 1
            self._persist(state)
            return {"state": copy.deepcopy(self.state), "task": copy.deepcopy(task)}

    def help(self, payload):
        self._payload(payload)
        level = payload.get("level")
        if type(level) is not int or level not in (1, 2, 3):
            raise AppError("invalid_help", "帮助级别需要1、2或3。")
        with self.lock:
            self._ready()
            self._refresh()
            task = self._task(payload.get("task_id"))
            self._revision(payload, task)
            definition = self._definition(task["definition_id"], private=True)
            hints = definition.get("hints", [])
            if len(hints) < 3:
                raise AppError("help_unavailable", "此任务的分级帮助尚未提供。", 503)
            state = copy.deepcopy(self.state)
            task = self._task(task["id"], state)
            task["help_level"] = max(task["help_level"], level)
            task["answer_viewed"] = task["answer_viewed"] or level == 3
            content = {"title": f"第{level}级帮助", "text": hints[level - 1]}
            if level == 3:
                content["code"] = definition.get("reference_code", "")
            state["revision"] += 1
            self._persist(state)
            return {"state": copy.deepcopy(self.state), "task": copy.deepcopy(task), "content": content}

    def new_task(self, payload):
        self._payload(payload)
        with self.lock:
            self._ready()
            self._refresh()
            self._revision(payload)
            source = self._task(payload.get("source_task_id", self.state["active_task"]))
            definition_id = source["definition_id"]
            task = self._new_task(definition_id, definition_id + "-" + secrets.token_hex(5))
            task["title"] += " · 新原稿"
            task["retry_of"] = source["id"]
            state = copy.deepcopy(self.state)
            state["tasks"][task["id"]] = task
            state["active_task"] = task["id"]
            state["stage"] = "workbench"
            state["revision"] += 1
            self._persist(state)
            return {"state": copy.deepcopy(self.state), "task": copy.deepcopy(task), "task_id": task["id"]}

    def _write_immutable(self, directory, attempt_id, value, suffix=".json"):
        if not ATTEMPT_ID.fullmatch(attempt_id):
            raise AppError("invalid_attempt", "尝试编号不正确。")
        path = self._directory(directory) / (attempt_id + suffix)
        encoded = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)
        with path.open("x", encoding="utf-8", newline="") as stream:
            stream.write(encoded)
            stream.flush()
            os.fsync(stream.fileno())
        return path

    def _attempt_base(self, task, mode):
        definition = self._definition(task["definition_id"])
        provided = task["definition_id"] == "minutes-main"
        return {"id": secrets.token_hex(12), "task_id": task["id"], "definition_id": task["definition_id"],
                "unit_id": task["unit_id"], "kind": task["kind"], "title": task["title"],
                "mode": mode, "course_id": "rules", "application_version": VERSION,
                "created_at": now(), "snapshot": self._snapshot(task), "status": "running", "stale": False,
                "evidence_kind": definition.get("evidence_kind", "provided_demo" if provided else "learner_code_execution"),
                "provided_code": provided, "explanation_verified": False, "understanding_verified": False,
                "artifacts_recorded": {"contract": bool(task["contract"].strip()), "prediction_rows": len(task["predictions"]),
                                       "trace_rows": len(task["trace"]), "notes": bool(task["notes"].strip())}}

    def _history(self, attempt):
        summary = {key: copy.deepcopy(attempt[key]) for key in
                   ("id", "task_id", "definition_id", "unit_id", "kind", "mode", "status", "stale",
                    "summary", "created_at", "finished_at", "evidence_kind")}
        summary["attempt_digest"] = digest(attempt)
        return summary

    def _recover(self):
        state = copy.deepcopy(self.state)
        changed = False
        for task in state["tasks"].values():
            request = task.pop("inflight", None)
            if not request:
                continue
            attempt = copy.deepcopy(request)
            path = self._directory("attempts") / (attempt["id"] + ".json")
            if path.exists():
                try:
                    attempt = json.loads(_text(path, 4000000))
                    if attempt["id"] != request["id"] or attempt["snapshot"] != request["snapshot"]:
                        raise ValueError("尝试身份不一致")
                except (OSError, ValueError, KeyError) as exc:
                    raise RuntimeError("未完成尝试的结果损坏；保留原现场，未重放执行。") from exc
            else:
                attempt.update(status="incomplete", stale=True, finished_at=now(), elapsed_ms=None,
                               summary="上次执行的最终响应未知；已保留原稿与请求，没有自动重放。",
                               case_results=[], stdout="", stderr="", returncode=None,
                               error={"type": "InterruptedRun", "message": "进程结束前未保存确定结果。"})
                self._write_immutable("attempts", attempt["id"], attempt)
            if not any(row["id"] == attempt["id"] for row in state["history"]):
                state["history"].append(self._history(attempt))
            task["last_result"] = copy.deepcopy(attempt)
            if attempt["mode"] == "check":
                task["validation"] = copy.deepcopy(attempt)
            self._stale(task)
            task["revision"] += 1
            changed = True
        if changed:
            state["revision"] += 1
            self._persist(state)

    def run(self, payload):
        self._payload(payload)
        mode = payload.get("mode", "run")
        if mode not in ("run", "check"):
            raise AppError("invalid_mode", "请选择run运行或check代码检查。")
        with self.lock:
            self._ready()
            self._refresh()
            task = self._task(payload.get("task_id"))
            self._revision(payload, task)
            self._editable(task)
            if task["id"] in self.running or task.get("inflight"):
                raise AppError("already_running", "这道任务仍在执行；请等待结果，不要重发。", 409)
            if not task["code"].strip():
                raise AppError("code_required", "请先保存要运行的Python代码。")
            request = self._attempt_base(task, mode)
            request["source_path"] = str(self._write_immutable("requests", request["id"], task["code"], ".py"))
            self._write_immutable("requests", request["id"], request)
            state = copy.deepcopy(self.state)
            state["tasks"][task["id"]]["inflight"] = copy.deepcopy(request)
            state["revision"] += 1
            self._persist(state)
            self.running.add(task["id"])
        start = time.monotonic()
        try:
            try:
                result = rules_worker.evaluate(task["definition_id"], request["snapshot"]["code"],
                                               timeout=self.timeout, mode=mode, cancel_event=self.closed,
                                               predictions=copy.deepcopy(request["snapshot"]["predictions"]))
                if not isinstance(result, dict) or result.get("status") not in ("passed", "failed", "incomplete") or not isinstance(result.get("case_results"), list):
                    raise ValueError("执行器返回结构不可验证")
            except Exception as exc:
                result = {"status": "incomplete", "case_results": [], "stdout": "", "stderr": "", "returncode": None,
                          "error": {"type": type(exc).__name__, "message": str(exc)}, "timed_out": False}
            with self.lock:
                self._refresh()
                state = copy.deepcopy(self.state)
                current = self._task(task["id"], state)
                stale = bool(current.get("read_error")) or request["snapshot"]["fingerprint"] != self._fingerprint(current)
                attempt = copy.deepcopy(request)
                try:
                    attempt["form_checks"] = rules_tasks.review_forms(
                        task["definition_id"], request["snapshot"]["contract"],
                        request["snapshot"]["predictions"], request["snapshot"]["trace"])
                except Exception as exc:
                    attempt["form_checks"] = {"status": "incomplete", "manual_review_required": True,
                                              "error": {"type": type(exc).__name__, "message": str(exc)}}
                attempt["execution_result"] = copy.deepcopy(result)
                for key in ("status", "case_results", "stdout", "stderr", "returncode", "timed_out", "cancelled",
                            "output_truncated", "stdout_truncated", "stderr_truncated", "planned_cases",
                            "custom_input_errors", "error", "command", "execution", "independent_mastery"):
                    if key in result:
                        attempt[key] = copy.deepcopy(result[key])
                if self.closed.is_set():
                    attempt["status"] = "incomplete"
                    attempt["error"] = {"type": "CancelledRun", "message": "工作区关闭；本次执行不能记为通过。"}
                attempt.update(stale=stale, finished_at=now(), elapsed_ms=round((time.monotonic() - start) * 1000))
                # Preserve the original request snapshot; later help is a separate fact.
                attempt["assistance_at_finish"] = {
                    "help_level": max(attempt["snapshot"]["help_level"], current["help_level"]),
                    "answer_viewed": attempt["snapshot"]["answer_viewed"] or current["answer_viewed"],
                    "reference_seen_for_definition": any(
                        item["definition_id"] == current["definition_id"] and item["answer_viewed"]
                        for item in state["tasks"].values())}
                if attempt["status"] == "passed":
                    summary = "公开样例运行符合规则；尚未执行完整代码检查。" if mode == "run" else "本次代码通过规定的真实输入检查；手工工件与理解尚未自动认证。"
                    if attempt["provided_code"]:
                        summary = "提供骨架的运行符合规则；不计为学员独立编写能力。"
                else:
                    summary = "本次执行未完成；查看原始错误后再决定是否重试。" if attempt["status"] == "incomplete" else "实际函数结果尚未符合规则；请查看各输入的差异。"
                if stale:
                    summary += "执行期间原稿或规则版本已改变；结果只属于原快照。"
                attempt["summary"] = summary
                attempt["comparison_available"] = True
                self._write_immutable("attempts", attempt["id"], attempt)
                current.pop("inflight", None)
                current["comparison_available"] = True
                current["last_result"] = copy.deepcopy(attempt)
                if mode == "check":
                    current["validation"] = copy.deepcopy(attempt)
                if stale:
                    self._stale(current)
                elif mode == "check":
                    current["status"] = "passed" if attempt["status"] == "passed" else "ran"
                elif attempt["status"] != "passed":
                    if current.get("validation"):
                        self._stale(current)
                    else:
                        current["status"] = "ran"
                elif not (current.get("validation") and current["validation"]["status"] == "passed" and not current["validation"].get("stale")):
                    current["status"] = "ran"
                state["history"].append(self._history(attempt))
                state["revision"] += 1
                self._persist(state)
                return {"state": copy.deepcopy(self.state), "task": copy.deepcopy(current), "attempt": attempt}
        finally:
            with self.lock:
                self.running.discard(task["id"])

    def get_attempt(self, attempt_id):
        with self.lock:
            if not isinstance(attempt_id, str) or not ATTEMPT_ID.fullmatch(attempt_id) or not any(row["id"] == attempt_id for row in self.state["history"]):
                raise AppError("attempt_not_found", "没有找到这次规则练习记录。", 404)
            try:
                attempt = json.loads(_text(self._directory("attempts") / (attempt_id + ".json"), 4000000))
                row = next(row for row in self.state["history"] if row["id"] == attempt_id)
                if attempt["id"] != attempt_id or row.get("attempt_digest") != digest(attempt):
                    raise ValueError("尝试身份或内容摘要不匹配")
            except (OSError, ValueError, KeyError) as exc:
                raise AppError("attempt_unavailable", "原始尝试无法读取；没有用另一份结果代替。", 500) from exc
            return {"attempt": attempt}

    def export(self):
        with self.lock:
            state = self.get_state()
            return {"version": VERSION, "exported_at": now(), "state": state,
                    "attempts": [self.get_attempt(row["id"])["attempt"] for row in state["history"]],
                    "notice": "代码检查记录不等于理解证明；手工合同、手算、决策及追踪工件未自动认证。"}

    def close(self):
        self.closed.set()
