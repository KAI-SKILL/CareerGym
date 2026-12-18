# Delivery acceptance — run on the exact revision you intend to publish

## Repository contents

- [ ] README explains the business problem, setup, routes, error behavior and limits in English.
- [ ] All required source, tests, pinned requirements, synthetic examples and the authorship statement are included.
- [ ] .venv, runtime databases, .env, logs, browser data, credentials and absolute personal paths are excluded.
- [ ] Guided baseline and personal changes are separate commits. docs/contribution.md lists actual personal decisions; unknown items stay unclaimed.

## Reproduction

- [ ] In a newly extracted/cloned writable directory, create a fresh Python3.11+ venv and install requirements.txt.
- [ ] Run python -m pip check, then python -m unittest discover -s tests -v. Record exit status, actual test count, Python/platform and commit.
- [ ] Run python tools/smoke.py --output evidence/http-smoke.json. All ten checks must pass through actual HTTP and a process restart.
- [ ] Start the API manually, create a synthetic ticket and inspect its OpenAPI page and audit trail. A screenshot alone does not replace the requests and results.

## Behavioral evidence

| Scenario | Required observation |
|---|---|
| bool/float/string affected input | 422; no ticket created |
| outage inside approved maintenance | urgent/downtime |
| repeat create, same key and normalized request | 200 original creation snapshot; one ticket and one create audit |
| same key, different request | 409; original state unchanged |
| current expected_version | next version, recomputed priority, one before/after audit |
| stale expected_version | 409; newer version and audit unchanged |
| audit failure halfway through create | no ticket, no replay receipt, no audit |
| two local threads racing one key/version | one create/one replay or one update/one conflict; separate connections |
| restart same database | current record and original idempotency receipt both retained |

## Handoff

- [ ] Record the tested commit, environment, commands, observed output and limitations in your delivery notes. Keep raw generated reports locally; publish only reviewed evidence without private paths or data.
- [ ] Explain why creation replay can return version1 while GET returns version2; why the three writes share one transaction; why status differs from service_state.
- [ ] Complete the independent merge requirement, its new failure tests and the personal contribution record before claiming an independently extended portfolio project.
- [ ] Use actual CI run links after upload. A YAML file alone is not proof that remote CI ran.
- [ ] Do not claim production users, throughput, uptime, employer work, authentication, PostgreSQL or Windows validation that was not performed.

The source and project checkers cannot certify understanding or personal authorship. A clean local run is one evidence type, not the entire delivery standard.
