"""Real local transport checks; these do not assert Docker containers ran."""
import json
import os
import sys
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

from docker_runner import DockerTransport, MAX_OUTPUT, redact


class TransportTests(unittest.TestCase):
    def test_real_subprocess_is_bounded_and_not_shell(self):
        transport=DockerTransport(docker=sys.executable)
        r=transport.command(['-c','print("$(not a shell)")'])
        self.assertEqual(r['exit_code'],0)
        self.assertEqual(r['stdout'].strip(),'$(not a shell)')
        transport.close()

    def test_real_timeout_does_not_report_success(self):
        transport=DockerTransport(docker=sys.executable)
        r=transport.command(['-c','import time; time.sleep(5)'],timeout=.1)
        self.assertTrue(r['timeout']);self.assertNotEqual(r['exit_code'],0)
        transport.close()

    def test_real_output_is_capped(self):
        transport=DockerTransport(docker=sys.executable)
        r=transport.command(['-c','print("x"*200000)'])
        self.assertTrue(r['truncated']);self.assertEqual(len(r['stdout']),MAX_OUTPUT)
        transport.close()

    def test_shell_values_cannot_override_generated_env(self):
        transport=DockerTransport(docker=sys.executable)
        with patch.dict(os.environ,{'APP_PORT':'12345','LAB_DB_PASSWORD':'danger','COMPOSE_FILE':'elsewhere.yaml'}):
            r=transport.command(['-c','import os,json;print(json.dumps({k:os.environ.get(k) for k in ("APP_PORT","LAB_DB_PASSWORD","COMPOSE_FILE")}))'])
        self.assertEqual(json.loads(r['stdout']),{'APP_PORT':None,'LAB_DB_PASSWORD':None,'COMPOSE_FILE':None})
        transport.close()

    def test_secret_redaction_preserves_useful_target(self):
        r=redact({'DB_PASSWORD':'a','stdout':'host=db password=secret token-live'},['token-live'])
        self.assertEqual(r['DB_PASSWORD'],'[REDACTED]')
        self.assertIn('host=db',r['stdout']);self.assertNotIn('secret',r['stdout']);self.assertNotIn('token-live',r['stdout'])

    def test_missing_docker_is_environment_block(self):
        transport=DockerTransport(docker='/no/such/docker')
        environment=transport.environment()
        self.assertEqual(environment['status'],'blocked')
        self.assertFalse(environment['daemon'])
        transport.close()

    def test_real_http_json_and_http_failure(self):
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                raw=b'{"status":"live"}'
                self.send_response(503 if self.path=='/bad' else 200)
                self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
            def log_message(self,*args):pass
        server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        transport=DockerTransport(docker='/not-used')
        try:
            good=transport.http(server.server_port,'/health/live')
            self.assertEqual(good['body'],{'status':'live'});self.assertTrue(good['complete'])
            bad=transport.http(server.server_port,'/bad')
            self.assertEqual(bad['http_status'],503);self.assertTrue(bad['complete'])
            success,records=transport.wait_http(server.server_port,'/bad',expected=200,timeout=.05,max_attempts=1)
            self.assertFalse(success);self.assertEqual(len(records),1)
        finally:
            transport.close();server.shutdown();server.server_close()


if __name__=='__main__':unittest.main()
