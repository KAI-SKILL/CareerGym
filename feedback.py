"""Append-only, voluntary feedback. Reports never change course evidence/state.

``reported_by`` is a self-description, not a verified identity. A report linked
to a task or attempt is still a report; it does not certify learning or complete
human teaching calibration. Only this module's small, explicit schema is read
back or exported, including when a stored JSON file was edited externally.
"""
from __future__ import annotations

import copy
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import threading
import uuid

from engine import AppError
from workspace import APP_VERSION

SCHEMA_VERSION = 1
MAX_TEXT = 4_000
MAX_FILE_BYTES = 64_000
COURSES = {'python', 'sql', 'docker', 'git', 'rules'}
CATEGORIES = {'instruction', 'operation', 'concept', 'environment', 'other'}
REPORTERS = {'learner', 'developer'}
CONTEXT_KEYS = {'stage', 'task_id', 'project_id', 'revision', 'draft_version', 'attempt_id'}
TEXT_KEYS = ('expected_action', 'observed', 'question')
PAYLOAD_KEYS = {'course', 'context', 'category', *TEXT_KEYS, 'reported_by', 'app_version', 'client_event_id'}
ENTRY_KEYS = PAYLOAD_KEYS | {'id', 'created_at', 'source', 'redactions_applied'}
NOTICE = ('这些记录是自愿自报；学习者或开发者身份未经核验，位置关联也属于自报。'
          '记录不改变三课成绩，不证明已经学会，也不自动代表真人教学校准完成。')
_LOCKS = {}
_LOCKS_LOCK = threading.Lock()


def _invalid(message):
    return AppError('feedback_invalid', message, 400)


def _uuid(value, label):
    if not isinstance(value, str):
        raise _invalid(f'{label}需要有效UUID。')
    try:
        parsed = uuid.UUID(value)
    except (ValueError, AttributeError):
        raise _invalid(f'{label}需要有效UUID。') from None
    if str(parsed) != value.lower():
        raise _invalid(f'{label}需要带连字符的标准UUID。')
    return str(parsed)


def _identifier(value, label, maximum=128):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,' + str(maximum-1) + r'}', value):
        raise _invalid(f'{label}需要有限长度的步骤或实例编号，不能包含文件路径。')
    return value


def _text(value, label, maximum=MAX_TEXT):
    if not isinstance(value, str) or len(value) > maximum:
        raise _invalid(f'{label}需要文字且不超过{maximum}个字符。')
    if re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', value):
        raise _invalid(f'{label}含有不支持的控制字符。')
    try:
        value.encode('utf-8')
    except UnicodeError:
        raise _invalid(f'{label}需要有效Unicode文字。') from None
    return value


def _redact(text):
    """Remove recognizable credential syntax; never promise arbitrary detection."""
    text = re.sub(r'(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+', 'Bearer [REDACTED]', text)
    text = re.sub(r'(?i)\b((?:[a-z][a-z0-9_]*_)?(?:password|passwd|pwd|secret|token|api[_-]?key|access[_-]?key|authorization))'
                  r'(["\']?\s*[:=]\s*)("[^"\r\n]*"|\'[^\'\r\n]*\'|[^\s,;]+)',
                  lambda match: match[1] + match[2] + '[REDACTED]', text)
    text = re.sub(r'(?i)([a-z][a-z0-9+.-]*://)[^\s/@:]+:[^\s/@]+@',
                  r'\1[REDACTED]@', text)
    return re.sub(r'\bsk-[A-Za-z0-9_-]{16,}', '[REDACTED]', text)


