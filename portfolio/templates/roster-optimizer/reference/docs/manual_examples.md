# Hand proofs, counterexamples and transfer / 人工证明与迁移

## Tiny optimum

`data/tiny.json` has adjacent flex/day then exclusive/night. A and B both qualify, both available, each may work two. Costs are A=(1,8), B=(5,2). The four assignments have total costs AA=9, AB=3, BA=13, BB=7. All are legal. Therefore optimum=3. Check legality before comparing the minimum. No performance or business outcome follows from this toy example.

## Greedy failure is not infeasibility

`data/greedy_trap.json`: A qualifies for day/night, B only day; each has cap1. flex is first and may use A/B, exclusive is second and can only use A. Greedy with employee order A,B assigns A/flex then cannot fill exclusive: coverage1/2, one coverage violation, status partial. A legal witness is B/flex plus A/exclusive, total2+1=3. Enumeration and CP-SAT must independently verify it.

Reverse slot order: A/exclusive first then B/flex succeeds. Reverse employee order while retaining original slot order: B/flex then A/exclusive also succeeds. Feasibility does not change when input order changes. A randomized baseline would need an explicit algorithm, recorded seed and multiple-run distribution; the provided baseline is deterministic and records both orders.

Run the executable order exercise after applying solvers:

```sh
python tools/order_exercise.py
```

It writes original/reversed candidates and checks in `artifacts/order-exercise/`. These outputs demonstrate an order effect; your own explanation is still required.

## Limits and infeasibility

`enum_limit` has 17 adjacent slots and two employees who can cover every slot: 2^17=131072 raw eligible combinations. The exhaustive baseline stops BEFORE enumeration with not_solved and examined=0, even though assigning all to A is feasible and optimal at17. `infeasible` has a night slot and only a day-qualified employee; there is no candidate, so infeasible is justified. A cap conflict can also be infeasible despite every slot individually having candidates.

## Minimal boundary exercise

Read `tests/test_checker.py` and write your own table BEFORE running it: unknown staff, missing slot, duplicate slot, extra slot, disallowed qualification, unavailable slot, exactly-at-cap, cap+1, touching intervals, one-minute overlap, wrong cost. Predict both rule name and actual offending IDs. A test count alone does not prove you understood the rules.

## Transfer: maintenance scheduling

Reuse binary task-to-resource decisions, eligible sets, availability windows, overlap checks, coverage and a written integer objective. Rebuild resource semantics: a machine may require several technician skills, an asset shutdown may forbid simultaneous jobs, tasks may have precedence, variable duration and shared tools. Do not simply rename employees and assert the same constraints apply. Deliver your own variable/constraint map and one case proving where the old model fails.
