"""Startup failure, identity integrity and read isolation at the real HTTP boundary."""
import http.client
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from server import create_server
from session_lock import SessionLock
from workspace import workspace_identity


class WorkspaceLifecycle(unittest.TestCase):
    def test_bad_identity_is_not_replaced_or_claimed_as_a_new_workspace(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            path=root/'workspace.json'
            for bad in (b'{broken', b'{"schema_version":1,"seed":""}', b'[]',
                        b'{"schema_version":2,"seed":"000000000000000000000000000000000000000000000000"}'):
                with self.subTest(raw=bad):
                    path.write_bytes(bad)
                    with self.assertRaises(RuntimeError):
                        workspace_identity(root)
                    self.assertEqual(path.read_bytes(),bad)
                    self.assertFalse((root/'state.json').exists())

    def test_failed_launcher_releases_lock_and_keeps_existing_files(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            (root/'workspace.json').write_text('{bad identity',encoding='utf-8')
            result=subprocess.run([sys.executable,str(ROOT/'run.py'),'--no-browser',
                '--data-dir',folder,'--port','0'],capture_output=True,text=True,
                encoding='utf-8',timeout=10)
            self.assertEqual(result.returncode,1,result.stdout+result.stderr)
            self.assertIn('Could not start CareerGym',result.stdout)
            self.assertNotIn('Traceback',result.stderr)
            self.assertEqual((root/'workspace.json').read_text(),'{bad identity')
            session=SessionLock(root)
            session.acquire()
            session.close()

    def test_foreign_workspace_reads_cannot_mix_copied_history_or_bootstrap(self):
        with tempfile.TemporaryDirectory() as folder:
            server=create_server(folder,port=0)
            worker=threading.Thread(target=server.serve_forever,
                kwargs={'poll_interval':.01},daemon=True)
            worker.start()
            try:
                for path in ('/api/bootstrap','/api/sql/export','/api/docker/job?id=shared-id'):
                    with self.subTest(path=path):
                        conn=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=5)
                        conn.request('GET',path,headers={'X-CareerGym-Workspace':'ws-foreign'})
                        response=conn.getresponse()
                        data=json.loads(response.read())
                        conn.close()
                        self.assertEqual(response.status,409)
                        self.assertEqual(data['error']['code'],'workspace_changed')
                        self.assertNotIn('state',data)
            finally:
                server.shutdown();server.server_close();worker.join(2)


if __name__=='__main__':
    unittest.main()
