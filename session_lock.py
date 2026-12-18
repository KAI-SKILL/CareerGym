"""Keep two launchers from overwriting one learner workspace concurrently."""
import json
import os
from pathlib import Path


class AlreadyRunning(Exception):
    def __init__(self, url=None):
        super().__init__('This learner workspace is already open.')
        self.url = url


class SessionLock:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.handle = None
        self.info = self.directory / '.running.json'

    def acquire(self):
        handle = (self.directory / '.session.lock').open('a+b')
        if handle.seek(0, 2) == 0:
            handle.write(b'0')
            handle.flush()
        handle.seek(0)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            handle.close()
            try:
                url = json.loads(self.info.read_text(encoding='utf-8')).get('url')
            except (OSError, ValueError):
                url = None
            raise AlreadyRunning(url) from None
        self.handle = handle
        self.update(None)

    def update(self, url):
        if self.handle is None:
            raise RuntimeError('The session lock must be acquired first.')
        temp = self.info.with_suffix('.tmp')
        temp.write_text(json.dumps({'pid': os.getpid(), 'url': url}), encoding='utf-8')
        os.replace(temp, self.info)

    def close(self):
        if self.handle is None:
            return
        self.handle.seek(0)
        if os.name == 'nt':
            import msvcrt
            msvcrt.locking(self.handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(self.handle.fileno(), fcntl.LOCK_UN)
        self.handle.close()
        self.handle = None
