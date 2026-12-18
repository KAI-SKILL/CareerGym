"""Stable, directory-bound identity for browser drafts and write requests."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import secrets

APP_VERSION = '3.8.0-portfolio'


def workspace_identity(data_dir):
    """A restart retains identity; a copied or moved folder gets a different one.

    The seed is persisted with exclusive creation. Invalid existing metadata is
    never silently replaced, because that would strand or misattribute drafts.
    The launcher owns the directory's process lock before this function runs.
    """
    root = Path(data_dir).resolve()
    root.mkdir(parents=True, exist_ok=True)
    path = root / 'workspace.json'
    try:
        with path.open('x', encoding='utf-8') as handle:
            json.dump({'schema_version': 1, 'seed': secrets.token_hex(24)}, handle)
            handle.write('\n')
            handle.flush()
            os.fsync(handle.fileno())
    except FileExistsError:
        pass
    try:
        value = json.loads(path.read_text(encoding='utf-8'))
        if (not isinstance(value, dict) or value.get('schema_version') != 1
                or not isinstance(value.get('seed'), str)
                or not re.fullmatch(r'[0-9a-f]{48}', value['seed'])):
            raise ValueError('invalid identity format')
    except (OSError, ValueError, UnicodeError) as exc:
        raise RuntimeError('工作区身份文件无法读取，已保留原文件。请修复 workspace.json，或使用新的数据目录。') from exc
    material = value['seed'] + '\0' + os.path.normcase(str(root))
    return 'ws-' + hashlib.sha256(material.encode('utf-8')).hexdigest()
