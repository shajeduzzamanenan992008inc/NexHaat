"""Database size limits plus simple, verifiable backup and restore helpers."""

import contextlib
import os
import shutil
import sqlite3
import subprocess
import tempfile
from pathlib import Path

from flask import current_app
from sqlalchemy import text
from sqlalchemy.engine import make_url

from ..extensions import db


def is_sqlite():
    return current_app.config.get("SQLALCHEMY_DATABASE_URI", "").startswith("sqlite")


def _sqlite_path():
    url = current_app.config.get("SQLALCHEMY_DATABASE_URI", "")
    if not url.startswith("sqlite") or "///" not in url:
        return None
    return Path(url.split("///", 1)[1])


def database_ceiling_bytes():
    return int(current_app.config.get("MAX_DATABASE_BYTES", 400 * 1024 * 1024))


def database_size_bytes():
    path = _sqlite_path()
    if path is not None:
        return path.stat().st_size if path.exists() else 0
    size = db.session.scalar(text("SELECT pg_database_size(current_database())"))
    return int(size or 0)


def assert_within_ceiling():
    """Raise when the database has grown past the configured ceiling."""
    size = database_size_bytes()
    ceiling = database_ceiling_bytes()
    if size > ceiling:
        raise RuntimeError(f"Database size {size} bytes exceeds the ceiling of {ceiling} bytes.")
    return size


def _verify_sqlite_file(path):
    path = Path(path)
    if not path.is_file() or path.stat().st_size == 0:
        raise RuntimeError("Backup file is missing or empty.")
    try:
        connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            integrity = connection.execute("PRAGMA integrity_check").fetchone()
            if not integrity or integrity[0] != "ok":
                raise RuntimeError("Backup failed the SQLite integrity check.")
            tables = {
                row[0]
                for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
            }
            if "users" not in tables:
                raise RuntimeError("Backup does not contain the expected application tables.")
        finally:
            connection.close()
    except sqlite3.DatabaseError as error:
        raise RuntimeError("Backup is not a readable SQLite database.") from error


def backup_database(destination):
    """Write a consistent backup and verify it before returning its path."""
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if is_sqlite():
        source = _sqlite_path()
        if source is None or not source.exists():
            raise RuntimeError("The SQLite database file does not exist yet.")
        target = sqlite3.connect(str(destination))
        try:
            source_connection = sqlite3.connect(str(source))
            try:
                source_connection.backup(target)
            finally:
                source_connection.close()
        finally:
            target.close()
        _verify_sqlite_file(destination)
    else:
        _pg_backup(destination)
    return destination


def restore_database(source):
    """Restore a verified backup over the live database."""
    source = Path(source)
    if not source.is_file():
        raise FileNotFoundError(f"Backup file not found: {source}")
    if is_sqlite():
        _verify_sqlite_file(source)
        target = _sqlite_path()
        if target is None:
            raise RuntimeError("SQLite restore target is not configured.")
        if source.resolve() == target.resolve():
            raise RuntimeError("The backup source must be different from the active database file.")
        db.session.remove()
        db.engine.dispose()
        source_connection = sqlite3.connect(f"file:{source}?mode=ro", uri=True)
        target_connection = sqlite3.connect(str(target))
        try:
            source_connection.backup(target_connection)
        finally:
            target_connection.close()
            source_connection.close()
        _verify_sqlite_file(target)
    else:
        _pg_restore(source)
    return source


def _pg_connection_args_and_env():
    """Parse PostgreSQL URI into password-free CLI flags and a restricted env dict.

    Keeps passwords out of argv (process listings / /proc/<pid>/cmdline) and avoids
    exposing raw connection URLs in error messages while preserving TLS/SSL settings.
    """
    raw_url = current_app.config.get("SQLALCHEMY_DATABASE_URI", "")
    if not raw_url or not isinstance(raw_url, str):
        raise RuntimeError("PostgreSQL database URI is not configured.")

    try:
        parsed = make_url(raw_url)
    except Exception:
        raise RuntimeError("PostgreSQL database URI could not be parsed.") from None

    if not (parsed.drivername or "").startswith("postgres"):
        raise RuntimeError("Configured database URI is not a PostgreSQL URI.")

    args = []
    query = dict(parsed.query or {})

    host = parsed.host or query.get("host")
    if isinstance(host, (list, tuple)):
        host = host[0] if host else None
    if host:
        args.extend(["--host", str(host)])

    if parsed.port is not None:
        args.extend(["--port", str(parsed.port)])

    if parsed.username:
        args.extend(["--username", str(parsed.username)])

    if parsed.database:
        args.extend(["--dbname", str(parsed.database)])

    # Minimal environment for pg_dump / psql; never pass unrelated app secrets.
    env = {}
    for key in ("PATH", "HOME", "TMPDIR", "TEMP", "TMP", "LANG", "LC_ALL", "SYSTEMROOT", "WINDIR"):
        if key in os.environ:
            env[key] = os.environ[key]

    if parsed.password is not None:
        env["PGPASSWORD"] = str(parsed.password)

    query_to_env = {
        "sslmode": "PGSSLMODE",
        "sslrootcert": "PGSSLROOTCERT",
        "sslcert": "PGSSLCERT",
        "sslkey": "PGSSLKEY",
        "sslcrl": "PGSSLCRL",
        "connect_timeout": "PGCONNECT_TIMEOUT",
        "options": "PGOPTIONS",
        "application_name": "PGAPPNAME",
    }
    for param, env_key in query_to_env.items():
        value = query.get(param)
        if isinstance(value, (list, tuple)):
            value = value[0] if value else None
        if value is not None and str(value) != "":
            env[env_key] = str(value)

    return args, env


def _unlink_quietly(path):
    with contextlib.suppress(OSError):
        Path(path).unlink(missing_ok=True)


def _pg_backup(destination):
    executable = shutil.which("pg_dump")
    if not executable:
        raise RuntimeError("pg_dump is not available in this runtime for PostgreSQL backups.")
    conn_args, env = _pg_connection_args_and_env()
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{destination.name}.",
        suffix=".tmp",
        dir=str(destination.parent),
    )
    os.close(fd)
    tmp_path = Path(tmp_name)
    replaced = False
    try:
        result = subprocess.run(
            [executable, "--no-owner", "--file", str(tmp_path), *conn_args],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            raise RuntimeError("pg_dump failed; the backup was not written.")
        if not tmp_path.is_file() or tmp_path.stat().st_size == 0:
            raise RuntimeError("pg_dump produced an empty backup; the backup was not replaced.")
        os.replace(tmp_path, destination)
        replaced = True
    except OSError:
        raise RuntimeError("pg_dump failed to start; the backup was not written.") from None
    finally:
        if not replaced:
            _unlink_quietly(tmp_path)


def _pg_restore(source):
    executable = shutil.which("psql")
    if not executable:
        raise RuntimeError("psql is not available in this runtime for PostgreSQL restores.")
    conn_args, env = _pg_connection_args_and_env()
    try:
        result = subprocess.run(
            [executable, "-v", "ON_ERROR_STOP=1", "-f", str(source), *conn_args],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        raise RuntimeError("psql restore failed to start; review the server logs and retry.") from None
    if result.returncode != 0:
        raise RuntimeError("psql restore failed; review the server logs and retry.")
