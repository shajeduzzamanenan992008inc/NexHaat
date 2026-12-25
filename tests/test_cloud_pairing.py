"""Focused tests for redacted cloud pairing-code output."""

from __future__ import annotations

import importlib.util
import io
import sys
import types
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
CLOUD_PATH = ROOT / "app" / "ai" / "core" / "cloud.py"


def _load_cloud_module():
    names = ("core", "core.routines", "core.routines.rules")
    saved = {name: sys.modules.get(name) for name in names}
    core = types.ModuleType("core")
    core.__path__ = []
    routines = types.ModuleType("core.routines")
    routines.__path__ = []
    rules = types.ModuleType("core.routines.rules")
    rules.ALL_DAYS = [1, 2, 3, 4, 5, 6, 7]
    for symbol in (
        "describe_rule",
        "next_fire",
        "parse_days",
        "parse_hhmm",
        "rule_from_args",
        "hhmm",
    ):
        setattr(rules, symbol, lambda *args, **kwargs: None)
    sys.modules["core"] = core
    sys.modules["core.routines"] = routines
    sys.modules["core.routines.rules"] = rules
    try:
        spec = importlib.util.spec_from_file_location("nexhaat_cloud_pairing_test", CLOUD_PATH)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        for name, value in saved.items():
            if value is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = value


class PairingCodeRedactionTests(unittest.TestCase):
    def test_formatted_pair_code_is_display_safe(self):
        cloud = _load_cloud_module()
        secret = "s" * 43
        fingerprint = "a" * 64
        pair_code = cloud.make_pair_code("203.0.113.7", 7443, secret, fingerprint)

        formatted = cloud.format_redacted_pair_code("203.0.113.7", 7443, fingerprint)
        expected = f"{cloud.SCHEME}://203.0.113.7:7443/<redacted>#{fingerprint}"
        self.assertEqual(formatted, expected)
        self.assertEqual(cloud.redact_pair_code(pair_code), expected)
        self.assertNotIn(secret, formatted)

    def test_pair_code_command_prints_redacted_uri_without_secret(self):
        cloud = _load_cloud_module()
        secret = "s" * 43
        fingerprint = "b" * 64
        doc = {
            "host": "203.0.113.7",
            "port": 7443,
            "secret": secret,
            "fingerprint": fingerprint,
        }
        buf = io.StringIO()
        with (
            mock.patch.object(cloud, "CloudState", return_value=object()),
            mock.patch.object(cloud, "init_link", return_value=(doc, "cert", "key")),
            mock.patch.object(cloud, "BASE_DIR", sys.path[0]),
            mock.patch.object(sys, "argv", ["cloud", "--pair-code"]),
            redirect_stdout(buf),
        ):
            cloud.main()

        output = buf.getvalue()
        expected = cloud.format_redacted_pair_code("203.0.113.7", 7443, fingerprint)
        self.assertIn(f"  {expected}\n\n", output)
        self.assertIn("<redacted>", output)
        self.assertNotIn(secret, output)


if __name__ == "__main__":
    unittest.main()
