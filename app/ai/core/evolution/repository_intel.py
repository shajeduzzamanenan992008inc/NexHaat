"""core/evolution/repository_intel.py — static repository analysis.

WHAT IT DOES
    Reads an *already local* copy of a candidate repository and reports its shape
    without ever executing it: languages, entry points, dependency manifests,
    license identity, test/CI presence, and AST-level risk patterns.

WHAT IT DOES NOT DO
    No import, no subprocess, no ``pip install``, no network. Nothing in this
    module can run candidate code; the lab is the only place that executes
    anything, and only after the caller asked for it.

BOUNDS
    4000 files, 8 MB of text, 256 KB per file. Symlinks are never followed.
"""

from __future__ import annotations

import ast
import json
import os
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

MAX_FILES = 4000
MAX_TOTAL_BYTES = 8 * 1024 * 1024
MAX_FILE_BYTES = 256 * 1024
MAX_AST_FILES = 200

SKIP_DIRS = {
    ".git", ".hg", ".svn", "node_modules", "__pycache__", ".venv", "venv", "env",
    "dist", "build", ".mypy_cache", ".pytest_cache", ".tox", "site-packages",
    ".idea", ".vscode", "coverage", ".next", "target",
}

LANGUAGE_BY_SUFFIX = {
    ".py": "Python", ".js": "JavaScript", ".mjs": "JavaScript", ".ts": "TypeScript",
    ".tsx": "TypeScript", ".jsx": "JavaScript", ".go": "Go", ".rs": "Rust",
    ".java": "Java", ".kt": "Kotlin", ".cs": "C#", ".cpp": "C++", ".cc": "C++",
    ".c": "C", ".h": "C/C++ Header", ".rb": "Ruby", ".php": "PHP", ".swift": "Swift",
    ".dart": "Dart", ".sh": "Shell", ".ps1": "PowerShell", ".lua": "Lua",
    ".rs": "Rust", ".html": "HTML", ".css": "CSS", ".vue": "Vue",
}

LICENSE_FILES = ("LICENSE", "LICENSE.md", "LICENSE.txt", "COPYING", "COPYING.md", "LICENCE")
DECLARATION_FILES = (
    "requirements.txt", "pyproject.toml", "setup.py", "package.json",
    "Cargo.toml", "go.mod", "pom.xml", "build.gradle", "Gemfile",
)

# Ordered most-specific first so AGPL is not detected as GPL.
_LICENSE_SIGNATURES: Sequence[Tuple[str, Tuple[str, ...]]] = (
    ("AGPL-3.0", ("gnu affero general public license", "agpl")),
    ("LGPL-3.0", ("gnu lesser general public license", "lgpl")),
    ("GPL-3.0", ("gnu general public license", "gpl-3")),
    ("GPL-2.0", ("gnu general public license", "gpl-2")),
    ("Apache-2.0", ("apache license", "version 2.0")),
    ("MPL-2.0", ("mozilla public license",)),
    ("BSD-3-Clause", ("redistribution and use in source and binary forms", "neither the name")),
    ("BSD-2-Clause", ("redistribution and use in source and binary forms",)),
    ("MIT", ("permission is hereby granted, free of charge",)),
    ("ISC", ("permission to use, copy, modify, and/or distribute",)),
    ("Unlicense", ("this is free and unencumbered software released into the public domain",)),
)

_SECRET_FILE_NAMES = (".env", "id_rsa", "id_ed25519", "credentials.json", ".npmrc", ".pypirc")
_SECRET_HEADERS = ("-----BEGIN RSA PRIVATE KEY-----", "-----BEGIN OPENSSH PRIVATE KEY-----", "-----BEGIN PRIVATE KEY-----")


@dataclass
class RepositoryReport:
    root: str
    files_scanned: int = 0
    total_bytes: int = 0
    languages: Dict[str, int] = field(default_factory=dict)
    entry_points: List[str] = field(default_factory=list)
    dependency_files: List[str] = field(default_factory=list)
    dependencies: Dict[str, List[str]] = field(default_factory=dict)
    license_spdx: str = "unknown"
    license_confidence: float = 0.0
    has_tests: bool = False
    has_ci: bool = False
    suspicious: List[Dict[str, str]] = field(default_factory=list)
    secret_risks: List[str] = field(default_factory=list)
    skipped: Dict[str, int] = field(default_factory=dict)
    truncated: bool = False
    notes: List[str] = field(default_factory=list)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "root": self.root,
            "files_scanned": self.files_scanned,
            "total_bytes": self.total_bytes,
            "languages": dict(sorted(self.languages.items(), key=lambda i: -i[1])),
            "entry_points": list(self.entry_points[:20]),
            "dependency_files": list(self.dependency_files),
            "dependencies": {k: v[:40] for k, v in self.dependencies.items()},
            "license_spdx": self.license_spdx,
            "license_confidence": round(self.license_confidence, 2),
            "has_tests": self.has_tests,
            "has_ci": self.has_ci,
            "suspicious": list(self.suspicious[:25]),
            "secret_risks": list(self.secret_risks[:10]),
            "skipped": dict(self.skipped),
            "truncated": self.truncated,
            "notes": list(self.notes),
        }


