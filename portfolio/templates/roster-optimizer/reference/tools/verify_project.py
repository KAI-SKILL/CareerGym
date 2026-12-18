"""Finite local verification. Writes only artifacts/; never edits source evidence."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from roster_optimizer.report import benchmark


def main():
    report = benchmark(output_directory="artifacts/verification")
    rows = {(r["case"], r["method"]): r for r in report["results"]}
    assert rows["greedy_trap", "greedy"]["status"] == "partial"
    assert rows["greedy_trap", "cp-sat"]["status"] == "optimal"
    assert rows["enum_limit", "enumerate"]["status"] == "not_solved"
    assert rows["infeasible", "cp-sat"]["status"] == "infeasible"
    assert rows["empty", "cp-sat"]["cost"] == 0
    assert rows["week", "cp-sat"]["verification"]["valid"]
    assert all(r["verification"]["valid"] for r in report["results"] if r["status"] in ("optimal", "feasible"))
    print(f"Measured {len(report['results'])} runs; {len(report['optimal_cost_comparisons'])} independently checked optimal-cost comparisons. See artifacts/verification/index.html")


if __name__ == "__main__":
    main()
