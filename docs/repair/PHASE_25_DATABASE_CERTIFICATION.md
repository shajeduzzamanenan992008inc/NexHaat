# NexHaat Phase 25 — Database Certification Report

## Migration Graph Inspection (Static AST — Verified Current Run)
- **Migration Files:** `35` under `migrations/versions/`
- **Unique Revisions:** `35`
- **Alembic Heads:** `['20261104_01']` (single linear head — **PASS** statically)
- **Runtime `flask --app run.py db heads` / PostgreSQL Migration Run:** **BLOCKED** (`flask`, `pytest`, PostgreSQL unavailable in container).

## Schema & Migration Policy Compliance
- **Phase 19 Support Tickets API:** Reuses existing `SupportConversation` and `SupportMessage` models — **0 new migrations created**.
- **Destructive Operations:** None executed. No applied migration was modified.
- **Database TLS Enforcement:** `app/config.py:80-95` enforces `sslmode=require` (preserving stronger `verify-ca`/`verify-full`) for PostgreSQL in production.
- **Connection Pooling:** `app/config.py:135-139` enables `pool_pre_ping=True`, `pool_recycle=1800`, `pool_size=5`, `max_overflow=10` for PostgreSQL; `timeout=30` for SQLite.

## Known Database & Migration Findings (Approval Required)
| ID | Severity | File | Detail | Action |
| --- | --- | --- | --- | --- |
| `DB-001` | P1 | `migrations/versions/20261031_01_banners.py:142-175,191-220` | Duplicate function `_check_column_type_legacy_sqlite`; line `191` shadows line `142` and drops `BOOL`/`TIMESTAMP` checks (likely Ruff `F811`). | **NOT EDITED** — requires explicit owner approval & deployment history check. |
| `DB-002` | P2 | `migrations/versions/20261031_01_banners.py` | Docstring says `Revises: 20261012_03` while `down_revision = "20261012_04"`. | **NOT EDITED** — requires explicit owner approval. |
| `DB-003` | Operational | PostgreSQL runtime | Upgrade/downgrade testing, locking risk analysis, and `pg_dump`/`psql` round-trip not executed in container. | **BLOCKED** — run against staging PostgreSQL before release. |

## Backup & Size Guardrails
- `app/services/backup.py` implements SQLite integrity checking (`PRAGMA integrity_check`), table presence verification (`users`), `MAX_DATABASE_BYTES` ceiling (`400 MB` default), and PostgreSQL `pg_dump`/`psql` wrappers.
- Recommendation (`SEC-006`): pass PostgreSQL credentials via `PGPASSWORD` env or `.pgpass` rather than CLI URL arguments.
