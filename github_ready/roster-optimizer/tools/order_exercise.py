from copy import deepcopy
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from roster_optimizer.contract import load_problem
from roster_optimizer.solvers import greedy, enumerate_micro
from roster_optimizer.report import write_json


def main():
    base = load_problem("data/greedy_trap.json")
    for label in ("original", "reversed_slots", "reversed_employees"):
        problem = deepcopy(base)
        if label == "reversed_slots":
            problem["slots"].reverse()
        if label == "reversed_employees":
            problem["employees"].reverse()
        result = {"problem": problem, "greedy": greedy(problem), "enumeration": enumerate_micro(problem)}
        write_json(f"artifacts/order-exercise/{label}.json", result)
        print(label, result["greedy"]["status"], "proven optimal cost", result["enumeration"]["cost"])


if __name__ == "__main__":
    main()
