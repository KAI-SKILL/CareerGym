# Implementation references

Retrieved 2026-11-16. These references informed the technical choices; they do not validate this project's learning outcomes or employability.

- Python3.11 sqlite3: https://docs.python.org/3.11/library/sqlite3.html — parameter binding, connection transactions and rollback. This project uses isolation_level=None and explicit BEGIN IMMEDIATE for compatibility across3.11+; the newer autocommit argument is not required.
- FastAPI testing: https://fastapi.tiangolo.com/tutorial/testing/ — in-process TestClient requests. This is distinct from the actual TCP/process smoke test.
- FastAPI lifespan: https://fastapi.tiangolo.com/advanced/events/ — initialize the local database during application lifespan; tests enter the client context.
- Pydantic strict mode: https://docs.pydantic.dev/latest/concepts/strict_mode/ — boundary validation with strict=True; no numeric/string/bool coercion in request models.

The business policy, synthetic examples and acceptance criteria were authored for this course. No third-party application's source was copied into the project.

## GitHub Actions

- https://github.com/actions/checkout — official checkout action; workflow uses v7.
- https://github.com/actions/setup-python — official Python setup action; workflow uses v7.

The supplied workflow targets Ubuntu and Windows with Python 3.11/3.12. Its presence does not prove a remote run passed. Keep the actual run URL after pushing.
