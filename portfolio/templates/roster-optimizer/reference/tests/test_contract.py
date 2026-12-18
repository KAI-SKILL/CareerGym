from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from roster_optimizer.contract import ContractError, load_problem, validate_problem, read_json


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.p = load_problem("data/tiny.json")

    def reject(self):
        with self.assertRaises(ContractError):
            validate_problem(self.p)

    def test_base_four_rules_supported(self):
        self.p["enabled_rules"].remove("max_assignments")
        validate_problem(self.p)

    def test_unknown_version_rejected(self):
        self.p["schema_version"] = "roster-v99"
        self.reject()

    def test_unknown_rule_rejected(self):
        self.p["enabled_rules"].append("min_rest_minutes")
        self.reject()

    def test_omitting_required_rule_rejected(self):
        self.p["enabled_rules"].remove("qualification")
        self.reject()

    def test_unknown_policy_field_rejected(self):
        self.p["employees"][0]["weekly_minutes"] = 2400
        self.reject()

    def test_duplicate_slot_rejected(self):
        self.p["slots"].append(deepcopy(self.p["slots"][0]))
        self.reject()

    def test_duplicate_employee_rejected(self):
        self.p["employees"].append(deepcopy(self.p["employees"][0]))
        self.reject()

    def test_multi_coverage_explicitly_unsupported(self):
        self.p["slots"][0]["coverage"] = 2
        self.reject()

    def test_boolean_cost_rejected(self):
        self.p["employees"][0]["costs"]["flex"] = True
        self.reject()

    def test_fractional_and_negative_costs_rejected(self):
        for value in [1.5, -1, "1"]:
            self.p["employees"][0]["costs"]["flex"] = value
            self.reject()

    def test_missing_cost_rejected(self):
        del self.p["employees"][0]["costs"]["flex"]
        self.reject()

    def test_unknown_available_slot_rejected(self):
        self.p["employees"][0]["available_slots"].append("missing")
        self.reject()

    def test_naive_time_rejected(self):
        self.p["slots"][0]["start"] = "2026-01-05T00:00:00"
        self.reject()

    def test_non_minute_time_rejected(self):
        self.p["slots"][0]["start"] = "2026-01-05T00:00:01+00:00"
        self.reject()

    def test_reverse_interval_rejected(self):
        self.p["slots"][0]["end"] = self.p["slots"][0]["start"]
        self.reject()

    def test_duplicate_json_key_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "input.json"
            path.write_text('{"id":1,"id":2}')
            with self.assertRaises(ContractError):
                read_json(path)

    def test_synthetic_marker_required(self):
        self.p["metadata"]["synthetic"] = False
        self.reject()

    def test_invalid_type_rejected_cleanly(self):
        self.p["slots"][0]["type"] = []
        self.reject()


if __name__ == "__main__":
    unittest.main()
