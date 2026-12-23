"""The public privacy rules keep catching what they are for and leave ordinary code alone.

Sample strings are assembled at run time so this file does not trip the rules it tests.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RULES = ROOT / "tools" / "privacy_rules.json"
SCANNER = ROOT / "tools" / "privacy_scan.py"


def rule(rule_id: str) -> re.Pattern[str]:
    data = json.loads(RULES.read_text(encoding="utf-8"))
    for entry in data["rules"]:
        if entry["id"] == rule_id:
            flags = re.IGNORECASE if "i" in entry.get("flags", "") else 0
            return re.compile(entry["pattern"], flags)
    raise AssertionError(f"rule {rule_id} is missing")


class LanHostname(unittest.TestCase):
    def setUp(self) -> None:
        self.pattern = rule("lan_hostname")

    def test_hostnames_are_still_reported(self) -> None:
        for host, suffix in (("box", "local"), ("nas", "lan"), ("printer", "internal"), ("a.b", "home.arpa")):
            name = f"{host}.{suffix}"
            for text in (f"ssh {name}", f"http://{name}/x", f"{name}.", f"({name})", f"{name}:8080"):
                with self.subTest(text=text):
                    self.assertTrue(self.pattern.search(text))

    def test_identifiers_with_an_underscore_are_not_hostnames(self) -> None:
        dot = "."
        for text in (
            f"let addr = listener{dot}local_addr().unwrap();",
            f"self{dot}local_path",
            f"cfg{dot}lan_mode = True",
            f"obj{dot}internal_state",
        ):
            with self.subTest(text=text):
                self.assertIsNone(self.pattern.search(text))

    def test_a_hostname_closed_by_an_underscore_is_still_reported(self) -> None:
        # Markdown italics put an underscore right after the name; only an underscore that goes
        # on into a letter or digit makes an identifier such as local_addr.
        for host, suffix in (("nas", "local"), ("box", "lan"), ("db", "internal")):
            name = f"{host}.{suffix}"
            for text in (f"_ssh {name}_ first", f"see {name}_.", f"{name}_", f"{name}_, then",
                         f"{name}__"):
                with self.subTest(text=text):
                    self.assertTrue(self.pattern.search(text))

    def test_the_command_line_scanner_reports_an_italic_hostname_and_not_an_identifier(self) -> None:
        dot = "."
        cases = (
            (f"Connect with _ssh nas{dot}local_ first.\n", 1),
            (f"let addr = listener{dot}local_addr().unwrap();\n", 0),
        )
        for text, expected in cases:
            with self.subTest(text=text), tempfile.TemporaryDirectory() as tmp:
                target = Path(tmp) / "note.md"
                target.write_text(text)
                done = subprocess.run(
                    [sys.executable, "-I", "-B", str(SCANNER), "--no-private", str(target)],
                    capture_output=True, text=True, check=False,
                )
                self.assertEqual(done.returncode, expected, done.stdout + done.stderr)
                if expected:
                    self.assertIn("lan_hostname", done.stdout)


def quad(*parts: int) -> str:
    return ".".join(map(str, parts))


class WheelVersion(unittest.TestCase):
    """A four-part version in a complete wheel file name is not an address; all else still is."""

    VERSION = quad(4, 10, 0, 84)
    TAGS = "cp37-abi3-win_amd64"

    def scan(self, text: str, rules: dict | None = None) -> tuple[int, str]:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "note.txt"
            target.write_text(text + "\n", encoding="utf-8")
            args = [sys.executable, "-I", "-B", str(SCANNER), "--no-private"]
            if rules is not None:
                path = Path(tmp) / "rules.json"
                path.write_text(json.dumps(rules), encoding="utf-8")
                args += ["--rules", str(path)]
            # A relative name: the temporary folder's own path can trip home_path.
            done = subprocess.run([*args, target.name], cwd=tmp, capture_output=True, text=True, check=False)
        return done.returncode, done.stdout + done.stderr

    def assert_found(self, rule_id: str, text: str) -> None:
        with self.subTest(text=text):
            code, output = self.scan(text)
            self.assertEqual(code, 1, output)
            self.assertIn(rule_id, output)

    def test_the_version_of_a_complete_wheel_name_passes(self) -> None:
        wheel = f"opencv_python_headless-{self.VERSION}-{self.TAGS}.whl"
        linux = "manylinux_2_17_x86_64.manylinux2014_x86_64"
        for text in (
            wheel,
            f'"file": "{wheel}",',
            f"https://files.example.com/packages/26/d1/{wheel}#sha256=00",
            f"Install {wheel}. Then restart.",
            f"{wheel} {wheel}",
            f"opencv_python-{quad(5, 0, 1, 7)}-cp37-abi3-{linux}.whl",
            f"Zope.Thing-{self.VERSION}-py2.py3-none-any.whl",
            f"thing-{self.VERSION}-1-py3-none-any.whl",
            f"thing-{self.VERSION}rc1.post2.dev3-py3-none-any.whl",
        ):
            with self.subTest(text=text):
                code, output = self.scan(text)
                self.assertEqual(code, 0, output)

    def test_an_address_next_to_or_inside_a_wheel_name_is_found(self) -> None:
        wheel = f"thing-{self.VERSION}-{self.TAGS}.whl"
        address = quad(8, 8, 4, 4)
        for text in (
            f"{wheel} from {address}",
            f"https://{address}/{wheel}",
            f"{address}-1.0-py3-none-any.whl",
            f"{address}-{self.VERSION}-py3-none-any.whl",
            f"thing-1.0-py3-none-{address}.whl",
            f"thing-1.0-1_{address}-py3-none-any.whl",
            f"thing-1.0+{address}-py3-none-any.whl",
        ):
            self.assert_found("ipv4_address", text)

    def test_a_name_that_is_not_a_complete_wheel_name_is_no_excuse(self) -> None:
        for text in (
            self.VERSION,
            f"host{self.VERSION}",
            f"host-{self.VERSION}",
            f"-{self.VERSION}-{self.TAGS}.whl",
            f"my-host-{self.VERSION}-{self.TAGS}.whl",
            f"thing-{self.VERSION}.whl",
            f"thing-{self.VERSION}-abi3-win_amd64.whl",
            f"thing-{self.VERSION}-{self.TAGS}",
            f"thing-{self.VERSION}-{self.TAGS}.zip",
            f"thing-{self.VERSION}-{self.TAGS}.whlx",
            f"thing-{self.VERSION}-{self.TAGS}.whl.txt",
            f"thing-{self.VERSION}-{self.TAGS} .whl",
            f"thing-x{self.VERSION}-{self.TAGS}.whl",
            f"thing-{self.VERSION}x-{self.TAGS}.whl",
        ):
            self.assert_found("ipv4_address", text)

    def test_a_private_range_address_in_a_wheel_name_is_found(self) -> None:
        for address in (
            quad(10, 0, 0, 7), quad(192, 168, 7, 9), quad(172, 16, 3, 4),
            quad(100, 64, 1, 2), quad(169, 254, 1, 2),
        ):
            self.assert_found("lan_ip", f"thing-{address}-{self.TAGS}.whl")

    def test_an_exception_spares_only_its_group_and_only_its_rule(self) -> None:
        rules = {"version": 1, "rules": [
            {"id": "first", "pattern": "word", "why": "x", "except": "a(word)b"},
            {"id": "second", "pattern": "word", "why": "x"},
        ]}
        code, output = self.scan("awordb", rules)
        self.assertEqual(code, 1, output)
        self.assertNotIn("first", output)
        self.assertIn("second", output)
        self.assertIn("first", self.scan("awordb word", rules)[1])

    def test_an_exception_without_exactly_one_group_is_refused(self) -> None:
        for exception in ("word", "(w)(o)", "(", 3):
            with self.subTest(exception=exception):
                rules = {"version": 1, "rules": [{"id": "r", "pattern": "word", "why": "x", "except": exception}]}
                self.assertEqual(self.scan("nothing", rules)[0], 2)


if __name__ == "__main__":
    unittest.main()
