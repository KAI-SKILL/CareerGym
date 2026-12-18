"""Bounded, read-only execution of one learner query against a fixed snapshot.

SQL correctness is decided from actual SQLite rows by the learning engine. The
small lexer here only distinguishes the allowed statement form and records an
explicit outer ORDER BY; it never looks for an expected solution's keywords.

Sources: https://docs.python.org/3.12/library/sqlite3.html,
https://www.sqlite.org/c3ref/set_authorizer.html, https://www.sqlite.org/uri.html.
"""
from __future__ import annotations

import math
from pathlib import Path
import sqlite3
import time

MAX_SQL_BYTES = 40_000
MAX_ROWS = 500
MAX_CELL_BYTES = 16_384
MAX_OUTPUT_BYTES = 262_144
MAX_SQLITE_VALUE_BYTES = 65_536

_TABLES = frozenset({'customers', 'orders', 'order_items'})
# No user-defined functions or extension functions are installed. This allowlist
# excludes file/extension functions even if the host SQLite happens to have one.
_FUNCTIONS = frozenset({
    'abs', 'avg', 'char', 'coalesce', 'count', 'dense_rank', 'first_value',
    'format', 'glob', 'group_concat', 'hex', 'ifnull', 'iif', 'instr', 'lag',
    'last_value', 'lead', 'length', 'like', 'likelihood', 'likely', 'lower',
    'ltrim', 'max', 'min', 'nth_value', 'ntile', 'nullif', 'printf', 'quote',
    'random', 'randomblob', 'rank', 'replace', 'round', 'row_number', 'rtrim',
    'sign', 'sqlite_version', 'substr', 'substring', 'sum', 'total', 'trim',
    'typeof', 'unicode', 'unlikely', 'upper', 'zeroblob',
})


def _tokens(sql):
    """Yield (token, depth, is_keyword_candidate), ignoring comments/whitespace.

    Quoted text is retained as a non-keyword placeholder so ORDER 'x' BY cannot
    be mistaken for ORDER BY. SQLite remains the full syntax parser.
    """
    i, depth, n = 0, 0, len(sql)
    while i < n:
        ch = sql[i]
        if ch.isspace() or ch == '\ufeff':
            i += 1
            continue
        if sql.startswith('--', i):
            end = sql.find('\n', i + 2)
            i = n if end < 0 else end + 1
            continue
        if sql.startswith('/*', i):
            end = sql.find('*/', i + 2)
            i = n if end < 0 else end + 2
            continue
        if ch in "'\"`[":
            end_char = ']' if ch == '[' else ch
            i += 1
            while i < n:
                if sql[i] == end_char:
                    if ch != '[' and i + 1 < n and sql[i + 1] == end_char:
                        i += 2
                        continue
                    i += 1
                    break
                i += 1
            yield '<quoted>', depth, False
            continue
        if ch == '(':
            yield ch, depth, False
            depth += 1
            i += 1
            continue
        if ch == ')':
            depth = max(0, depth - 1)
            yield ch, depth, False
            i += 1
            continue
        if ch.isalpha() or ch == '_':
            start = i
            i += 1
            while i < n and (sql[i].isalnum() or sql[i] in '_$'):
                i += 1
            yield sql[start:i].upper(), depth, True
            continue
        yield ch, depth, False
        i += 1


def _statement_shape(sql):
    tokens = list(_tokens(sql))
    first = tokens[0] if tokens else ('', 0, False)
    allowed = first[2] and first[0] in {'SELECT', 'WITH'}
    ordered = any(a == ('ORDER', 0, True) and b == ('BY', 0, True)
                  for a, b in zip(tokens, tokens[1:]))
    return bool(allowed), ordered


