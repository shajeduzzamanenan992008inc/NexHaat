"""Unit tests for scripts/check_secrets.py (stdlib unittest, safe synthetic fixtures)."""

from __future__ import annotations

import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from scripts import check_secrets


class TestCheckSecrets(unittest.TestCase):
    def test_clean_directory_passes(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "app.py").write_text("SECRET = os.getenv('SECRET_KEY')\n", encoding="utf-8")
            findings, allowlisted = check_secrets.scan_directory(root)
            self.assertEqual(findings, [])
            self.assertEqual(allowlisted, [])

    def test_detects_synthetic_secret_and_redacts_value(self) -> None:
        # Construct fake value dynamically so the scanner does not flag this test file itself.
        fake_key = "ghp_" + ("A" * 36)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "leak.py").write_text(f"TOKEN = '{fake_key}'\n", encoding="utf-8")
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = check_secrets.main(["--root", str(root)])
            output = buf.getvalue()
            self.assertEqual(rc, 1)
            self.assertIn("github_token", output)
            self.assertIn("leak.py:1", output)
            self.assertNotIn(fake_key, output)
            self.assertIn("secret_scan=FAIL", output)

    def test_respects_explicit_allowlist(self) -> None:
        fake_uri = "postgresql://" + "demo:placeholder@localhost:5432/testdb"
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            test_dir = root / "tests"
            test_dir.mkdir()
            (test_dir / "test_backup_security.py").write_text(f'URI = "{fake_uri}"\n', encoding="utf-8")
            findings, allowlisted = check_secrets.scan_directory(root)
            self.assertEqual(findings, [])
            self.assertEqual(len(allowlisted), 1)

    def test_skips_live_env_file_contents(self) -> None:
        fake_aws = "AKIA" + ("1" * 16)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / ".env").write_text(f"AWS_ACCESS_KEY_ID={fake_aws}\n", encoding="utf-8")
            findings, allowlisted = check_secrets.scan_directory(root)
            self.assertEqual(findings, [])
            self.assertEqual(allowlisted, [])

    def test_scan_dist_catches_server_env_name(self) -> None:
        forbidden = "GEMINI" + "_API_KEY"
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            dist = root / "dist" / "assets"
            dist.mkdir(parents=True)
            (dist / "index.js").write_text(f'const x = "{forbidden}";\n', encoding="utf-8")
            skipped, _ = check_secrets.scan_directory(root, scan_dist=False)
            self.assertEqual(skipped, [])
            caught, _ = check_secrets.scan_directory(root, scan_dist=True)
            self.assertEqual(len(caught), 1)
            self.assertEqual(caught[0][0], "server_env_name_in_bundle")

    def test_scan_dist_allows_only_matching_firebase_client_key(self) -> None:
        public_key = "AIza" + ("B" * 35)
        other_key = "AIza" + ("C" * 35)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "firebase-applet-config.json").write_text(
                f'{{"apiKey": "{public_key}"}}\n', encoding="utf-8"
            )
            dist = root / "dist" / "assets"
            dist.mkdir(parents=True)
            (dist / "app.js").write_text(f'const fb="{public_key}";\n', encoding="utf-8")
            findings_ok, allowlisted_ok = check_secrets.scan_directory(root, scan_dist=True)
            self.assertEqual(findings_ok, [])
            self.assertEqual(len(allowlisted_ok), 2)

            (dist / "leak.js").write_text(f'const gemini="{other_key}";\n', encoding="utf-8")
            findings_bad, _ = check_secrets.scan_directory(root, scan_dist=True)
            self.assertEqual(len(findings_bad), 1)
            self.assertEqual(findings_bad[0][1], "dist/assets/leak.js")


if __name__ == "__main__":
    unittest.main()
