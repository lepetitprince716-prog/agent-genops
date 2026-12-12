# SPDX-License-Identifier: Apache-2.0
"""NEXT commands must reach the program with every argument unchanged, in bash, zsh and PowerShell."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "skills" / "comfyui" / "scripts"))

from comfykit.report import shell_quote  # noqa: E402

TRICKY = [
    "a cat holding a $5 bill", "glow $(echo INJECTED) here", "back`echo TICK`tick", "it's a girl's hat",
    'a sign that says "OPEN"', "don't $(echo x)", "wow!", "50% denoise", "@wlop", "=ls", "@wlop, 1girl, from side",
    "C:\\Users\\you\\AppData\\Local\\Temp\\tmp~1\\wf.json", "C:\\dir\\", "\\\\server\\share\\x.png",
    "/tmp/my images/shot#1.png", "line1\nline2", "semi; echo x", "a | b & c > d < e", "star * ? [x] {a,b} ~",
    "smart \u201cquotes\u201d and \u2018single\u2019", "\u201c; echo x; \u201c", "end\\", "", "unicode 雪の夜 ✨",
    "$HOME", "'", '"', "x=$(id)", "#comment", "steps=20,30", "a\u2019$b", "\u2018$x\u2019", "it\u2019s $5",
    "masterpiece,", ",a", "1girl,@wlop", "-a,b", "a,,b", "-image.png", "-Dfoo.bar=1", "-a:", "-1", "-1.5",
    "--url", "--max-cells", "-x1", "--flag=x", "a==ls", "x=y:=ls",
]
# Each would create its RAN file if any part of it ran, in bash, zsh or PowerShell.
PAYLOADS = [
    "it's $(touch RAN{i}) $(New-Item -ItemType File RAN{i}p)", "'; touch RAN{i}; New-Item -ItemType File RAN{i}p; '",
    "\u2018 $(touch RAN{i}) $(New-Item -ItemType File RAN{i}p) \u2018",
    "\u2019; touch RAN{i}; New-Item -ItemType File RAN{i}p; \u2019", "\u201a`touch RAN{i}`\u201b",
    "\u201b | New-Item -ItemType File RAN{i}p | \u201b", "\u201c; New-Item -ItemType File RAN{i}p; \u201d",
    "it's `touch RAN{i}` & New-Item -ItemType File RAN{i}p",
]
POSIX_SHELLS = [["bash"], ["zsh", "-f"], ["zsh", "-f", "-o", "magicequalsubst"]]


def echo_program(folder: str) -> Path:
    echo = Path(folder) / "echo_argv.py"
    echo.write_text("import json, sys\nprint(json.dumps(sys.argv[1:]))\n", encoding="utf-8")
    return echo


def ran(folder: str) -> list[str]:
    return sorted(p.name for p in Path(folder).iterdir() if p.name.startswith(("RAN", "CONTROL")))


class QuoteTests(unittest.TestCase):
    def test_plain_words_stay_bare(self):
        for word in ("run", "1.ckpt_name=sd_xl_base_1.0.safetensors", "http://127.0.0.1:8188", "./wf.json", "--url",
                     "-o", "--max-cells", "-1", "-0.5"):
            self.assertEqual(shell_quote(word), word)

    def test_text_a_shell_would_change_is_quoted(self):
        for word in ("@wlop", "=ls", "steps=20,30", "masterpiece,", "-image.png", "--flag=x", "a==ls"):
            self.assertEqual(shell_quote(word), f'"{word}"')
        self.assertEqual(shell_quote("it's a hat"), '"it\'s a hat"')
        self.assertEqual(shell_quote("say $(id)", windows=False), "'say $(id)'")
        self.assertEqual(shell_quote("it's $5", windows=False), "'it'\"'\"'s $5'")
        self.assertEqual(shell_quote("it's $5", windows=True), "'it''s $5'")

    def round_trip(self, shell: list[str], windows: bool, suffix: str) -> list:
        with tempfile.TemporaryDirectory() as tmp:
            echo = echo_program(tmp)
            prefix = "& " if windows else ""
            program = f"{prefix}{shell_quote(sys.executable, windows=windows)} {shell_quote(echo, windows=windows)}"
            script = Path(tmp) / f"commands{suffix}"
            script.write_text("".join(f"{program} {shell_quote(text, windows=windows)}\n" for text in TRICKY),
                              encoding="utf-8-sig" if windows else "utf-8", newline="\n")
            done = subprocess.run([*shell, str(script)], capture_output=True, text=True, encoding="utf-8",
                                  cwd=tmp, timeout=300)
        self.assertEqual(done.returncode, 0, done.stderr)
        return [json.loads(line) for line in done.stdout.splitlines() if line.strip()]

    @unittest.skipIf(os.name == "nt", "bash on Windows rewrites path-like arguments")
    def test_bash_and_zsh_pass_every_argument_unchanged(self):
        shells = [[shutil.which(cmd[0]), *cmd[1:]] for cmd in POSIX_SHELLS if shutil.which(cmd[0])]
        if not shells:
            self.skipTest("no POSIX shell found")
        for shell in shells:
            with self.subTest(shell=" ".join(shell)):
                self.assertEqual(self.round_trip(shell, False, ".sh"), [[text] for text in TRICKY])

    def test_powershell_passes_every_argument_unchanged(self):
        pwsh = shutil.which("pwsh")
        if not pwsh:
            self.skipTest("PowerShell 7 is not installed")
        got = self.round_trip([pwsh, "-NoProfile", "-NonInteractive", "-File"], True, ".ps1")
        self.assertEqual(got, [[text] for text in TRICKY])

    def test_posix_style_runs_nothing_in_powershell(self):
        pwsh = shutil.which("pwsh")
        if not pwsh:
            self.skipTest("PowerShell 7 is not installed")
        with tempfile.TemporaryDirectory() as tmp:
            program = f"& {shell_quote(sys.executable, windows=False)} {shell_quote(echo_program(tmp), windows=False)}"
            lines = [f"{program} {shell_quote(p.format(i=i), windows=False)}" for i, p in enumerate(PAYLOADS)]
            lines.append("New-Item -ItemType File CONTROL")
            # One Invoke-Expression per line, so that a line PowerShell cannot parse does not hide the others.
            (Path(tmp) / "lines.json").write_text(json.dumps(lines), encoding="utf-8")
            driver = Path(tmp) / "driver.ps1"
            driver.write_text("foreach ($line in (Get-Content -Raw -Encoding utf8 -LiteralPath 'lines.json' | "
                              "ConvertFrom-Json)) { try { Invoke-Expression $line } catch { } }\n",
                              encoding="utf-8-sig", newline="\n")
            subprocess.run([pwsh, "-NoProfile", "-NonInteractive", "-File", str(driver)], capture_output=True,
                           text=True, encoding="utf-8", cwd=tmp, timeout=300)
            self.assertEqual(ran(tmp), ["CONTROL"])

    @unittest.skipIf(os.name == "nt", "bash on Windows rewrites path-like arguments")
    def test_powershell_style_runs_nothing_in_bash_or_zsh(self):
        shells = [[shutil.which(cmd[0]), *cmd[1:]] for cmd in POSIX_SHELLS[:2] if shutil.which(cmd[0])]
        if not shells:
            self.skipTest("no POSIX shell found")
        for shell in shells:
            with self.subTest(shell=" ".join(shell)), tempfile.TemporaryDirectory() as tmp:
                program = f"{shell_quote(sys.executable, windows=True)} {shell_quote(echo_program(tmp), windows=True)}"
                for i, payload in enumerate(PAYLOADS):
                    subprocess.run([*shell, "-c", f"{program} {shell_quote(payload.format(i=i), windows=True)}"],
                                   capture_output=True, cwd=tmp, timeout=60)
                subprocess.run([*shell, "-c", "touch CONTROL"], cwd=tmp, timeout=60)
                self.assertEqual(ran(tmp), ["CONTROL"])


if __name__ == "__main__":
    unittest.main()