def execute_query(db_path, sql, threshold=0, timeout=1.5, cancel_event=None):
    """Execute a single SELECT/WITH query with a bound integer threshold.

    Returns status ok/error/incomplete, columns, rows, elapsed_ms, error and
    ordered. Timeout, cancellation and output/resource caps are incomplete,
    never a successful full result. Existing partial rows are retained.
    """
    started = time.monotonic()
    result = {'status': 'error', 'columns': [], 'rows': [], 'elapsed_ms': 0,
              'error': None, 'ordered': False}
    connection = None
    abort_reason = None
    denied = False

    def fail(kind, message, incomplete=False):
        result['status'] = 'incomplete' if incomplete else 'error'
        result['error'] = {'type': kind, 'message': message}

    try:
        if not isinstance(sql, str) or not sql.strip():
            fail('EmptyQuery', '请先写一条SELECT或WITH查询，再运行。')
            return result
        if len(sql.encode('utf-8')) > MAX_SQL_BYTES:
            fail('QueryTooLarge', f'查询超过本课{MAX_SQL_BYTES}字节限制。')
            return result
        allowed, result['ordered'] = _statement_shape(sql)
        if not allowed:
            fail('ReadOnlyQuery', '本工作区只执行一条SELECT或WITH查询；修改数据库需要另一个练习。')
            return result
        if type(threshold) is not int or not 0 <= threshold <= 100_000:
            fail('InvalidParameter', 'threshold需要0至100000之间的整数分。')
            return result
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or timeout <= 0:
            fail('InvalidTimeout', '执行时限必须是正数。')
            return result
        deadline = started + min(float(timeout), 5.0)
        if cancel_event is not None and cancel_event.is_set():
            fail('Cancelled', '程序正在关闭，这次查询尚未完成。', True)
            return result
        path = Path(db_path).resolve()
        if not path.is_file():
            fail('DatabaseMissing', '当前数据库快照文件不存在；没有执行缓存结果。')
            return result
        connection = sqlite3.connect(path.as_uri() + '?mode=ro&immutable=1',
                                     uri=True, timeout=0.1, isolation_level=None,
                                     cached_statements=0)
        connection.enable_load_extension(False)
        connection.execute('PRAGMA trusted_schema=OFF')
        connection.execute('PRAGMA query_only=ON')
        connection.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, MAX_SQLITE_VALUE_BYTES)
        connection.setlimit(sqlite3.SQLITE_LIMIT_SQL_LENGTH, MAX_SQL_BYTES)
        connection.setlimit(sqlite3.SQLITE_LIMIT_COLUMN, 100)
        connection.setlimit(sqlite3.SQLITE_LIMIT_EXPR_DEPTH, 100)
        connection.setlimit(sqlite3.SQLITE_LIMIT_COMPOUND_SELECT, 100)
        connection.setlimit(sqlite3.SQLITE_LIMIT_ATTACHED, 0)
        connection.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, 20)

        def authorizer(action, arg1, arg2, database, trigger):
            nonlocal denied
            if action in {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_RECURSIVE}:
                return sqlite3.SQLITE_OK
            if action == sqlite3.SQLITE_READ and arg1 in _TABLES and database in {None, 'main'}:
                return sqlite3.SQLITE_OK
            if action == sqlite3.SQLITE_FUNCTION and (arg2 or '').lower() in _FUNCTIONS:
                return sqlite3.SQLITE_OK
            denied = True
            return sqlite3.SQLITE_DENY

        def progress():
            nonlocal abort_reason
            if cancel_event is not None and cancel_event.is_set():
                abort_reason = 'Cancelled'
            elif time.monotonic() >= deadline:
                abort_reason = 'Timeout'
            return 1 if abort_reason else 0

        connection.set_authorizer(authorizer)
        connection.set_progress_handler(progress, 1000)
        cursor = connection.execute(sql, {'threshold': threshold})
        if cursor.description is None:
            fail('ReadOnlyQuery', '这条语句没有产生查询结果。')
            return result
        result['columns'] = [column[0] for column in cursor.description]
        output_bytes = sum(len(c.encode('utf-8')) for c in result['columns'])
        while True:
            if progress():
                fail(abort_reason, '查询超过执行时限，已停止；下面的部分结果不能代表完整结果。'
                     if abort_reason == 'Timeout' else '程序正在关闭，查询已停止；本次尚未完成。', True)
                return result
            row = cursor.fetchone()
            if row is None:
                break
            if len(result['rows']) >= MAX_ROWS:
                fail('ResultLimit', f'查询超过{MAX_ROWS}行显示限制，已停止；部分结果不计通过。', True)
                return result
            for cell in row:
                if isinstance(cell, bytes):
                    fail('UnsupportedValue', '查询返回了二进制BLOB；本课结果应为编号、文本、数字或NULL。')
                    return result
                if isinstance(cell, float) and not math.isfinite(cell):
                    fail('UnsupportedValue', '查询返回了非有限数值；请检查数值计算。')
                    return result
                size = len(str(cell).encode('utf-8')) if cell is not None else 4
                if size > MAX_CELL_BYTES:
                    fail('ResultLimit', '单个结果值过长，已停止；部分结果不计通过。', True)
                    return result
                output_bytes += size
            if output_bytes > MAX_OUTPUT_BYTES:
                fail('ResultLimit', '查询输出超过本课显示限制，已停止；部分结果不计通过。', True)
                return result
            result['rows'].append(list(row))
        result['status'] = 'ok'
        return result
    except sqlite3.Error as exc:
        if abort_reason:
            fail(abort_reason, '查询超过执行时限，已停止；本次尚未完成。' if abort_reason == 'Timeout'
                 else '程序正在关闭，查询已停止；本次尚未完成。', True)
        elif isinstance(exc, sqlite3.DataError) or getattr(exc, 'sqlite_errorcode', None) == sqlite3.SQLITE_TOOBIG:
            fail('ResourceLimit', f'查询值超过本课资源限制：{exc}', True)
        elif denied:
            fail('ReadOnlyQuery', f'数据库拒绝此操作；只允许读取本课三表及受支持函数。原始错误：{exc}')
        else:
            fail(type(exc).__name__, str(exc))
        return result
    except (OSError, ValueError, UnicodeError) as exc:
        fail(type(exc).__name__, str(exc))
        return result
    finally:
        if connection is not None:
            connection.close()
        result['elapsed_ms'] = round((time.monotonic() - started) * 1000)
