# Independent change: multi-person coverage / 独立扩展：多人覆盖

**No implementation answer is supplied.** roster-v1 rejects `coverage=2`. Passing existing tests or copying reference code does not complete this task. Design, implement, test and review a new explicit rule version that allows a slot to require two or more distinct employees while preserving old v1 behavior.

## Design decisions to write before coding

- Decide the version contract, whether coverage0 is valid, maximum supported coverage, and the meaning of exactly-required versus at-least-required coverage. Do not silently choose semantics; state and test the choice.
- Explain what changes in binary decisions, checker row cardinality, distinct employees, count cap and objective. Keep hard qualification/availability/overlap constraints intact.
- Explain how exhaustive enumeration counts combinations for multiple people, avoids duplicate employee sets/permutations, and applies the100000 guard before expensive work. Over-limit must still mean not_solved.
- Decide what a partial greedy slot means and how its unmet headcount is recorded. Document why greedy failure remains distinct from infeasibility.

## Required acceptance evidence

1. All supplied v1 tests still pass without changing their intent or weakening unsupported-rule checks. v1 coverage2 remains rejected; the new contract must be explicit.
2. A one-slot/two-qualified-worker requirement of2 is satisfied by two different employee IDs; assigning the same employee twice fails independent verification.
3. If only one qualified available employee exists for required2, both model and complete tiny enumeration return infeasible. Unknown employees, missing people and extra assignments receive clear checker evidence.
4. Construct a case where the cheapest two workers overlap another slot; the model must allocate legally and the checker independently rejects a handcrafted overlapping alternative.
5. Exactly-at-count-cap passes; adding one more assignment fails. Define and verify whether a person's one slot counts once even when the slot has several staff.
6. Hand-calculate at least two multi-person tiny optima, then compare actual CP-SAT and exhaustive results by legality and cost. Include a tie where different worker sets have the same optimum.
7. Empty problem remains empty/cost0. Enumeration beyond100000 returns not_solved. Unknown future versions and unsupported rule names still fail before solving.
8. Add tests first and retain their actual failing log on the base implementation; then show actual passing logs, code diff and a human review. Do not rewrite the expected result to make an invalid schedule pass.
9. Extend JSON/HTML report fields, input lineage and README to explain headcount coverage, not simply the fraction of slot IDs appearing once. No invented runtime savings or business adoption.

## Review deliverables

Your specification, fixture design, model/checker changes, new tests, before/after execution evidence, version migration note, contribution record, and a short oral explanation. Ask a reviewer to choose a new unseen fixture. A patch that passes only your own happy-path test is insufficient.

## Separate future boundary

Weekly integer-minute caps, minimum rest, consecutive local workdays, previous-week history and rolling fourteen-day attribution belong to Q104 and later. This task does not claim to implement them. Likewise equal-night fairness needs a defined eligible comparison population; disqualified employees must never be made eligible just to improve an average.