class RepositoryAnalyzer:
    """Bounded, read-only static analysis of a local repository tree."""

    def analyze_local(self, root: Path | str) -> RepositoryReport:
        base = Path(root)
        report = RepositoryReport(root=str(base))
        if not base.is_dir():
            report.notes.append("Path is not a directory.")
            return report

        ast_budget = MAX_AST_FILES
        for current, dirs, files in os.walk(base, followlinks=False):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".git")]
            for filename in files:
                path = Path(current) / filename
                if path.is_symlink():
                    report.skipped["symlink"] = report.skipped.get("symlink", 0) + 1
                    continue
                if report.files_scanned >= MAX_FILES or report.total_bytes >= MAX_TOTAL_BYTES:
                    report.truncated = True
                    break
                try:
                    size = path.stat().st_size
                except OSError:
                    report.skipped["unreadable"] = report.skipped.get("unreadable", 0) + 1
                    continue
                report.files_scanned += 1
                report.total_bytes += size
                lower = filename.lower()
                suffix = path.suffix.lower()
                if suffix in LANGUAGE_BY_SUFFIX:
                    language = LANGUAGE_BY_SUFFIX[suffix]
                    report.languages[language] = report.languages.get(language, 0) + 1

                if lower in DECLARATION_FILES:
                    report.dependency_files.append(str(path.relative_to(base)))
                    self._read_dependencies(path, filename, report)

                if lower in {"main.py", "app.py", "index.js", "main.go", "main.rs", "__main__.py"}:
                    report.entry_points.append(str(path.relative_to(base)))

                if "/tests/" in path.as_posix() or "/test/" in path.as_posix() \
                        or lower.startswith("test_") or lower.endswith("_test.py"):
                    report.has_tests = True
                if ".github/workflows" in path.as_posix() or lower in {".gitlab-ci.yml", "azure-pipelines.yml"}:
                    report.has_ci = True
                if lower in _SECRET_FILE_NAMES:
                    report.secret_risks.append(str(path.relative_to(base)))

                if size <= MAX_FILE_BYTES and suffix == ".py" and ast_budget > 0:
                    ast_budget -= 1
                    self._scan_python(path, base, report)
                elif size <= MAX_FILE_BYTES and lower.startswith(("license", "copying", "licence")):
                    self._detect_license(path, report)
            if report.truncated and (
                report.files_scanned >= MAX_FILES or report.total_bytes >= MAX_TOTAL_BYTES
            ):
                break

        if report.license_spdx == "unknown":
            # A LICENSE file may have been larger than the read budget or named
            # differently; say so rather than asserting "no license".
            if any(p.name.lower().startswith(("license", "copying", "licence")) for p in base.iterdir() if p.is_file()):
                report.notes.append("License file present but not confidently identified.")
        return report

    def _detect_license(self, path: Path, report: RepositoryReport) -> None:
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")[:12000].lower()
        except OSError:
            return
        for spdx, needles in _LICENSE_SIGNATURES:
            if all(needle in text for needle in needles):
                report.license_spdx = spdx
                report.license_confidence = 0.9
                return

    def _read_dependencies(self, path: Path, filename: str, report: RepositoryReport) -> None:
        try:
            raw = path.read_text(encoding="utf-8", errors="ignore")[:MAX_FILE_BYTES]
        except OSError:
            return
        names: List[str] = []
        try:
            if filename == "requirements.txt":
                for line in raw.splitlines():
                    line = line.strip()
                    if not line or line.startswith("#") or line.startswith("-"):
                        continue
                    match = re.match(r"([A-Za-z0-9_.\-]+)", line)
                    if match:
                        names.append(match.group(1))
            elif filename == "package.json":
                data = json.loads(raw)
                for section in ("dependencies", "devDependencies", "peerDependencies"):
                    names.extend((data.get(section) or {}).keys())
            elif filename == "pyproject.toml":
                try:
                    import tomllib

                    data = tomllib.loads(raw)
                    project = data.get("project") or {}
                    names.extend(
                        re.split(r"[<>=!~\[ ]", dep)[0]
                        for dep in (project.get("dependencies") or [])
                        if isinstance(dep, str)
                    )
                except Exception:
                    names.extend(re.findall(r"^\s*\"?([A-Za-z0-9_.\-]+)\s*[<>=~!]", raw, re.M))
            elif filename == "go.mod":
                names.extend(re.findall(r"^\s*require\s+([^\s]+)", raw, re.M))
                names.extend(re.findall(r"^\s+([a-z0-9.\-]+\.[a-z]{2,}/[^\s]+)\s+v", raw, re.M))
            elif filename == "Cargo.toml":
                names.extend(re.findall(r"^\s*([A-Za-z0-9_\-]+)\s*=", raw, re.M))
            elif filename == "setup.py":
                names.extend(re.findall(r"['\"]([A-Za-z0-9_.\-]+)['\"]", raw))
        except (ValueError, OSError):
            report.notes.append(f"Could not parse {filename}.")
            return
        cleaned = sorted({name for name in names if name and len(name) < 80})
        if cleaned:
            report.dependencies[filename] = cleaned

    def _scan_python(self, path: Path, base: Path, report: RepositoryReport) -> None:
        try:
            source = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            return
        rel = str(path.relative_to(base))
        try:
            tree = ast.parse(source)
        except SyntaxError:
            return
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                name = self._call_name(node.func)
                if name in {"eval", "exec", "compile", "os.system", "os.popen"}:
                    report.suspicious.append({"file": rel, "pattern": name})
                elif name.startswith("subprocess.") or name in {"Popen", "run", "call"}:
                    for keyword in node.keywords:
                        if keyword.arg == "shell" and isinstance(keyword.value, ast.Constant) \
                                and keyword.value.value is True:
                            report.suspicious.append({"file": rel, "pattern": "subprocess(shell=True)"})
                elif name.endswith(".get") and "requests" in name:
                    for keyword in node.keywords:
                        if keyword.arg == "verify" and isinstance(keyword.value, ast.Constant) \
                                and keyword.value.value is False:
                            report.suspicious.append({"file": rel, "pattern": "TLS verification disabled"})
                elif name == "urlopen":
                    report.suspicious.append({"file": rel, "pattern": "urllib.urlopen"})
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name in {"pickle", "marshal"}:
                        report.suspicious.append({"file": rel, "pattern": f"import {alias.name}"})
        try:
            head = source[:4096]
            if any(header in head for header in _SECRET_HEADERS):
                report.secret_risks.append(rel)
        except Exception:
            pass

    @staticmethod
    def _call_name(node: ast.AST) -> str:
        if isinstance(node, ast.Name):
            return node.id
        if isinstance(node, ast.Attribute):
            parts: List[str] = [node.attr]
            current = node.value
            while isinstance(current, ast.Attribute):
                parts.append(current.attr)
                current = current.value
            if isinstance(current, ast.Name):
                parts.append(current.id)
            return ".".join(reversed(parts))
        return ""

    def assess_metadata_from_report(self, report: RepositoryReport) -> Dict[str, Any]:
        """Maintenance signals derived from local analysis instead of API metadata."""
        activity = 0.5
        if report.has_tests:
            activity += 0.2
        if report.has_ci:
            activity += 0.15
        if report.dependency_files:
            activity += 0.05
        if report.truncated:
            activity -= 0.1
        if report.files_scanned == 0:
            activity = 0.2
        flags: List[str] = []
        if report.license_spdx.lower() in {"gpl-2.0", "gpl-3.0", "agpl-3.0", "lgpl-3.0"}:
            flags.append("copyleft")
        if report.suspicious:
            flags.append("risky-patterns")
        if report.secret_risks:
            flags.append("possible-secrets")
        return {
            "activity_score": round(max(0.0, min(1.0, activity)), 2),
            "flags": flags,
            "analyzed": True,
        }

    def assess_metadata(self, hit: Any, *, now: Optional[float] = None) -> Dict[str, Any]:
        """Maintenance/compatibility signals from research metadata only."""
        current = now or time.time()
        stars = int(getattr(hit, "stars", 0) or 0)
        archived = bool(getattr(hit, "archived", False))
        updated = str(getattr(hit, "updated_at", "") or "")
        age_days: Optional[float] = None
        parsed = None
        if updated:
            try:
                parsed = datetime.fromisoformat(updated.replace("Z", "+00:00"))
            except ValueError:
                parsed = None
        if parsed is not None:
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            age_days = max(0.0, (datetime.now(timezone.utc) - parsed).total_seconds() / 86400)

        flags: List[str] = []
        if archived:
            flags.append("archived")
        if age_days is not None and age_days > 730:
            flags.append("stale")
        if stars < 50:
            flags.append("low-adoption")
        activity = 1.0 if stars >= 5000 else 0.8 if stars >= 500 else 0.6 if stars >= 50 else 0.35
        if not updated:
            activity -= 0.15
        if age_days is not None:
            if age_days <= 90:
                activity = min(1.0, activity + 0.2)
            elif age_days > 730:
                activity = max(0.05, activity - 0.4)
        return {
            "stars": stars,
            "archived": archived,
            "last_update": updated,
            "age_days": None if age_days is None else round(age_days, 1),
            "activity_score": round(max(0.0, min(1.0, activity)), 2),
            "flags": flags,
        }
