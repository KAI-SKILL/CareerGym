from copy import deepcopy
import unittest
import ortools
from ortools.sat.python import cp_model
from roster_optimizer.contract import load_problem, ContractError
from roster_optimizer.checker import verify
from roster_optimizer.solvers import greedy, enumerate_micro, solve_cp_sat, cp_status_name


class SolverTests(unittest.TestCase):
    def test_tiny_manual_optimum_matches_real_solver(self):
        p = load_problem("data/tiny.json")
        exhaustive, cp = enumerate_micro(p), solve_cp_sat(p)
        self.assertEqual((exhaustive["status"], cp["status"]), ("optimal", "optimal"))
        self.assertEqual((exhaustive["cost"], cp["cost"]), (3, 3))
        self.assertEqual(cp["solver_version"], ortools.__version__)
        self.assertEqual(cp["execution"], "ortools.CpSolver.solve")
        self.assertTrue(verify(p, cp)["valid"])

    def test_equal_cost_solutions_need_not_have_equal_assignment(self):
        p = load_problem("data/tiny.json")
        for e in p["employees"]:
            e["costs"] = {s["id"]: 1 for s in p["slots"]}
        for rows in [[{"slot_id": s["id"], "employee_id": worker} for s in p["slots"]] for worker in ("A", "B")]:
            self.assertTrue(verify(p, {"assignments": rows, "cost": 2})["valid"])
        self.assertEqual(enumerate_micro(p)["cost"], solve_cp_sat(p)["cost"])

    def test_greedy_failure_has_constructive_witness(self):
        p = load_problem("data/greedy_trap.json")
        baseline = greedy(p)
        self.assertEqual(baseline["status"], "partial")
        self.assertEqual(len(baseline["uncovered"]), 1)
        witness = {"assignments": [{"slot_id": "flex", "employee_id": "B"}, {"slot_id": "exclusive", "employee_id": "A"}], "cost": 3}
        self.assertTrue(verify(p, witness)["valid"])
        self.assertEqual(enumerate_micro(p)["status"], "optimal")
        self.assertEqual(solve_cp_sat(p)["cost"], 3)

    def test_greedy_slot_order_changes_outcome_not_feasibility(self):
        p = load_problem("data/greedy_trap.json")
        p["slots"].reverse()
        self.assertEqual(greedy(p)["status"], "feasible")
        self.assertEqual(enumerate_micro(p)["cost"], 3)

    def test_greedy_employee_order_changes_outcome(self):
        p = load_problem("data/greedy_trap.json")
        p["employees"].reverse()
        self.assertEqual(greedy(p)["status"], "feasible")

    def test_empty_is_zero_cost(self):
        for operation in (greedy, enumerate_micro, solve_cp_sat):
            result = operation(load_problem("data/empty.json"))
            self.assertEqual(result["assignments"], [])
            self.assertEqual(result["cost"], 0)
            self.assertTrue(result["verification"]["valid"])

    def test_no_candidate_is_proven_infeasible(self):
        p = load_problem("data/infeasible.json")
        for operation in (enumerate_micro, solve_cp_sat):
            result = operation(p)
            self.assertEqual(result["status"], "infeasible")
            self.assertFalse(result["candidate_available"])

    def test_count_only_conflict_is_proven_infeasible(self):
        p = load_problem("data/tiny.json")
        for e in p["employees"]:
            e["max_assignments"] = 0
        self.assertEqual(enumerate_micro(p)["status"], "infeasible")
        self.assertEqual(solve_cp_sat(p)["status"], "infeasible")

    def test_enumeration_limit_is_not_infeasible(self):
        p = load_problem("data/enum_limit.json")
        baseline = enumerate_micro(p)
        self.assertEqual(baseline["combinations"], 131072)
        self.assertEqual(baseline["examined"], 0)
        self.assertEqual(baseline["status"], "not_solved")
        self.assertEqual(solve_cp_sat(p)["cost"], 17)

    def test_real_zero_budget_does_not_fabricate_infeasibility(self):
        result = solve_cp_sat(load_problem("data/week.json"), time_limit=0)
        # Assert the API relationship, not a universal timing promise across versions.
        self.assertIn(result["status"], ("unknown", "feasible", "optimal"))
        if result["status"] == "unknown":
            self.assertFalse(result["candidate_available"])
            self.assertIsNone(result["cost"])
            self.assertIsNone(result["verification"])

    def test_all_five_solver_statuses_have_distinct_mapping(self):
        actual = [cp_status_name(status, cp_model) for status in (cp_model.UNKNOWN, cp_model.FEASIBLE, cp_model.OPTIMAL, cp_model.INFEASIBLE, cp_model.MODEL_INVALID)]
        self.assertEqual(actual, ["unknown", "feasible", "optimal", "infeasible", "model_invalid"])
        # This is a mapping test, not a claim each state occurred in a real solve.

    def test_week_meets_supported_rules(self):
        p = load_problem("data/week.json")
        self.assertEqual((len(p["employees"]), len(p["slots"]), len(p["shift_types"])), (8, 21, 3))
        result = solve_cp_sat(p)
        self.assertIn(result["status"], ("optimal", "feasible"))
        self.assertTrue(result["verification"]["valid"])
        self.assertEqual(result["model_size"]["binary_variables"], 168)

    def test_invalid_runtime_parameters_rejected(self):
        p = load_problem("data/tiny.json")
        for value in [-1, float("nan"), 61, True]:
            with self.assertRaises(ContractError):
                solve_cp_sat(p, time_limit=value)

    def test_basic_four_rules_remain_supported_in_solver(self):
        p = load_problem("data/tiny.json")
        p["enabled_rules"].remove("max_assignments")
        for e in p["employees"]:
            e["max_assignments"] = 0
        self.assertEqual(solve_cp_sat(p)["cost"], 3)


if __name__ == "__main__":
    unittest.main()
