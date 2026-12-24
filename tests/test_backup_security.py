"""Regression tests for SEC-006: PostgreSQL backup/restore credential hygiene."""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import quote

import pytest

from app.services import backup


PG_SECRET = "s3cr3t!P@ss%2026"
PG_URI = (
    f"postgresql+psycopg://nexhaat_app:{quote(PG_SECRET, safe='')}@db.internal.example:5433/nexhaat_prod"
    "?sslmode=verify-full&sslrootcert=/etc/ssl/certs/ca.pem&connect_timeout=10"
)


def _fake_app(uri=PG_URI):
    return SimpleNamespace(config={"SQLALCHEMY_DATABASE_URI": uri})


def test_pg_backup_excludes_password_and_url_from_argv_and_preserves_ssl(monkeypatch):
    monkeypatch.setenv("UNRELATED_SECRET", "do-not-pass")
    captured = {}

    def fake_run(cmd, env=None, capture_output=False, text=False, check=False):
        captured["cmd"] = cmd
        captured["env"] = env
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    with (
        patch.object(backup, "current_app", _fake_app()),
        patch("app.services.backup.shutil.which", return_value="/usr/bin/pg_dump"),
        patch("app.services.backup.subprocess.run", side_effect=fake_run),
    ):
        backup._pg_backup(Path("dump.sql"))

    joined_argv = " ".join(captured["cmd"])
    assert PG_SECRET not in joined_argv
    assert "postgresql" not in joined_argv
    assert "--host" in captured["cmd"] and "db.internal.example" in captured["cmd"]
    assert "--port" in captured["cmd"] and "5433" in captured["cmd"]
    assert "--username" in captured["cmd"] and "nexhaat_app" in captured["cmd"]
    assert "--dbname" in captured["cmd"] and "nexhaat_prod" in captured["cmd"]

    assert captured["env"]["PGPASSWORD"] == PG_SECRET
    assert captured["env"]["PGSSLMODE"] == "verify-full"
    assert captured["env"]["PGSSLROOTCERT"] == "/etc/ssl/certs/ca.pem"
    assert captured["env"]["PGCONNECT_TIMEOUT"] == "10"
    assert "UNRELATED_SECRET" not in captured["env"]


def test_pg_restore_excludes_password_and_url_from_argv(monkeypatch):
    captured = {}

    def fake_run(cmd, env=None, capture_output=False, text=False, check=False):
        captured["cmd"] = cmd
        captured["env"] = env
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    with (
        patch.object(backup, "current_app", _fake_app()),
        patch("app.services.backup.shutil.which", return_value="/usr/bin/psql"),
        patch("app.services.backup.subprocess.run", side_effect=fake_run),
    ):
        backup._pg_restore(Path("dump.sql"))

    joined_argv = " ".join(captured["cmd"])
    assert PG_SECRET not in joined_argv
    assert "postgresql" not in joined_argv
    assert "-v" in captured["cmd"] and "ON_ERROR_STOP=1" in captured["cmd"]
    assert captured["env"]["PGPASSWORD"] == PG_SECRET
    assert captured["env"]["PGSSLMODE"] == "verify-full"


def test_pg_failure_redacts_stderr_and_password():
    def fake_fail(cmd, env=None, capture_output=False, text=False, check=False):
        return SimpleNamespace(
            returncode=2,
            stdout="",
            stderr=f"FATAL: password authentication failed for {PG_URI}",
        )

    with (
        patch.object(backup, "current_app", _fake_app()),
        patch("app.services.backup.shutil.which", return_value="/usr/bin/pg_dump"),
        patch("app.services.backup.subprocess.run", side_effect=fake_fail),
        pytest.raises(RuntimeError) as exc_info,
    ):
        backup._pg_backup(Path("dump.sql"))

    msg = str(exc_info.value)
    assert PG_SECRET not in msg
    assert "db.internal.example" not in msg
    assert "pg_dump failed" in msg


