# Architecture and failure boundary

```mermaid
flowchart TD
    A[HTTP request] --> B[Strict request contract]
    B --> C{Read or write}
    C --> D[Read snapshot]
    C --> E[Begin immediate transaction]
    E --> F{Key or version valid}
    F -->|No| G[Conflict with no change]
    F -->|Yes| H[Ticket and audit update]
    H --> I[Replay receipt for create]
    I --> J[Commit]
```

The transport handles HTTP and validation. The policy function handles priorities and processing-state transitions. The repository owns parameterized SQL and the complete transaction; a route must not commit one table before another.

## Stored facts

- tickets: current editable fields, priority/reason, processing status, version and timestamps.
- idempotency: normalized-create-request hash and the exact creation response; retries do not append another audit event.
- audit: successful before/after states and a generated request ID. This is an application audit log, not tamper-proof external audit storage.

## Failure decisions

Input rejection occurs before a write. Idempotency mismatch and version mismatch occur inside a write transaction before modifying records. Any exception in the transaction rolls it back; tests force audit failure to check that neither the ticket nor replay receipt survives. SQLite serializes competing writers; BEGIN IMMEDIATE is not a distributed lock or proof of cross-service capacity safety.

A response may be lost after commit. Repeating a create is safe only with the original key and the same normalized payload. For PATCH, an old expected_version returns a conflict; read the current record and audit to reconcile instead of blindly repeating a change. There is deliberately no automatic write retry loop.

## Review questions

1. Why must an idempotency key be bound to a request hash?
2. Why does a replay receipt keep the original version even after an edit?
3. Where is the single commit boundary for creation?
4. What happens if audit insertion fails?
5. What does the local two-thread check prove, and what does it not prove?
6. Why does adding authentication require a separate object-authorization design?

The course does not automatically score these explanations.
