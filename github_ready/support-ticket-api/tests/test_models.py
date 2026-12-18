import unittest
from pydantic import ValidationError
from ticket_api.models import TicketCreate, TicketPatch


class ContractTests(unittest.TestCase):
    def test_boundary_is_strict_and_normalized(self):
        ticket = TicketCreate(title="  Synthetic case  ", affected=0, downtime=False)
        self.assertEqual(ticket.title, "Synthetic case")
        self.assertEqual(ticket.service_state, "active")
        for value in (True, 1.0, "1", -1):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                TicketCreate(title="Synthetic", affected=value, downtime=False)

    def test_missing_and_unknown_fields_are_rejected(self):
        with self.assertRaises(ValidationError):
            TicketCreate(title="Synthetic", downtime=False)
        with self.assertRaises(ValidationError):
            TicketCreate(title="Synthetic", affected=1, downtime=False, priority="urgent")

    def test_patch_requires_a_version_and_a_real_change(self):
        for body in ({"expected_version": True, "changes": {"affected": 2}},
                     {"expected_version": 1, "changes": {}},
                     {"expected_version": 1, "changes": {"status": None}}):
            with self.subTest(body=body), self.assertRaises(ValidationError):
                TicketPatch.model_validate(body)


if __name__ == "__main__":
    unittest.main()
