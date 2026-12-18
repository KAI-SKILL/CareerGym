# Roster optimizer · 排班优化工程作品

A runnable synthetic workforce-scheduling exercise for a solver-engineering portfolio. It translates a strict JSON rule contract into actual OR-Tools CP-SAT binary variables, verifies every returned schedule independently, and compares with a greedy heuristic and a tiny exhaustive enumerator. This is guided reference code; independent extension and human review remain learner work.

面向 RosterLab 类优化工程岗位的练习：不只得到一张排班表，还要解释政策、约束、求解状态、反例、目标单位、数据血缘与交付证据。仅用合成数据，不代表某雇主系统、生产部署、真实收益或法规合规。

## Run from this project folder

Python3.11 or3.12 is the intended CI matrix. A provider local run used OR-Tools9.15.6755; record your own environment. Internet access is needed for dependency installation, not fixture execution.

POSIX:

```sh
python3 -m venv .venv
./.venv/bin/python -m pip install -r requirements.txt
./.venv/bin/python -m pip check
./.venv/bin/python tools/record_environment.py
./.venv/bin/python -m unittest discover -s tests -v
./.venv/bin/python tools/verify_project.py
./.venv/bin/python -m roster_optimizer solve --input data/week.json --method cp-sat --output artifacts/week.json
./.venv/bin/python -m roster_optimizer verify --input data/week.json --solution artifacts/week.json --output artifacts/week-check.json
```

Windows PowerShell:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe tools/record_environment.py
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe tools/verify_project.py
.\.venv\Scripts\python.exe -m roster_optimizer solve --input data/week.json --method cp-sat --output artifacts/week.json
.\.venv\Scripts\python.exe -m roster_optimizer verify --input data/week.json --solution artifacts/week.json --output artifacts/week-check.json
```

Open `artifacts/verification/index.html`; full evidence is `latest.json` beside it. `benchmark --output-dir artifacts/benchmark` generates another report. Every output path must remain inside project `artifacts/`, `evidence/` or `runtime/`; inputs cannot be overwritten by a CLI output. Reports include actual statuses, assignments, coverage, violation counts, time, solver version, seed/time-budget/worker parameters and input/code SHA-256.

Re-running with the same output path atomically replaces the previous generated result. Use a new path if you want to retain a historical run. `solve` and `verify` refuse an output that aliases a consumed input or solution, including hard links; they do not modify the input bytes.

## Supported contract

| Capability | Implemented boundary |
|---|---|
| Input | Strict roster-v1; eight fictional staff, seven days, three shift types in week fixture |
| Hard rules | Qualification, slot availability, exactly-one coverage, absolute-time non-overlap; optional assignment COUNT cap |
| Objective | Minimize nonnegative integer synthetic points per employee-slot pair |
| Independent checker | Missing/duplicate/unknown slots, unknown staff, all enabled hard rules and declared cost |
| Algorithms | Deterministic greedy; exhaustive eligible product≤100000; actual CP-SAT |
| Status | partial / not_solved / unknown / feasible / optimal / infeasible / model_invalid remain distinct |
| Not implemented | Weekly minutes, minimum rest, consecutive workdays, prior-week history, fairness policy, multi-person coverage |

Unknown versions/rules/fields fail, including `coverage=2` in v1. Timezone offsets support overlap comparisons only; they do not implement weekly attribution or cross-week history.

## Measured reference examples

The provider's actual local OR-Tools9.15.6755 run observed: tiny optimum3 points (greedy9), greedy trap partial but feasible optimum3, enumeration131072 combinations →not_solved while CP-SAT proves17, weekly168 binary variables/57 constraints and optimum342 versus greedy379. The zero-budget weekly run actually returned UNKNOWN. All figures are synthetic points from these exact fixtures. Re-run for current timings and provenance; no real savings claim is justified. Feasible/model_invalid status mappings are tested, but these fixtures do not claim to have triggered both states in a real run.

## Learn by building / 边做边学

In CareerGym, start with the15-phase handbook and `portfolio.py create`; the starter intentionally raises NotImplementedError. Apply stage files, inspect them, predict a counterexample, run commands and keep your own interpretation. The reference solves only declared rules. Read [contract](docs/contract.md), [manual proofs](docs/manual_examples.md), [status guide](docs/statuses.md), [delivery](docs/delivery.md), and the [independent multi-person task](docs/independent_task.md).

Existing tests are provider evidence. Multi-person coverage has no supplied answer and must not be marked done until your implementation, actual failing/passing logs and review exist. Record your contribution in [AUTHORSHIP](AUTHORSHIP.md) and [contribution record](docs/contribution.md). CI configuration targets Linux/Windows and Python3.11/3.12; a remote pass must be linked after actual GitHub execution. See [sources](SOURCES.md) for official APIs and data lineage.
