"""Validate report fingerprints and candidates against current checked-in sources."""
import argparse
from hashlib import sha256
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from roster_optimizer.contract import load_problem, read_json
from roster_optimizer.checker import verify


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", default="artifacts/verification/latest.json")
    args = parser.parse_args()
    report = read_json(args.report)
    for item in report["input_lineage"] + report["code_lineage"]:
        if sha256(Path(item["path"]).read_bytes()).hexdigest() != item["sha256"]:
            raise SystemExit(f"stale or modified source: {item['path']}; regenerate the measured report")
    problems = {x["case"]: load_problem(x["path"]) for x in report["input_lineage"]}
    checked = 0
    for result in report["results"]:
        if result["status"] in {"optimal", "feasible"}:
            problem = problems["week" if result["case"] == "week_zero_budget" else result["case"]]
            if not verify(problem, result)["valid"]:
                raise SystemExit("saved complete candidate failed independent verification")
            checked += 1
    print(f"Current source hashes match; {checked} saved complete candidates verified. Hashes do not establish authorship or an untampered execution environment.")


if __name__ == "__main__":
    main()
