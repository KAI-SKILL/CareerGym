# Data provenance and licence

All names, identifiers and records here were invented for the CareerGym learning project on 2026-11-16. They do not describe real customers, employers or transactions. The small fixed fixtures make every metric hand-checkable; they are not a representative New Zealand business dataset.

The project uses NZD integer cents for its exercise contract. It does not model tax, currency conversion, payment settlement, partial refunds or accounting recognition. `refunded` is a full-refund current state; it contributes zero paid value, while a separate metric reports the original refunded amount.

Initial file: 11 data rows. Three rows fail field validation; one additional otherwise-valid row has an unknown customer and is quarantined at ingest. Seven valid rows become current orders. The initial paid value is 23,500 cents. Corrections update three orders and add one; current paid value becomes 21,400 cents. A zero-valued paid order counts as one paid order.

The conflicting file first offers a new order, then conflicts with an already-seen revision. The whole file must roll back, including the apparently valid new order.

These synthetic fixtures may be reused with this project. External or employer data must be reviewed separately and must not be substituted into a public portfolio without permission.
