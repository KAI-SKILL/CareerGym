# Build, acceptance, export and GitHub

The CareerGym handbook creates `my_projects/roster-optimizer` from a deliberately unfinished starter. Apply one phase at a time, review the named files, then run its commands. If a starter TODO is replaced, `--replace-with-backup` is explicit and the old file is retained in `.careergym/backups`. Do not repeat replacement over your own independent edits without inspecting the diff.

## Project layout and boundaries

| Path | Purpose |
|---|---|
| roster_optimizer/ | Versioned contract, checker, three algorithms, CLI, provenance reports |
| data/ | Six tracked deterministic synthetic fixtures |
| tests/ | Provider baseline tests, distinct from learner-authored extension tests |
| tools/ | Data consistency, order exercise, environment capture and bounded acceptance runner |
| docs/ | Rule decisions, hand examples, status semantics, independent brief, contribution record |
| artifacts/, evidence/, runtime/ | Generated outputs only; ignored by git/export |
| .venv/ | Isolated dependencies; ignored by git/export |
| .github/workflows/ci.yml | Intended Linux/Windows × Python3.11/3.12 remote validation |

## Acceptance sequence

1. Validate fixture generator agreement and `pip check` in the local venv.
2. Execute the full baseline test suite and actual benchmark. Verify report input and code hashes belong to the files under review. A saved old report is not evidence for changed code.
3. Inspect all complete candidates with the independent checker. The greedy trap must retain a visible partial failure and a separate feasible witness; do not hide failure rows to improve the report.
4. Distinguish provider-run evidence from your own learning and implementation. Complete the independent task only with failing-to-passing logs, authored diff and reviewer evidence.
5. Run CareerGym `verify`, then `publish-check`, then `export`. `publish-check` confirms a current local verification/source fingerprint, not mastery or remote CI.
6. Inspect the export before uploading. No real schedules, personal data, environment files, credentials, caches or venv. Generated local output folders are intentionally excluded; if you want a public result, review and write a concise synthetic-only results document outside ignored paths, then repeat checks.

## GitHub publication from the clean exported folder

Run these commands only after the local export exists and has been inspected. GitHub CLI authentication and your chosen repository owner are required. `gh auth status` checks the existing session; if not authenticated, complete `gh auth login` yourself. These instructions do not establish a remote upload has happened.

```sh
git init
git add .
git status --short
git diff --cached --check
git diff --cached --stat
git diff --cached
git commit -m "Add synthetic roster optimizer and reproducible checks"
git branch -M main
gh auth status
gh api user --jq .login
gh repo create roster-optimizer --public --source=. --remote=origin --push
gh run list --limit 5
```

PowerShell and POSIX use these same git/gh commands. If the repository name exists, choose a new name or deliberately inspect the intended existing remote; never force-push or overwrite unrelated work. If you prefer private, replace `--public` with `--private`; put only an accessible public URL on a public résumé after you decide to publish it. If an empty remote was already created, use its verified URL with `git remote add origin <verified-url>` and `git push -u origin main` instead of creating another.

After an actual Actions run, record its URL, matrix results and any environment differences in your own contribution record. A workflow YAML or local Linux test pass does not prove Windows/Python3.12 execution.

If commit identity is missing, configure `git config --local user.name "your chosen public name"` and `git config --local user.email "your verified GitHub noreply address"` inside this repository only. Copy the exact noreply address from your own GitHub email settings; do not invent an address or use the course provider's identity. Consult the main CareerGym delivery guide for the account/publication check.
