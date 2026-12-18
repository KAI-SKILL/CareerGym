# Contract, policy questions and model / 规则合同与模型

## Version and units

`schema_version=roster-v1`. `cost_unit=synthetic_point`: a nonnegative integer penalty per employee-slot pair, 0–1,000,000 inclusive. The objective is the SUM of chosen penalties. Costs do not represent currency, wages, hours or measured savings. Booleans/floats/negative values are rejected. The total is bounded below 2^53 so reporting does not silently round large integers.

`enabled_rules` always includes `qualification`, `availability`, `coverage`, `no_overlap`. `max_assignments` is the only additional supported rule. The foundation exercise removes it explicitly; the completed reference uses all five. Its field remains in the schema even when disabled, and the checker reports only the actual enabled set. Unknown versions, rule names and object fields fail validation. A `weekly_minutes` or `fairness` field is an error, not silently ignored metadata.

Times must be ISO 8601 with explicit UTC offset and whole-minute instants. Intervals are half-open `[start,end)` and converted to absolute UTC for overlap. Adjacent intervals are allowed. This says nothing about minimum rest, daily maximum work, natural-week attribution or past-week history.

## Facts and model mapping

Let employees be E, slots S, and binary x[e,s] be 1 if employee e works slot s. We create |E|×|S| binary variables, including disallowed pairs fixed to zero.

| Field / fact | Rule or objective | Satisfying example | Violating example |
|---|---|---|---|
| employee.qualifications, slot.type | If type not in qualifications, x[e,s]=0 | A qualifies for night and works exclusive | B only qualifies for day but works exclusive |
| employee.available_slots | If slot id absent, x[e,s]=0 | flex is in A's availability | remove flex, still assign A |
| slot.coverage=1 | For each s, sum_e x[e,s]=1 | flex occurs once | flex missing, duplicated or unknown extra slot |
| slot.start/end | For overlapping s,t, x[e,s]+x[e,t]≤1 | A works 00:00–01:00 and 01:00–02:00 | second starts 00:59, one minute overlaps |
| employee.max_assignments | When enabled, sum_s x[e,s]≤cap[e] | A works two, cap=2 | A works two, cap=1 |
| employee.costs[slot.id] | Minimize sum_e,s cost[e,s]×x[e,s] | tiny A/flex=1 + B/exclusive=2 →3 | declared candidate cost0 instead of3 |

All IDs are nonempty unique strings. `costs` must cover all slots, including pairs prohibited by other rules. This avoids accidental missing-cost defaults. `available_slots` only names known slots. `coverage=2` is explicitly rejected in v1; it is the independent extension brief.

## Clarification before expanding scope

| Business request | Questions that must be settled | Current behavior |
|---|---|---|
| “Everyone should have equal nights” | Compare all staff, only qualified staff, only available qualified staff, or contracted fractions? Count or duration? Max-min gap, deviation or weighted score? | Unimplemented; no fairness score reported |
| “A cannot do nights but everyone must have equal nights” | Is A excluded from the comparison pool? Is equality hard or a preference? Is a zero-night policy intended? | Qualification stays hard; never relax it silently |
| “Avoid too much continuous work” | Consecutive days versus minutes? Which local-day zone? Overnight attribution? Prior-week state? | Unimplemented; Q104 future boundary |
| “Collect maximum working hours” | Per week/month/rolling window? Paid breaks? Carry-in shifts? | Intake only; assignment count is NOT an hours cap |
| “Respect preferences and minimize cost” | Which preferences have penalties, point scale, eligible population, weights, tie handling and priority versus wages? | Only supplied synthetic per-pair cost points; no separate preference/fairness engine |

The fixture imposes training assumptions, not labor-law requirements. A sensible next version needs a written rule contract before both solver and checker are upgraded. Do not label current plans lawful or production-ready.

## Three different boundary cases

1. Empty slots: the empty schedule is a valid optimum of 0 points. CP wrapper records `execution=trivial_empty_proof` rather than pretending a timed solver search happened.
2. A slot with no qualified available employee: explicit infeasible proof, irrespective of the enumeration cap.
3. Duplicate slot IDs: invalid input, not an optimization infeasibility result. The JSON loader also rejects duplicate object keys.

## Independent inspection

`checker.verify(problem,candidate)` does not import a solver or read a candidate's `status`. It validates the rule contract and every assignment, including missing/duplicate/extra slots, unknown employee IDs, qualifications, availability, interval overlaps, enabled count caps and recomputed integer cost. Thus an illegal candidate labelled optimal still fails. A legal candidate labelled infeasible still passes the candidate check; that does not validate the caller's status label.

The checker shares timestamp parsing and schema validation, so schema/parser defects remain a possible common-mode risk. It independently implements constraint checks and does not reuse a solver model, eligibility function or feasibility decision. Tests include offset-equivalent timestamps and explicit hand witnesses.