def test_pg_parse_error_redacts_raw_uri():
    bad_uri = f"postgresql://user:{PG_SECRET}@bad:notaport/db"
    with (
        patch.object(backup, "current_app", _fake_app(bad_uri)),
        patch("app.services.backup.shutil.which", return_value="/usr/bin/pg_dump"),
        pytest.raises(RuntimeError) as exc_info,
    ):
        backup._pg_backup(Path("dump.sql"))

    assert PG_SECRET not in str(exc_info.value)
    assert "could not be parsed" in str(exc_info.value)


def test_pg_unix_socket_host_query_param_is_supported():
    uri = "postgresql+psycopg://nexhaat_app@/nexhaat_prod?host=/var/run/postgresql&sslmode=require"
    with patch.object(backup, "current_app", _fake_app(uri)):
        args, env = backup._pg_connection_args_and_env()

    assert args == [
        "--host",
        "/var/run/postgresql",
        "--username",
        "nexhaat_app",
        "--dbname",
        "nexhaat_prod",
    ]
    assert env["PGSSLMODE"] == "require"
    assert "PGPASSWORD" not in env


def test_pg_ipv6_host_and_options_are_preserved():
    uri = (
        f"postgresql+psycopg://nexhaat_app:{quote(PG_SECRET, safe='')}@[::1]:5432/nexhaat_prod"
        "?sslmode=require&options=-c%20statement_timeout%3D5000&application_name=nexhaat_backup"
    )
    with patch.object(backup, "current_app", _fake_app(uri)):
        args, env = backup._pg_connection_args_and_env()

    assert args == [
        "--host",
        "::1",
        "--port",
        "5432",
        "--username",
        "nexhaat_app",
        "--dbname",
        "nexhaat_prod",
    ]
    assert env["PGPASSWORD"] == PG_SECRET
    assert env["PGSSLMODE"] == "require"
    assert env["PGOPTIONS"] == "-c statement_timeout=5000"
    assert env["PGAPPNAME"] == "nexhaat_backup"
    assert PG_SECRET not in " ".join(args)


def test_pg_restore_failure_redacts_stderr_and_password():
    def fake_fail(cmd, env=None, capture_output=False, text=False, check=False):
        return SimpleNamespace(
            returncode=1,
            stdout="",
            stderr=f"psql: error: connection failed for {PG_URI}",
        )

    with (
        patch.object(backup, "current_app", _fake_app()),
        patch("app.services.backup.shutil.which", return_value="/usr/bin/psql"),
        patch("app.services.backup.subprocess.run", side_effect=fake_fail),
        pytest.raises(RuntimeError) as exc_info,
    ):
        backup._pg_restore(Path("dump.sql"))

    msg = str(exc_info.value)
    assert PG_SECRET not in msg
    assert "db.internal.example" not in msg
    assert "psql restore failed" in msg


def test_pg_start_oserror_redacts_uri_and_password():
    with (
        patch.object(backup, "current_app", _fake_app()),
        patch("app.services.backup.shutil.which", return_value="/usr/bin/pg_dump"),
        patch("app.services.backup.subprocess.run", side_effect=OSError(f"boom {PG_URI}")),
        pytest.raises(RuntimeError) as exc_info,
    ):
        backup._pg_backup(Path("dump.sql"))

    msg = str(exc_info.value)
    assert PG_SECRET not in msg
    assert "failed to start" in msg

    with (
        patch.object(backup, "current_app", _fake_app()),
        patch("app.services.backup.shutil.which", return_value="/usr/bin/psql"),
        patch("app.services.backup.subprocess.run", side_effect=OSError(f"boom {PG_URI}")),
        pytest.raises(RuntimeError) as exc_info_restore,
    ):
        backup._pg_restore(Path("dump.sql"))

    msg_restore = str(exc_info_restore.value)
    assert PG_SECRET not in msg_restore
    assert "failed to start" in msg_restore


def test_pg_missing_executable_raises_clear_error():
    with (
        patch.object(backup, "current_app", _fake_app()),
        patch("app.services.backup.shutil.which", return_value=None),
        pytest.raises(RuntimeError, match="pg_dump is not available"),
    ):
        backup._pg_backup(Path("dump.sql"))

    with (
        patch.object(backup, "current_app", _fake_app()),
        patch("app.services.backup.shutil.which", return_value=None),
        pytest.raises(RuntimeError, match="psql is not available"),
    ):
        backup._pg_restore(Path("dump.sql"))

