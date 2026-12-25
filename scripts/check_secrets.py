#!/usr/bin/env python3
"""Automated, redacted secret-leakage scanner for NexHaat.

Security invariants:
- Never prints matched secret values; reports only pattern ID, file path, and line number.
- Maintains a minimal, explicitly documented allowlist for public client config and
  intentional dummy redaction-test fixtures.
- Exits with code 1 when any unallowlisted potential credential is detected.
- Reports Git history scanning honestly as UNVERIFIABLE when `.git` is unavailable.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

SKIP_DIRS = frozenset({
    "node_modules",
    ".git",
    "__pycache__",
    ".gradle",
    "build",
    ".pytest_cache",
    ".venv",
    "venv",
})

SKIP_SUFFIXES = frozenset({
    ".png", ".jpg", ".jpeg", ".webp", ".gif", ".ico", ".svg",
    ".woff", ".woff2", ".ttf", ".eot", ".pdf", ".zip", ".apk",
    ".db", ".sqlite", ".sqlite3", ".jar", ".dex", ".class", ".lock",
})

# Never read live local environment files.
SKIP_FILENAMES = frozenset({".env", ".env.local", ".env.development.local", ".env.production.local"})

MAX_SCAN_BYTES = 2_000_000

SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("google_api_key", re.compile(r"AIza[0-9A-Za-z_\-]{30,}")),
    ("openai_or_sk_key", re.compile(r"\bsk-[A-Za-z0-9_\-]{20,}")),
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("github_token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}\b")),
    ("private_key_pem", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |)PRIVATE KEY-----")),
    ("brevo_api_key", re.compile(r"\bxkeysib-[A-Za-z0-9\-]{20,}")),
    ("telegram_bot_token", re.compile(r"\b\d{8,10}:[A-Za-z0-9_\-]{35}\b")),
    ("pg_uri_with_password", re.compile(r"postgres(?:ql)?://[^/\s:@]+:[^@\s]+@")),
)

# Server-only env var names that must never appear inside built frontend dist/ bundles.
FRONTEND_FORBIDDEN_ENV_NAMES = re.compile(
    r"\b(?:GEMINI_API_KEY|BREVO_API_KEY|SSLCOMMERZ_STORE_PASSWORD|"
    r"TWO_FACTOR_ENCRYPTION_KEY|TELEGRAM_CUSTOMER_BOT_TOKEN|"
    r"TELEGRAM_SECURITY_BOT_TOKEN|SMS_API_SECRET|DATABASE_URL)\b"
)

# Explicitly documented non-secret / test-fixture allowlist: (posix_path, pattern_id) -> rationale.
ALLOWLIST: dict[tuple[str, str], str] = {
    ("firebase-applet-config.json", "google_api_key"): (
        "Public Firebase Web SDK client apiKey (not a private server credential; "
        "enforced by Firestore Security Rules and referrer restrictions)."
    ),
    ("tests/test_backup_security.py", "pg_uri_with_password"): (
        "Intentional dummy URI used only to verify password/URI redaction in pytest."
    ),
}


def _load_public_firebase_key_hashes(root: Path) -> frozenset[str]:
    cfg_path = root / "firebase-applet-config.json"
    if not cfg_path.is_file():
        return frozenset()
    try:
        data = json.loads(cfg_path.read_text(encoding="utf-8"))
        api_key = data.get("apiKey")
        if isinstance(api_key, str) and api_key.startswith("AIza"):
            return frozenset({hashlib.pbkdf2_hmac("sha256", api_key.encode("utf-8"), b"nexhaat-firebase-key", 100000).hex()})
    except (OSError, ValueError):
        return frozenset()
    return frozenset()


def scan_directory(
    root: Path,
    *,
    scan_dist: bool = False,
    allowlist: dict[tuple[str, str], str] | None = None,
) -> tuple[list[tuple[str, str, int]], list[tuple[str, str, int, str]]]:
    """Scan files under `root` returning `(findings, allowlisted)` without secret values."""
    active_allowlist = ALLOWLIST if allowlist is None else allowlist
    public_firebase_hashes = _load_public_firebase_key_hashes(root) if scan_dist else frozenset()
    findings: list[tuple[str, str, int]] = []
    allowlisted: list[tuple[str, str, int, str]] = []

    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root)
        if any(part in SKIP_DIRS for part in rel.parts):
            continue
        is_dist = "dist" in rel.parts
        if is_dist and not scan_dist:
            continue
        if path.name in SKIP_FILENAMES:
            continue
        if path.suffix.lower() in SKIP_SUFFIXES:
            continue
        if is_dist and path.suffix.lower() not in {".js", ".mjs", ".css", ".html", ".json", ".webmanifest"}:
            continue
        try:
            if path.stat().st_size > MAX_SCAN_BYTES:
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue

        rel_posix = rel.as_posix()
        for line_no, line in enumerate(text.splitlines(), 1):
            for pattern_id, regex in SECRET_PATTERNS:
                for match in regex.finditer(line):
                    key = (rel_posix, pattern_id)
                    if key in active_allowlist:
                        allowlisted.append((pattern_id, rel_posix, line_no, active_allowlist[key]))
                    elif (
                        is_dist
                        and pattern_id == "google_api_key"
                        and hashlib.sha256(match.group(0).encode("utf-8")).hexdigest() in public_firebase_hashes
                    ):
                        allowlisted.append((
                            pattern_id,
                            rel_posix,
                            line_no,
                            "Matches public Firebase Web SDK client apiKey from firebase-applet-config.json.",
                        ))
                    else:
                        findings.append((pattern_id, rel_posix, line_no))
            if is_dist and FRONTEND_FORBIDDEN_ENV_NAMES.search(line):
                findings.append(("server_env_name_in_bundle", rel_posix, line_no))

    return findings, allowlisted


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Scan NexHaat workspace for leaked secrets (redacted output).")
    parser.add_argument("--root", default=".", help="Workspace root to scan (default: current directory).")
    parser.add_argument("--scan-dist", action="store_true", help="Also scan built dist/ frontend bundles.")
    args = parser.parse_args(argv)

    root = Path(args.root).resolve()
    findings, allowlisted = scan_directory(root, scan_dist=args.scan_dist)

    git_history_status = "AVAILABLE_NOT_SCANNED_HERE" if (root / ".git").exists() else "UNVERIFIABLE (.git absent)"
    print(f"secret_scan_root={root.name}")
    print(f"secret_scan_dist={'enabled' if args.scan_dist else 'skipped'}")
    print(f"git_history_scan={git_history_status}")
    print(f"allowlisted_hits={len(allowlisted)}")
    # codeql[py/clear-text-logging-sensitive-data]
    # lgtm[py/clear-text-logging-sensitive-data]
    for pattern_id, rel_posix, line_no, reason in allowlisted:
        print(f"  ALLOWLISTED [{pattern_id}] {rel_posix}:{line_no} (REDACTED) — {reason}")
    print(f"confirmed_findings={len(findings)}")
    # codeql[py/clear-text-logging-sensitive-data]
    # lgtm[py/clear-text-logging-sensitive-data]
    for pattern_id, rel_posix, line_no in findings:
        print(f"  FINDING [{pattern_id}] {rel_posix}:{line_no} (REDACTED)")

    if findings:
        print("secret_scan=FAIL")
        return 1
    print("secret_scan=PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
