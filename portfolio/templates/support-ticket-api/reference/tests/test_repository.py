from pathlib import Path
import sqlite3
import tempfile
import unittest
from ticket_api.models import TicketCreate, TicketPatch
from ticket_api.repository import Repository, ServiceError


class RepositoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "tickets.sqlite3"
        self.repo = Repository(self.path)
        self.repo.initialize()
        self.input = TicketCreate(title="Synthetic", affected=10, downtime=False)

    def tearDown(self):
        self.temp.cleanup()

    def test_replay_and_restart_are_persistent(self):
        first, replay = self.repo.create(self.input, "repo-key-001", "trace-1")
        self.assertFalse(replay)
        reopened = Repository(self.path); reopened.initialize()
        second, replay = reopened.create(self.input, "repo-key-001", "trace-2")
        self.assertTrue(replay)
        self.assertEqual(first, second)
        self.assertEqual(len(reopened.audit(first["id"])["items"]), 1)

    def test_conflict_keeps_committed_state(self):
        first, _ = self.repo.create(self.input, "repo-key-001", "trace-1")
        second = self.repo.patch(first["id"], TicketPatch(expected_version=1, changes={"downtime": True}), "trace-2")
        with self.assertRaises(ServiceError) as context:
            self.repo.patch(first["id"], TicketPatch(expected_version=1, changes={"affected": 0}), "trace-3")
        self.assertEqual(context.exception.code, "version_conflict")
        self.assertEqual(self.repo.get(first["id"]), second)

    def test_audit_failure_does_not_leave_half_a_create(self):
        with sqlite3.connect(self.path) as con:
            con.execute("CREATE TRIGGER reject_audit BEFORE INSERT ON audit BEGIN SELECT RAISE(ABORT,'synthetic failure'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            self.repo.create(self.input, "repo-key-001", "trace-1")
        with sqlite3.connect(self.path) as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM tickets").fetchone()[0], 0)
            self.assertEqual(con.execute("SELECT COUNT(*) FROM idempotency").fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main()
