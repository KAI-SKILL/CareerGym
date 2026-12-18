import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from session_lock import SessionLock, AlreadyRunning


class SessionLockTests(unittest.TestCase):
    def test_second_process_cannot_claim_same_workspace_and_exit_releases_lock(self):
        with tempfile.TemporaryDirectory() as folder:
            first=SessionLock(folder)
            first.acquire()
            first.update('http://127.0.0.1:8765')
            program='''import sys
from session_lock import SessionLock, AlreadyRunning
lock=SessionLock(sys.argv[1])
try:
 lock.acquire()
except AlreadyRunning as e:
 print(e.url)
 raise SystemExit(7)
lock.close()
'''
            try:
                result=subprocess.run([sys.executable,'-c',program,folder],cwd=Path(__file__).resolve().parents[1],capture_output=True,text=True,timeout=5)
                self.assertEqual(result.returncode,7,result.stderr)
                self.assertIn('8765',result.stdout)
            finally:
                first.close()
            second=SessionLock(folder)
            second.acquire()
            second.close()


if __name__=='__main__':unittest.main()
