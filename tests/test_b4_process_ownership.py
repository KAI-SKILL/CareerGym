"""Real local child-process regressions; these are not Docker container tests."""
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from docker_runner import DockerTransport
from runner import run_code, cancel_active_runs


def wait_until(predicate, timeout=4):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(.01)
    return False


class ProcessOwnershipTests(unittest.TestCase):
    def test_cancelling_one_owner_keeps_other_real_run_alive(self):
        owners = [threading.Event(), threading.Event()]
        results = [{}, {}]
        threads = []
        with tempfile.TemporaryDirectory(prefix='careergym-owner-test-') as tmp:
            root = Path(tmp)
            for index in range(2):
                code = ("from pathlib import Path\nimport time\n"
                        "def summarize_orders(path):\n"
                        f"    Path({str(root / f'ready-{index}')!r}).write_text('ready')\n"
                        f"    while not Path({str(root / f'release-{index}')!r}).exists(): time.sleep(.01)\n"
                        "    return {'order_count': 1, 'unit_count': 2}\n")
                thread = threading.Thread(target=lambda i=index, source=code: results[i].update(
                    run_code(source, 'order_id,item,quantity,status\nA,item,2,confirmed\n',
                             'practice', timeout=6, cancel_event=owners[i])))
                threads.append(thread)
                thread.start()
            try:
                self.assertTrue(wait_until(lambda: all((root/f'ready-{i}').exists() for i in range(2))))
                owners[0].set()
                cancel_active_runs(owners[0])
                threads[0].join(3)
                self.assertFalse(threads[0].is_alive())
                self.assertTrue(threads[1].is_alive())
                self.assertFalse(owners[1].is_set())
                (root/'release-1').write_text('continue')
                threads[1].join(3)
                self.assertFalse(threads[1].is_alive())
                self.assertEqual(results[0]['error']['type'], 'ExecutionCancelled')
                self.assertIsNone(results[1]['error'])
                self.assertEqual(results[1]['actual'], {'order_count': 1, 'unit_count': 2})
            finally:
                for owner in owners:
                    owner.set()
                    cancel_active_runs(owner)
                for thread in threads:
                    thread.join(3)

    def test_python_cancel_while_spawn_pending_does_not_leave_child(self):
        owner = threading.Event()
        entered, release = threading.Event(), threading.Event()
        original = subprocess.Popen
        spawned = []
        result = {}

        def delayed_spawn(*args, **kwargs):
            if args[0][0] != sys.executable:
                return original(*args, **kwargs)
            entered.set()
            release.wait(3)
            child = original(*args, **kwargs)
            spawned.append(child)
            return child

        run_thread = threading.Thread(target=lambda: result.update(run_code(
            'def summarize_orders(path):\n    while True: pass\n',
            'order_id,item,quantity,status\n', 'practice', timeout=6, cancel_event=owner)))
        close_thread = threading.Thread(target=lambda: cancel_active_runs(owner))
        with patch('runner.subprocess.Popen', side_effect=delayed_spawn):
            try:
                run_thread.start()
                self.assertTrue(entered.wait(3))
                owner.set()
                close_thread.start()
                release.set()
                close_thread.join(3)
                run_thread.join(3)
                self.assertFalse(close_thread.is_alive())
                self.assertFalse(run_thread.is_alive())
                self.assertEqual(result['error']['type'], 'ExecutionCancelled')
                self.assertEqual(len(spawned), 1)
                self.assertIsNotNone(spawned[0].poll())
            finally:
                owner.set()
                release.set()
                cancel_active_runs(owner)
                if run_thread.ident:
                    run_thread.join(3)
                if close_thread.ident:
                    close_thread.join(3)

    def test_transport_close_waits_for_registration_and_stops_real_child(self):
        transport = DockerTransport(docker=sys.executable)
        entered, release = threading.Event(), threading.Event()
        close_entered, close_done = threading.Event(), threading.Event()
        original = subprocess.Popen
        spawned = []
        result = {}

        def delayed_spawn(*args, **kwargs):
            if args[0][0] != sys.executable:
                return original(*args, **kwargs)
            entered.set()
            release.wait(3)
            child = original(*args, **kwargs)
            spawned.append(child)
            return child

        def close():
            close_entered.set()
            transport.close()
            close_done.set()

        command_thread = threading.Thread(target=lambda: result.update(
            transport.command(['-c', 'import time; time.sleep(10)'], timeout=12)))
        close_thread = threading.Thread(target=close)
        with patch('docker_runner.subprocess.Popen', side_effect=delayed_spawn):
            try:
                command_thread.start()
                self.assertTrue(entered.wait(3))
                close_thread.start()
                self.assertTrue(close_entered.wait(3))
                self.assertFalse(close_done.wait(.05))
                release.set()
                close_thread.join(3)
                command_thread.join(3)
                self.assertFalse(close_thread.is_alive())
                self.assertFalse(command_thread.is_alive())
                self.assertEqual(len(spawned), 1)
                self.assertIsNotNone(spawned[0].poll())
                self.assertNotEqual(result['exit_code'], 0)
                self.assertEqual(result['error_category'], 'cancelled')
                self.assertFalse(transport.processes)
            finally:
                release.set()
                transport.close()
                if command_thread.ident:
                    command_thread.join(3)
                if close_thread.ident:
                    close_thread.join(3)

    def test_transport_rechecks_close_after_environment_preparation(self):
        transport = DockerTransport(docker=sys.executable)
        entered, release = threading.Event(), threading.Event()
        result = {}

        class PendingEnvironment:
            def keys(self):
                entered.set()
                release.wait(3)
                return ['CAREERGYM_TEST_VALUE']

            def __getitem__(self, key):
                return 'local'

        thread = threading.Thread(target=lambda: result.update(transport.command(
            ['-c', 'print("must not start")'], env=PendingEnvironment())))
        with patch('docker_runner.subprocess.Popen') as spawn:
            try:
                thread.start()
                self.assertTrue(entered.wait(3))
                transport.close()
                release.set()
                thread.join(3)
                self.assertFalse(thread.is_alive())
                spawn.assert_not_called()
                self.assertEqual(result['error_category'], 'cancelled')
                self.assertIsNone(result['exit_code'])
            finally:
                release.set()
                transport.close()
                thread.join(3)

    @unittest.skipUnless(sys.platform.startswith('linux'), 'Linux /proc verifies child process state')
    def test_transport_close_stops_real_descendant_and_output_pipes_finish(self):
        transport = DockerTransport(docker=sys.executable)
        result = {}
        with tempfile.TemporaryDirectory(prefix='careergym-command-tree-') as tmp:
            pid_path = Path(tmp)/'child.pid'
            child_source = 'import time; time.sleep(10)'
            parent_source = ('import subprocess,sys,time\nfrom pathlib import Path\n'
                             f'p=subprocess.Popen([sys.executable,"-c",{child_source!r}])\n'
                             f'Path({str(pid_path)!r}).write_text(str(p.pid))\n'
                             'time.sleep(10)\n')
            thread = threading.Thread(target=lambda: result.update(
                transport.command(['-c', parent_source], timeout=12)))
            try:
                thread.start()
                self.assertTrue(wait_until(pid_path.exists))
                child_pid = int(pid_path.read_text())
                transport.close()
                thread.join(3)
                self.assertFalse(thread.is_alive())
                self.assertEqual(result['error_category'], 'cancelled')

                def child_stopped():
                    try:
                        fields = Path(f'/proc/{child_pid}/stat').read_text().split()
                    except FileNotFoundError:
                        return True
                    return fields[2] == 'Z'

                self.assertTrue(wait_until(child_stopped))
            finally:
                transport.close()
                thread.join(3)


if __name__ == '__main__':
    unittest.main()
