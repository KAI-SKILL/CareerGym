# Independent change: reproduce a report as of an earlier committed batch

The analyst now needs to reproduce the figures visible after batch1 even after later corrections have arrived. Implement `report --as-of-run <positive run id>` and record your design before coding. No solution or ready-made SQL for this feature is supplied.

Acceptance:

1. Existing `report` without the flag still reports current state and passes all existing tests.
2. After initial and corrections batches exist, `--as-of-run 1` reconstructs 7 current orders,4 paid orders,23,500 cents; `--as-of-run 2` reconstructs8/5/21,400. Determine versions visible by committed batch identity, not by order_date or current_orders.
3. Unknown, zero, negative and noninteger run ids fail clearly, exit nonzero and do not leave a partial output directory.
4. A later old revision must not overwrite a higher version already visible at the chosen run. An order first introduced after the cutoff must not leak into earlier reports.
5. Customer and daily aggregates, quarantine counts, manifest source list and metric description all use the same cutoff. Explain the customer-registry assumption.
6. Repeat an old report into a new output directory and compare its logical data; generated timestamps or output paths are not a reason to accept changed metrics.
7. Add independent tests that fail before your implementation, including an input whose order_date predates the cutoff but whose first ingestion is later.

Evidence: a short design note, failing-before/passing-after test output, an actual two-cutoff comparison, code review of the SQL and CLI, a commit diff, and updated README/AUTHORSHIP contribution details. Do not claim completion merely because you opened this file or copied reference code.
