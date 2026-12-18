import unittest
from ticket_api.models import TicketCreate
from ticket_api.rules import can_transition, classify


class RuleTests(unittest.TestCase):
    def test_maintenance_never_hides_outage(self):
        item = TicketCreate(title="Synthetic", affected=0, downtime=True,
                            critical_service=True, service_state="maintenance", maintenance_approved=True)
        self.assertEqual(classify(item), ("urgent", "downtime"))

    def test_threshold_and_critical_service_reasons_remain_distinct(self):
        base = {"title": "Synthetic", "downtime": False}
        self.assertEqual(classify(TicketCreate(**base, affected=9)), ("normal", "normal"))
        self.assertEqual(classify(TicketCreate(**base, affected=10)), ("high", "affected_threshold"))
        self.assertEqual(classify(TicketCreate(**base, affected=10, critical_service=True)), ("high", "critical_service"))

    def test_resolved_work_must_reopen_before_in_progress(self):
        self.assertFalse(can_transition("resolved", "in_progress"))
        self.assertTrue(can_transition("resolved", "open"))


if __name__ == "__main__":
    unittest.main()
