"""Regression tests for scripts/validate_repository_structure.py lockfile handling."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import validate_repository_structure as validator  # noqa: E402


def _write_minimal_npm_pair(root: Path) -> None:
    (root / "package.json").write_text(
        json.dumps({"name": "fixture", "version": "1.0.0", "dependencies": {}}),
        encoding="utf-8",
    )
    (root / "package-lock.json").write_text(
        json.dumps(
            {
                "name": "fixture",
                "version": "1.0.0",
                "lockfileVersion": 3,
                "packages": {"": {"name": "fixture", "version": "1.0.0", "dependencies": {}}},
            }
        ),
        encoding="utf-8",
    )


def _init_git_repo(root: Path) -> None:
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.invalid"], cwd=root, check=True)
    subprocess.run(["git", "config", "user.name", "NexHaat Test"], cwd=root, check=True)


class ValidateRepositoryStructureLockfileTests(unittest.TestCase):
    def _run_lock_check(self, root: Path) -> tuple[list[str], tuple[int, int, int, int]]:
        failures: list[str] = []
        with (
            mock.patch.object(validator, "ROOT", root),
            mock.patch.object(validator, "NODE_MANIFEST", root / "package.json"),
            mock.patch.object(validator, "NODE_LOCKFILE", root / "package-lock.json"),
        ):
            counts = validator.validate_node_dependency_lock(failures)
        return failures, counts

    def test_untracked_gitignored_bun_lock_is_allowed_in_git_repo(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_minimal_npm_pair(root)
            (root / ".gitignore").write_text("bun.lock\n", encoding="utf-8")
            (root / "bun.lock").write_text("{}\n", encoding="utf-8")
            _init_git_repo(root)

            failures, counts = self._run_lock_check(root)

        self.assertEqual(failures, [])
        self.assertEqual(counts[3], 1)

    def test_tracked_bun_lock_still_fails_even_when_gitignored(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_minimal_npm_pair(root)
            (root / ".gitignore").write_text("bun.lock\n", encoding="utf-8")
            (root / "bun.lock").write_text("{}\n", encoding="utf-8")
            _init_git_repo(root)
            subprocess.run(["git", "add", "-f", "bun.lock"], cwd=root, check=True)

            failures, counts = self._run_lock_check(root)

        self.assertEqual(counts[3], 0)
        self.assertEqual(len(failures), 1)
        self.assertIn("bun.lock", failures[0])
        self.assertIn("tracked in git", failures[0])

    def test_unignored_competing_lockfile_still_fails_in_git_repo(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_minimal_npm_pair(root)
            (root / ".gitignore").write_text("bun.lock\n", encoding="utf-8")
            (root / "yarn.lock").write_text("# yarn\n", encoding="utf-8")
            _init_git_repo(root)

            failures, counts = self._run_lock_check(root)

        self.assertEqual(counts[3], 0)
        self.assertEqual(len(failures), 1)
        self.assertIn("yarn.lock", failures[0])
        self.assertIn("not ignored by git", failures[0])

    def test_without_git_literally_ignored_bun_lock_passes_with_unverified_note(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_minimal_npm_pair(root)
            (root / ".gitignore").write_text("bun.lock\n", encoding="utf-8")
            (root / "bun.lock").write_text("{}\n", encoding="utf-8")

            failures, counts = self._run_lock_check(root)

        self.assertEqual(failures, [])
        self.assertEqual(counts[3], 1)

    def test_without_git_negated_or_unlisted_lockfile_still_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_minimal_npm_pair(root)
            (root / ".gitignore").write_text("bun.lock\n!bun.lock\n", encoding="utf-8")
            (root / "bun.lock").write_text("{}\n", encoding="utf-8")
            (root / "pnpm-lock.yaml").write_text("lockfileVersion: 9\n", encoding="utf-8")

            failures, counts = self._run_lock_check(root)

        self.assertEqual(counts[3], 0)
        self.assertEqual(len(failures), 2)
        self.assertTrue(any("bun.lock" in msg for msg in failures))
        self.assertTrue(any("pnpm-lock.yaml" in msg for msg in failures))


if __name__ == "__main__":
    unittest.main()