def _normalize(payload, stored=False):
    if not isinstance(payload, dict) or set(payload) - PAYLOAD_KEYS:
        raise _invalid('反馈字段不符合约定；不接收额外对象、文件路径或凭据字段。')
    for key, allowed in (('course', COURSES), ('category', CATEGORIES), ('reported_by', REPORTERS)):
        if not isinstance(payload.get(key), str) or payload[key] not in allowed:
            raise _invalid(f'{key}不在允许的选项内。')
    context = payload.get('context')
    if not isinstance(context, dict) or set(context) - CONTEXT_KEYS:
        raise _invalid('反馈位置只接受步骤、任务/项目、版本和尝试编号，不接收嵌套对象或路径。')
    normalized_context = {'stage': _identifier(context.get('stage'), 'stage', 80)}
    for key in CONTEXT_KEYS - {'stage'}:
        if key not in context or context[key] is None:
            continue
        value = context[key]
        if key == 'revision' or (key == 'draft_version' and type(value) is int):
            if type(value) is not int or not 0 <= value <= 2**53-1:
                raise _invalid(f'{key}需要非负安全整数。')
        else:
            value = _identifier(value, key)
        normalized_context[key] = value
    normalized = {key: payload[key] for key in ('course', 'category', 'reported_by')}
    normalized['context'] = normalized_context
    # A replacement such as pwd=x -> pwd=[REDACTED] can be longer than input.
    normalized.update({key: _text(payload.get(key, ''), key, MAX_TEXT*3 if stored else MAX_TEXT) for key in TEXT_KEYS})
    if not any(normalized[key].strip() for key in TEXT_KEYS):
        raise _invalid('至少填写预期动作、实际观察或疑问中的一项。')
    version = payload.get('app_version', APP_VERSION)
    if not isinstance(version, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._+-]{0,63}', version):
        raise _invalid('app_version格式不正确。')
    normalized['app_version'] = version
    event_id = payload.get('client_event_id')
    normalized['client_event_id'] = _uuid(event_id, 'client_event_id') if event_id is not None else None
    return normalized


