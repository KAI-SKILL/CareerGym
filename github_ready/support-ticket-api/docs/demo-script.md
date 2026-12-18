# 2–3 minute reviewer demonstration

Use only synthetic records. Record the exact commit and environment before the demo.

1. Show the README business problem and the three-layer split (contract / policy / storage).
2. Start the API, create one ticket and explain the returned priority reason.
3. Repeat the same creation with its key: show one record and one create audit; reuse the key with changed data and show409.
4. Update with the current version; repeat the old version and show409 without losing the first change.
5. Show the audit before/after and one deliberately failing regression from your own independent change.
6. Run the realHTTP smoke and point to the restart checks. State that local SQLite is not a production multi-user deployment.
7. End with your actual independent merge change, commit diff and remaining limitation. If you have not done it, say this is a guided reference exercise.

Do not claim an employer used the project, invent performance numbers or call generated examples customer data.
