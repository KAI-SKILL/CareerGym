from copy import deepcopy
import unittest
from roster_optimizer.contract import load_problem, ContractError
from roster_optimizer.checker import verify


class CheckerTests(unittest.TestCase):
    def setUp(self):
        self.p = load_problem("data/tiny.json")
        self.c = {"assignments": [{"slot_id": "flex", "employee_id": "A"}, {"slot_id": "exclusive", "employee_id": "B"}], "cost": 3}

    def rules(self):
        return {v["rule"] for v in verify(self.p, self.c)["violations"]}

    def test_valid_candidate_ignores_infeasible_status(self):
        self.c["status"] = "infeasible"
        self.assertTrue(verify(self.p, self.c)["valid"])

    def test_forged_optimal_missing_slot_rejected(self):
        self.c["status"] = "optimal"
        self.c["assignments"].pop()
        self.c["cost"] = 1
        self.assertIn("coverage", self.rules())

    def test_duplicate_slot_rejected(self):
        self.c["assignments"].append(deepcopy(self.c["assignments"][0]))
        self.c["cost"] += 1
        self.assertIn("coverage", self.rules())

    def test_extra_slot_rejected(self):
        self.c["assignments"].append({"slot_id": "unknown", "employee_id": "A"})
        self.assertIn("coverage", self.rules())

    def test_unknown_employee_rejected(self):
        self.c["assignments"][0]["employee_id"] = "ghost"
        self.assertIn("identity", self.rules())

    def test_unqualified_employee_rejected(self):
        self.p["employees"][1]["qualifications"] = ["day"]
        self.assertIn("qualification", self.rules())

    def test_unavailable_employee_rejected(self):
        self.p["employees"][0]["available_slots"] = []
        self.assertIn("availability", self.rules())

    def test_cost_tamper_rejected(self):
        self.c["cost"] = 0
        self.assertIn("cost", self.rules())

    def test_boolean_cost_rejected(self):
        self.c["cost"] = True
        self.assertIn("cost", self.rules())

    def test_count_equal_cap_passes_one_over_fails(self):
        self.c["assignments"][1]["employee_id"] = "A"
        self.c["cost"] = 9
        self.assertTrue(verify(self.p, self.c)["valid"])
        self.p["employees"][0]["max_assignments"] = 1
        self.assertIn("max_assignments", self.rules())

    def test_base_four_do_not_claim_count_checked(self):
        self.p["enabled_rules"].remove("max_assignments")
        self.p["employees"][0]["max_assignments"] = 0
        checked = verify(self.p, self.c)
        self.assertTrue(checked["valid"])
        self.assertNotIn("max_assignments", checked["checked_rules"])

    def test_touching_intervals_pass_and_overlap_fails(self):
        self.c["assignments"][1]["employee_id"] = "A"
        self.c["cost"] = 9
        self.assertTrue(verify(self.p, self.c)["valid"])
        self.p["slots"][1]["start"] = "2026-01-05T00:59:00+00:00"
        self.assertIn("no_overlap", self.rules())

    def test_offsets_describe_same_absolute_overlap(self):
        self.c["assignments"][1]["employee_id"] = "A"
        self.c["cost"] = 9
        self.p["slots"][1]["start"] = "2026-01-05T01:30:00+01:00"
        self.p["slots"][1]["end"] = "2026-01-05T02:00:00+01:00"
        self.assertIn("no_overlap", self.rules())

    def test_unknown_rules_never_silently_verified(self):
        self.p["enabled_rules"].append("fairness")
        with self.assertRaises(ContractError):
            verify(self.p, self.c)

    def test_empty_candidate_is_valid_for_empty_problem(self):
        self.assertTrue(verify(load_problem("data/empty.json"), {"assignments": [], "cost": 0})["valid"])

    def test_malformed_assignment_rejected(self):
        self.c["assignments"][0]["extra"] = 1
        self.assertIn("format", self.rules())

    def test_candidate_cannot_claim_unknown_rule_version(self):
        self.c["schema_version"] = "roster-v99"
        self.assertIn("contract", self.rules())

    def test_candidate_cannot_claim_different_rule_set(self):
        self.c["enabled_rules"] = ["fairness"]
        self.assertIn("contract", self.rules())

    def test_candidate_cannot_change_cost_unit(self):
        self.c["cost_unit"] = "dollars"
        self.assertIn("cost", self.rules())


if __name__ == "__main__":
    unittest.main()
