# Phase 54 — Python Runtime and Dependency Compatibility

**Date:** 2026-12-23
**Status:** **BLOCKED** (missing `pip`, `pytest`, `ruff`, `flask`, `sqlalchemy`, `alembic` in container)

## 1. Declared Python Configuration

| File | Declaration |
|---|---|
| `runtime.txt` | `python-3.14` |
| `pyproject.toml` | `requires-python = ">=3.11,<4.0"`, Ruff `target-version = "py311"`, `line-length = 120` |
| `SETUP.md` line 3 | Supports Python `>=3.11,<4.0`; CI tests `3.11`–`3.14`; production deploys `runtime.txt` (`python-3.14`) |
| `.github/workflows/main_nexhaat.yml` line 58 | `python-version: '3.14'` |
| `requirements.txt` | Runtime deps with upper bounds (Flask, Flask-Login, Flask-Babel, Flask-Migrate, Flask-SQLAlchemy, Flask-WTF, boto3, Pillow, reportlab, gunicorn, itsdangerous, requests, `psycopg[binary]`, python-dotenv, cryptography) |
| `requirements-dev.txt` | `-r requirements.txt` + `pytest>=8.0,<9.0` |

## 2. Container Verification

- **Python binary:** `Python 3.11.2`
- **`python3 -m pip`:** **NOT AVAILABLE** (`/usr/bin/python3: No module named pip`)
- **`python3 -m compileall -q app migrations tests run.py`:** **PASS** (exit `0`)
- **`python3 tests/test_apk_validator.py`:** **9 passed, 0 failed** (exit `0`)
- **Migration static AST graph:** **35** files in `migrations/versions/*.py`, **35** unique revisions, **1** head: `20261104_01`
- **`python3 -m pytest -q`:** **BLOCKED** (not installed)
- **`python3 -m ruff check .`:** **BLOCKED** (not installed)
- **`python3 -m flask --app run.py db heads`:** **BLOCKED** (not installed)
- **`python3 -m pip check`:** **BLOCKED** (`pip` not installed)

## 3. Compatibility Note

`runtime.txt` (`python-3.14`) matches `SETUP.md:3` and `main_nexhaat.yml:58` intentionally. No production dependency pins or runtime declarations were altered because an isolated Python 3.14 environment with wheel verification is not available in this container. Run full `pip install -r requirements-dev.txt`, `pip check`, `pytest`, `ruff`, and `flask db heads` in CI or an isolated venv matching Python 3.11–3.14 before release.
