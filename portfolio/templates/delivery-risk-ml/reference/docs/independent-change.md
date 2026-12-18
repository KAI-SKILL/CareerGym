# Independent change — operational review cost and daily capacity

Status: **not implemented by the supplied reference**. Do this only after explaining and reproducing the guided workflow.

New request: the operations team can inspect at most five flagged orders per booking day, and judges a missed delay to cost four review units while reviewing an on-time order costs one. Replace validation-F1-only selection with a documented cost/capacity policy. The current one-order-per-day fixture cannot validate the capacity cap; construct a separate synthetic multi-order-per-day development fixture, then freeze a later evaluation fixture before inspecting its labels. Do not modify or reuse the existing holdout to tune the new policy.

Acceptance:

1. Keep prediction-time feature availability and label-availability gates. Explain and test same-day grouping.
2. Implement the cost equation and tie-breaking, select policy only on development/validation data, and cap actual daily review selections at five.
3. Test zero candidates, tied risk scores, more than five candidates, no positive labels and late-arriving labels. Show denominators and undefined metrics explicitly.
4. Compare against the original threshold policy on a newly frozen evaluation set. Report total cost, selections/day, missed delays and precision/recall with defined flags; do not promise improvement.
5. Preserve old run evidence, record new data/source hashes, and show a reviewer one failure before the fix and the final tests.
6. Update README and docs/MY_CONTRIBUTIONS.md with actual decisions and help used. Produce a small reviewed commit sequence rather than claiming a copied snapshot as independent development.

No implementation or expected metric is supplied for this change.
