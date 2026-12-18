import unittest
from pydantic import ValidationError
from shift_api.models import CreateAssignment, ChangeState

class ContractTests(unittest.TestCase):
    def test_version_rejects_coercion(self):
        for version in (True,1.0,'1',0,-1):
            with self.subTest(version=version), self.assertRaises(ValidationError):
                ChangeState(event_id='x',expected_version=version)
    def test_client_cannot_supply_identity_or_source(self):
        for field in ('owner_id','tenant_id','principal_id','source_system','role'):
            with self.subTest(field=field), self.assertRaises(ValidationError):
                CreateAssignment(shift_id='shift-a1',employee_id='employee-a1',event_id='x',**{field:'fake'})
    def test_keys_reject_sql_and_path_text(self):
        for value in ('', '../secret', "x'; DROP TABLE assignments;--", 'x'*81):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                CreateAssignment(shift_id='shift-a1',employee_id='employee-a1',event_id=value)
    def test_optional_site_and_positive_version(self):
        self.assertIsNone(CreateAssignment(shift_id='s',employee_id='e',event_id='x').site_id)
        self.assertEqual(ChangeState(event_id='x',expected_version=1).expected_version,1)
