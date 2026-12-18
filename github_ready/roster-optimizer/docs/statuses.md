# Status semantics and actual evidence

| Method/status | Meaning | Candidate/check | What you must not infer |
|---|---|---|---|
| CP-SAT optimal | Actual solver proved the reported optimum; empty case uses explicit trivial proof | Full independently verified candidate | That all imaginable employment rules were modeled |
| CP-SAT feasible | Actual solver found a legal candidate without proof of optimum | Full independently verified candidate | That incumbent cost is best possible |
| CP-SAT infeasible | Actual solver proved no assignment satisfies this model | No candidate; cost/check null | That the business problem has no solution under a different policy |
| CP-SAT unknown | Solver returned UNKNOWN, e.g. time budget exhausted before a candidate/proof | No fabricated assignment, cost/check null | Infeasibility |
| CP-SAT model_invalid | OR-Tools rejected its internal model | No candidate, distinct status | Input business infeasibility |
| enumerate optimal/infeasible | Every eligible combination was checked (at most100000) | Best full candidate, or no candidate | Scalable general optimization performance |
| enumerate not_solved | Eligible product exceeds100000; examined0 | No candidate, no proof | Infeasibility |
| greedy feasible | This ordered heuristic found a complete legal candidate | Checked, not proven optimal | Minimum cost |
| greedy partial | This prefix left uncovered slots | Partial candidate checked; coverage violations visible | Global infeasibility |

Contract/JSON errors are rejected before modeling and CLI exits2. Verify exits0 if legal and1 if illegal. Missing dependency exits3. Solve exits0 when it successfully reports a mathematical status, including infeasible/unknown/not_solved; automation must inspect JSON `status`, not infer feasibility from process exit0.

Time limit is a finite0–60 seconds and applies to CP-SAT search, not input parsing, model construction or checker work. Default10 seconds; seed17; one search worker. `elapsed_seconds` covers adapter work and checking, `solver_wall_seconds` is the solver's measurement. Record actual machine/Python/dependency versions; single runs are observations, not statistically sound speed comparisons.

The provider observed OPTIMAL, INFEASIBLE and UNKNOWN in real OR-Tools9.15.6755 runs. `FEASIBLE` and `MODEL_INVALID` mappings are unit-tested; this is **not** a claim that the supplied fixtures triggered those states in a real solve. `week_zero_budget` records the actual result returned, not a hardcoded UNKNOWN label. Another version/platform may solve some trivial cases within presolve; preserve the reported evidence.

Every returned complete schedule passes the same checker after decoding. Partial greedy assignments also have a checker result. No-candidate solver states have verification=null, not a fake “passed” label.

Equal-cost optimal assignments may differ. Compare legal=true and optimum cost; do not require CP-SAT to use the enumerator's first tie or input order.