class FeedbackStore:
    def __init__(self, data_root):
        self.data_root = Path(data_root).resolve()
        self.root = self.data_root / 'feedback'
        self.entries_path = self.root / 'entries'
        with _LOCKS_LOCK:
            self.lock = _LOCKS.setdefault(str(self.entries_path), threading.RLock())

    def _directory(self, create=False):
        # No reads/writes through a redirected store. Failure stays within this
        # optional feature; course engines use their own independent state.
        for path in (self.root, self.entries_path):
            if path.is_symlink() or path.resolve() != path or (path.exists() and not path.is_dir()):
                raise OSError('反馈目录结构无效。')
        if create:
            self.entries_path.mkdir(parents=True, exist_ok=True)
        return self.entries_path.exists()

    def _read(self, path):
        if path.is_symlink() or not path.is_file():
            raise ValueError('反馈记录不是普通文件。')
        with path.open('rb') as handle:
            raw = handle.read(MAX_FILE_BYTES + 1)
        if len(raw) > MAX_FILE_BYTES:
            raise ValueError('反馈记录超过大小限制。')
        stored = json.loads(raw.decode('utf-8'))
        if (not isinstance(stored, dict) or set(stored) != {'schema_version', 'payload_digest', 'entry'}
                or stored['schema_version'] != SCHEMA_VERSION or type(stored['schema_version']) is not int
                or not isinstance(stored['payload_digest'], str)
                or not re.fullmatch(r'[a-f0-9]{64}', stored['payload_digest'])):
            raise ValueError('反馈记录结构无效。')
        entry = stored['entry']
        if not isinstance(entry, dict) or set(entry) != ENTRY_KEYS or entry.get('source') != 'self_report':
            raise ValueError('反馈来源或字段无效。')
        normalized = _normalize({key: entry[key] for key in PAYLOAD_KEYS}, stored=True)
        if normalized != {key: entry[key] for key in PAYLOAD_KEYS}:
            raise ValueError('反馈字段不规范。')
        _uuid(entry['id'], 'id')
        created_at = datetime.fromisoformat(entry['created_at'])
        if created_at.tzinfo is None or type(entry['redactions_applied']) is not bool:
            raise ValueError('反馈时间或脱敏标记无效。')
        expected_name = ('event-' + entry['client_event_id'] if entry['client_event_id'] else 'entry-' + entry['id']) + '.json'
        if path.name != expected_name:
            raise ValueError('反馈记录身份不一致。')
        # Reapply redaction on read as a defense against edited on-disk text.
        public = copy.deepcopy(entry)
        for key in TEXT_KEYS:
            public[key] = _redact(public[key])
            public['redactions_applied'] |= public[key] != entry[key]
        return public, stored['payload_digest']

    def _existing(self, path, digest):
        try:
            entry, saved_digest = self._read(path)
        except (OSError, ValueError, TypeError, KeyError, UnicodeError, RecursionError, AppError):
            raise AppError('feedback_record_unavailable', '该事件已有记录但无法读取；已保留原文件，没有覆盖或另建重复记录。', 409) from None
        if saved_digest != digest:
            raise AppError('feedback_conflict', '同一事件编号已提交不同内容。原记录保持不变；本次修改没有覆盖它。', 409)
        return {'entry': entry, 'duplicate': True}

    def _publish(self, path, stored):
        """Publish a complete file atomically, without replacing an existing one.

        A hard link is an exclusive final-name operation. Concurrent processes
        see either no record or a complete record, never a partially written
        idempotency file. The launcher still owns normal application locking.
        """
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', newline='\n',
                                             prefix='.pending-', suffix='.tmp', dir=self.entries_path,
                                             delete=False) as handle:
                temporary = Path(handle.name)
                json.dump(stored, handle, ensure_ascii=False, sort_keys=True, indent=2)
                handle.write('\n')
                handle.flush()
                os.fsync(handle.fileno())
            os.link(temporary, path)
        finally:
            if temporary is not None:
                try:
                    temporary.unlink(missing_ok=True)
                except OSError:
                    pass

    def record(self, payload):
        normalized = _normalize(payload)
        digest = hashlib.sha256(json.dumps(normalized, ensure_ascii=False, sort_keys=True,
                                           separators=(',', ':')).encode('utf-8')).hexdigest()
        with self.lock:
            try:
                self._directory(create=True)
                entry = copy.deepcopy(normalized)
                entry.update(id=str(uuid.uuid4()), created_at=datetime.now(timezone.utc).isoformat(timespec='milliseconds'),
                             source='self_report', redactions_applied=False)
                for key in TEXT_KEYS:
                    entry[key] = _redact(entry[key])
                    entry['redactions_applied'] |= entry[key] != normalized[key]
                filename = ('event-' + entry['client_event_id'] if entry['client_event_id'] else 'entry-' + entry['id']) + '.json'
                path = self.entries_path / filename
                if path.exists() or path.is_symlink():
                    return self._existing(path, digest)
                stored = {'schema_version': SCHEMA_VERSION, 'payload_digest': digest, 'entry': entry}
                try:
                    self._publish(path, stored)
                except FileExistsError:
                    return self._existing(path, digest)
                return {'entry': copy.deepcopy(entry), 'duplicate': False}
            except OSError:
                raise AppError('feedback_write_failed', '反馈未能保存；请保留填写内容。课程草稿和运行记录未受影响。', 503) from None

    def list_entries(self, course=None):
        if course is not None and (not isinstance(course, str) or course not in COURSES):
            raise _invalid('course不在允许的课程选项内。')
        with self.lock:
            entries, unreadable = [], 0
            try:
                if self._directory():
                    paths = list(self.entries_path.iterdir())
                    for path in paths:
                        if path.suffix != '.json':
                            continue
                        try:
                            entry, _ = self._read(path)
                        except (OSError, ValueError, TypeError, KeyError, UnicodeError, RecursionError, AppError):
                            unreadable += 1
                            continue
                        if course is None or entry['course'] == course:
                            entries.append(entry)
            except OSError:
                raise AppError('feedback_read_failed', '反馈记录暂时无法读取；没有覆盖原文件。课程学习可以继续。', 503) from None
            entries.sort(key=lambda entry: (entry['created_at'], entry['id']))
            return {'entries': entries, 'unreadable_count': unreadable, 'notice': NOTICE}

    def export(self):
        result = self.list_entries()
        return {'schema_version': SCHEMA_VERSION, 'exported_at': datetime.now(timezone.utc).isoformat(timespec='milliseconds'),
                **result}
