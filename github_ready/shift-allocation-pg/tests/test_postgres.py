import os
import unittest
import uuid
from unittest.mock import patch
from fastapi import HTTPException
import psycopg
from shift_api.db import connect, drop_owned_schema
from shift_api.seed import initialize
from shift_api.models import CreateAssignment, ChangeState
from shift_api import service

class PostgreSQLTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {'B8_PG_SCHEMA':'careergym_shift_test_' + uuid.uuid4().hex,
                                           'B8_TEST_GATE_EVENTS':'[]', 'B8_TEST_FAULT_EVENT':''})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.tokens = initialize()  # Missing PG is a test error, never skip/pass.
        self.addCleanup(drop_owned_schema)
        self.auth = 'Bearer ' + self.tokens['manager_a']
    def create(self, event='event-1', employee='employee-a1', shift='shift-a1', actor=None):
        return service.create(actor or self.auth,CreateAssignment(event_id=event,employee_id=employee,shift_id=shift))
    def counts(self):
        with connect() as connection:
            return [connection.execute('SELECT count(*) AS n FROM '+table).fetchone()['n']
                    for table in ('assignments','event_receipts')]
    def change(self, row, action='cancel', event='cancel-1', version=None):
        return service.change(self.auth,row['assignment_id'],action,
                              ChangeState(event_id=event,expected_version=version or row['version']))
    def test_success_commits_both_tables(self):
        row=self.create()
        self.assertEqual(self.counts(),[1,1])
        with connect() as c:
            self.assertEqual(c.execute('SELECT assignment_id FROM event_receipts').fetchone()['assignment_id'],row['assignment_id'])
    def test_second_write_real_constraint_failure_rolls_back_create(self):
        with patch.dict(os.environ,{'B8_TEST_FAULT_EVENT':'fail-1'}), self.assertRaises(psycopg.errors.NotNullViolation):
            self.create(event='fail-1')
        self.assertEqual(self.counts(),[0,0])
    def test_second_write_failure_rolls_back_existing_state(self):
        row=self.create()
        with patch.dict(os.environ,{'B8_TEST_FAULT_EVENT':'fail-cancel'}), self.assertRaises(psycopg.errors.NotNullViolation):
            self.change(row,event='fail-cancel')
        self.assertEqual(service.read(self.auth,row['assignment_id']),row)
        self.assertEqual(self.counts(),[1,1])
    def test_exact_replay_and_payload_conflict(self):
        row=self.create()
        self.assertEqual(self.create(),row)
        with self.assertRaises(HTTPException) as error: self.create(employee='employee-a2')
        self.assertEqual(error.exception.status_code,409)
        self.assertEqual(self.counts(),[1,1])
    def test_same_event_number_other_source_is_independent(self):
        first=self.create(shift='shift-a2')
        second=self.create(employee='employee-a2',shift='shift-a2',actor='Bearer '+self.tokens['importer_a'])
        self.assertNotEqual(first['assignment_id'],second['assignment_id'])
        self.assertEqual(self.counts(),[2,2])
    def test_same_source_other_principal_cannot_replay(self):
        self.create()
        with self.assertRaises(HTTPException) as error:
            self.create(actor='Bearer '+self.tokens['manager_a2'])
        self.assertEqual(error.exception.status_code,409)
        self.assertEqual(self.counts(),[1,1])
    def test_cancel_retry_restore_stable_identity(self):
        original=self.create()
        cancelled=self.change(original)
        self.assertEqual(self.change(original),cancelled)
        restored=self.change(cancelled,'restore','restore-1')
        self.assertEqual(restored['assignment_id'],original['assignment_id'])
        self.assertEqual(restored['version'],3)
        self.assertEqual(self.counts(),[1,3])
    def test_cancel_new_event_same_state_is_noop(self):
        cancelled=self.change(self.create())
        again=self.change(cancelled,event='cancel-2')
        self.assertEqual(again,cancelled)
        self.assertEqual(self.counts(),[1,3])
    def test_restore_obeys_capacity(self):
        cancelled=self.change(self.create())
        self.create(event='second',employee='employee-a2')
        with self.assertRaises(HTTPException) as error:self.change(cancelled,'restore','restore-1')
        self.assertEqual(error.exception.status_code,409)
        self.assertEqual(service.read(self.auth,cancelled['assignment_id'])['state'],'cancelled')
    def test_stale_version_has_no_receipt_or_change(self):
        cancelled=self.change(self.create())
        with self.assertRaises(HTTPException) as error:self.change(cancelled,'restore','stale',1)
        self.assertEqual(error.exception.status_code,409)
        self.assertEqual(self.counts(),[1,2])
    def test_existing_wrong_site_is_rejected(self):
        with self.assertRaises(HTTPException) as error:
            service.create(self.auth,CreateAssignment(shift_id='shift-a1',employee_id='employee-a1',site_id='site-a2',event_id='bad-site'))
        self.assertEqual(error.exception.status_code,409)
        self.assertEqual(self.counts(),[0,0])
    def test_employee_must_match_stored_shift_site(self):
        with self.assertRaises(HTTPException) as error:self.create(employee='employee-a4')
        self.assertEqual(error.exception.status_code,404)
        self.assertEqual(self.counts(),[0,0])
    def test_foreign_and_same_tenant_other_site_are_hidden(self):
        row=self.create()
        for actor in ('manager_b','manager_other_site'):
            with self.subTest(actor=actor),self.assertRaises(HTTPException) as error:
                service.read('Bearer '+self.tokens[actor],row['assignment_id'])
            self.assertEqual(error.exception.status_code,404)
    def test_employee_can_read_only_own_assignment(self):
        row=self.create()
        self.assertEqual(service.read('Bearer '+self.tokens['employee_a'],row['assignment_id']),row)
        with self.assertRaises(HTTPException) as error:
            service.read('Bearer '+self.tokens['employee_a2'],row['assignment_id'])
        self.assertEqual(error.exception.status_code,404)
    def test_revoke_grant_prevents_old_receipt_replay(self):
        self.create()
        with connect() as c:c.execute("DELETE FROM principal_sites WHERE principal_id='manager_a'")
        with self.assertRaises(HTTPException) as error:self.create()
        self.assertEqual(error.exception.status_code,404)
        self.assertEqual(self.counts(),[1,1])
    def test_expired_token_is_not_accepted(self):
        with connect() as c:c.execute("UPDATE principals SET expires_at=now()-interval '1 second' WHERE principal_id='manager_a'")
        with self.assertRaises(HTTPException) as error:self.create()
        self.assertEqual(error.exception.status_code,401)
        self.assertEqual(self.counts(),[0,0])
    def test_foreign_key_enforces_site_alignment(self):
        with self.assertRaises(psycopg.errors.ForeignKeyViolation):
            with connect() as c:
                c.execute("INSERT INTO assignments VALUES ('invalid','shift-a1','employee-a4','site-a1','active',1)")
        self.assertEqual(self.counts(),[0,0])
    def test_automated_cleanup_refuses_non_test_schema(self):
        with patch.dict(os.environ,{'B8_PG_SCHEMA':'careergym_shift_demo'}):
            from shift_api.db import EnvironmentBlocked
            with self.assertRaises(EnvironmentBlocked):drop_owned_schema()
    def test_capacity_is_distinct_from_required_headcount(self):
        self.create(event='first',shift='shift-a2')
        self.create(event='second',employee='employee-a2',shift='shift-a2')
        with self.assertRaises(HTTPException) as error:
            self.create(event='third',employee='employee-a3',shift='shift-a2')
        self.assertEqual(error.exception.status_code,409)
        with connect() as c:
            c.execute("UPDATE shifts SET required_headcount=0 WHERE shift_id='shift-a1'")
        self.assertEqual(self.create(event='zero-demand')['state'],'active')
    def test_operation_is_part_of_replay_contract(self):
        row=self.create(event='shared')
        with self.assertRaises(HTTPException) as error:self.change(row,event='shared')
        self.assertEqual(error.exception.status_code,409)
        self.assertEqual(service.read(self.auth,row['assignment_id']),row)
    def test_row_lock_has_finite_wait(self):
        with connect() as holder:
            holder.execute("SELECT shift_id FROM shifts WHERE shift_id='shift-a1' FOR UPDATE")
            with self.assertRaises(psycopg.errors.LockNotAvailable):self.create()
        self.assertEqual(self.counts(),[0,0])
