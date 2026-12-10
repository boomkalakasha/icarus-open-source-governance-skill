import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class PublicRiskScannerTests(unittest.TestCase):
    def run_scanner(self, root: Path, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "scan_public_risks.py"), "--root", str(root), *args],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )

    def git(self, root: Path, *args: str) -> None:
        result = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=False)
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)

    def test_current_tree_reports_a_credential_like_assignment(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "config.txt").write_text("api_" + "key = 'abcdefghijklmnop'\n", encoding="utf-8")
            result = self.run_scanner(root)
        self.assertEqual(1, result.returncode, result.stdout + result.stderr)
        self.assertIn("generic-secret-assignment", result.stdout)
        self.assertIn("config.txt", result.stdout)

    def test_negative_security_assertion_is_not_reported_as_a_leak(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "test_scan.py").write_text('assert "BEGIN PRIVATE KEY" not in output\n', encoding="utf-8")
            result = self.run_scanner(root)
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)
        self.assertIn("SCANNED: current tree", result.stdout)

    def test_prefixed_and_punctuation_credentials_hold_without_echo(self):
        import json
        cases = [
            ('db_' + 'password', 'Fake!26#Only'),
            ('access_' + 'token', 'SYNTHETIC_' + 'ONLY_123456789'),
        ]
        for key, value in cases:
            with self.subTest(key=key), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                (root / 'settings.json').write_text(json.dumps({key: value}))
                result = self.run_scanner(root)
            self.assertEqual(1, result.returncode)
            self.assertIn('generic-secret-assignment', result.stdout)
            self.assertNotIn(value, result.stdout)

    def test_connection_url_credentials_hold(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'connection.txt').write_text('postgresql://synthetic:' + 'Fake!26#Only' + '@example.invalid/db')
            result = self.run_scanner(root)
        self.assertEqual(1, result.returncode)
        self.assertIn('credential-in-url', result.stdout)

    def test_utf16_risk_is_decoded_instead_of_skipped(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'config.txt').write_text('to' + 'ken = ' + 'SYNTHETIC_ONLY_1234567890', encoding='utf-16')
            result = self.run_scanner(root)
        self.assertEqual(1, result.returncode)
        self.assertIn('generic-secret-assignment', result.stdout)

    def test_unknown_and_oversize_content_never_silently_passes(self):
        for raw in (b'\xff\x00\x99', b'a' * 2_000_001):
            with self.subTest(size=len(raw)), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                (root / 'unknown.bin').write_bytes(raw)
                result = self.run_scanner(root)
            self.assertEqual(1, result.returncode)
            self.assertIn('unscanned-size-encoding-or-binary', result.stdout)

    def test_json_escapes_are_decoded_without_json_extension(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            key = 'api_' + chr(92) + 'u006bey'
            (root / 'config.conf').write_text('{"' + key + '":"' + 'SYNTHETIC_ONLY_1234567890"}')
            result = self.run_scanner(root)
        self.assertEqual(1, result.returncode)
        self.assertIn('generic-secret-assignment', result.stdout)

    def test_customer_phone_is_a_review_finding(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'customers.csv').write_text('synthetic customer,' + '138' + '00000000')
            result = self.run_scanner(root)
        self.assertEqual(1, result.returncode)
        self.assertIn('personal-phone-cn', result.stdout)

    def test_config_supplies_project_specific_patterns(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / ".icarus-open-source.yml").write_text(
                "privacy:\n  scanReachableHistory: false\n  forbiddenPatterns: [PROJECT_ONLY_MARKER]\n",
                encoding="utf-8",
            )
            (root / "notes.txt").write_text("PROJECT_ONLY_MARKER\n", encoding="utf-8")
            result = self.run_scanner(root, "--config", ".icarus-open-source.yml")
        self.assertEqual(1, result.returncode, result.stdout + result.stderr)
        self.assertIn("custom-1", result.stdout)

    def test_current_tree_reports_private_network_markers(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "deploy.txt").write_text("endpoint=https://10." + "42.0.5\n", encoding="utf-8")
            result = self.run_scanner(root)
        self.assertEqual(1, result.returncode, result.stdout + result.stderr)
        self.assertIn("private-ipv4", result.stdout)

    def test_reachable_history_detects_a_deleted_secret(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.git(root, "init")
            self.git(root, "config", "user.email", "tests@example.invalid")
            self.git(root, "config", "user.name", "Scanner Test")
            target = root / "settings.txt"
            target.write_text("to" + "ken: abcdefghijklmnop\n", encoding="utf-8")
            self.git(root, "add", ".")
            self.git(root, "commit", "-m", "add temporary setting")
            target.write_text("safe: true\n", encoding="utf-8")
            self.git(root, "add", ".")
            self.git(root, "commit", "-m", "remove secret")
            result = self.run_scanner(root, "--history")
        self.assertEqual(1, result.returncode, result.stdout + result.stderr)
        self.assertIn("history", result.stdout)
        self.assertIn("generic-secret-assignment", result.stdout)

    def test_reachable_history_scans_each_reused_blob_once(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.git(root, "init")
            self.git(root, "config", "user.email", "tests@example.invalid")
            self.git(root, "config", "user.name", "Scanner Test")
            (root / "README.md").write_text("safe\n", encoding="utf-8")
            self.git(root, "add", ".")
            self.git(root, "commit", "-m", "add readme")
            target = root / "changes.txt"
            target.write_text("one\n", encoding="utf-8")
            self.git(root, "add", ".")
            self.git(root, "commit", "-m", "add change")
            target.write_text("two\n", encoding="utf-8")
            self.git(root, "add", ".")
            self.git(root, "commit", "-m", "update change")
            result = self.run_scanner(root, "--history")

        self.assertEqual(0, result.returncode, result.stdout + result.stderr)
        self.assertIn("reachable history scanned (3 commit(s), 3 unique text blob(s))", result.stdout)


if __name__ == "__main__":
    unittest.main()
