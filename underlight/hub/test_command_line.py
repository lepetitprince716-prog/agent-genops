"""Every NEXT and REPAIR line in the code is typed into the terminals of this computer and has to arrive as it was meant."""
import ast
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import underlight  # noqa: F401
from underlight.hub import command_line, operations, places, shell_door, terminal

PACK = Path(underlight.__file__).parent
WORDS = "zwei Füchse & ein Hut; (it's) 狐"
DEEP = [{"box": [0.1, 0.25, 1, 0.5], "words": 'a "cup" at 50 % for $3!\nnew\\line', "on": True, "of": None}]
SAMPLES = {"string": WORDS, "integer": 3, "number": 0.5, "boolean": True, "object": {"1": "#ff0000", "say": "it's \u201cso\u201d"}}
ECHO = "import json, os, sys\nwith open(os.environ['HEARD'], 'a', encoding='utf-8') as file:\n    file.write(json.dumps(sys.argv[1:]) + '\\n')\n"


def _sample(field, name=""):
    if field.get("type") == "array":
        kind = field["items"].get("type")
        return ["cfg", WORDS] if kind == "string" else [[0.1, 0.2, 0.3, 0.4]] if kind == "array" else DEEP if kind == "object" else [1, 2.5]
    return field["enum"][0] if "enum" in field else SAMPLES[field.get("type", "string")]


def _settings(node):
    named = {key.value: value for key, value in zip(node.keys, node.values) if isinstance(key, ast.Constant)}
    return {name: DEEP if isinstance(its, ast.ListComp) else its.value if isinstance(its, ast.Constant) else "underlight/k7dq-v1 ä.png" for name, its in named.items()}


def _given(op, node):
    fields, given = operations._known[op].schema["properties"], {}
    for key, value in zip(node.keys, node.values):
        if not isinstance(key, ast.Constant) or key.value not in fields:
            continue
        name = key.value
        try:
            given[name] = ast.literal_eval(value)
        except ValueError:
            if name == "settings" and fields[name]["type"] == "object":
                given[name] = _settings(value) if isinstance(value, ast.Dict) else {"steps": 8, "sampler": "euler"}
            else:
                given[name] = _sample(fields[name])
    return given


def steps():
    """What is written in the code as a next step or a repair, with something in the place of what is only known later."""
    found = {}
    for path in PACK.rglob("*.py"):
        if path.name.startswith("test_") or "tests" in path.parts:
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ("Next", "Repair") and node.args and isinstance(node.args[0], ast.Constant) and (op := node.args[0].value) in operations._known:
                given = _given(op, node.args[1]) if len(node.args) > 1 and isinstance(node.args[1], ast.Dict) else {}
                found[json.dumps([op, given])] = op, given
    return list(found.values())


ALSO = [
    ("make", {"settings": {"cfg": 3, "steps": 8, "lora": "", "seed": "42", "flat": False}, "asked_for": ["cfg"]}),
    ("make", {"settings": {"cfg": 3, "model": "one of make's own words"}}),
    ("make", {"settings": {"mark": 'a "quoted" one', "deep": {"a": [1, "b"]}}, "prompt": "one line\n\nand a third", "idea": "-- a dash"}),
    ("make", {"settings": {"strength": -0.5}, "added": "", "idea": "a,b"}),
    ("make", {"asked_for": ["1", "2"], "idea": "C:\\my things\\"}),
]


class Typed(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix="my tools ä "))
        self.addCleanup(shutil.rmtree, self.folder, True)
        (self.folder / "cli.py").write_text(ECHO, encoding="utf-8")
        self.steps = [step for step in steps() + ALSO if step[0] in operations._known]

    def _through(self, terminal_name, ending, encoding, head, command):
        heard, script = self.folder / f"{terminal_name}.txt", self.folder / f"all{ending}"
        with mock.patch.object(places, "PACK", self.folder), mock.patch.object(terminal, "is_powershell", return_value=terminal_name == "powershell"):
            lines = [operations.typed(op, given) for op, given in self.steps]
        for line, step in zip(lines, self.steps):
            self.assertTrue(line, step)
        script.write_text("\n".join([head, *lines, ""]), encoding=encoding)
        done = subprocess.run([*command, str(script)], env={**os.environ, "HEARD": str(heard)}, capture_output=True, timeout=400)
        said = [json.loads(line) for line in heard.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(said), len(lines), done.stderr[-2000:])
        for (op, given), (name, *words), line in zip(self.steps, said, lines):
            fields = operations._known[op].schema["properties"]
            read, wrong = command_line.heard(fields, words)
            wanted = {key: value for key, value in given.items() if value not in (None, {})}
            got = {key: operations._value(key, fields[key], value) for key, value in read.items()}
            self.assertEqual((name, got, wrong), (op, wanted, ""), line)

    @unittest.skipUnless(sys.platform == "win32", "Windows only")
    def test_powershell(self):
        self._through("powershell", ".ps1", "utf-8-sig", "", ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File"])

    @unittest.skipUnless(sys.platform == "win32", "Windows only")
    def test_cmd(self):
        self._through("cmd", ".cmd", "utf-8", "@chcp 65001 > nul", ["cmd", "/d", "/c"])

    @unittest.skipIf(sys.platform == "win32" or not shutil.which("bash"), "needs bash")
    def test_bash(self):
        self._through("bash", ".sh", "utf-8", "", ["bash"])

    @unittest.skipIf(sys.platform == "win32" or not shutil.which("bash"), "needs bash")
    def test_bash_acts_on_no_sign_in_a_folder(self):
        within = self.folder
        self.steps = [("wait", {"id": "k7dq"})]
        for name in ("R&D", "O'Neil", "a(b)", "a;b", "#1", "a[b]", "50%", "a%20b", "so!x", "$HOME", "`pwd`", 'a "b"', "a\\b\\"):
            self.folder = within / name
            self.folder.mkdir()
            (self.folder / "cli.py").write_text(ECHO, encoding="utf-8")
            (program := self.folder / "python").write_text('#!/bin/sh\nexec "$REAL" "$@"\n', encoding="utf-8")
            program.chmod(0o755)
            with self.subTest(name), mock.patch.dict(os.environ, REAL=sys.executable), mock.patch.object(sys, "executable", str(program)):
                self._through("bash", ".sh", "utf-8", "set -o history -o histexpand", ["bash"])

    @unittest.skipUnless(sys.platform == "win32", "Windows only")
    def test_only_powershell_needs_a_sign_before_a_program_in_quotes(self):
        ask = [sys.executable, "-B", "-c", f"import sys; sys.path[:0] = [{str(PACK / 'hub')!r}]; import terminal; print(terminal.is_powershell())"]
        script = self.folder / "ask.ps1"
        script.write_text("& " + " ".join("'" + word.replace("'", "''") + "'" for word in ask), encoding="utf-8-sig")
        self.assertEqual(subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script)], capture_output=True, text=True, timeout=60).stdout.strip(), "True")
        self.assertEqual(subprocess.run(["cmd", "/d", "/c", *ask], capture_output=True, text=True, timeout=60).stdout.strip(), "False")

    def test_a_program_in_a_folder_with_a_space(self):
        for powershell in (True, False):
            with mock.patch.object(sys, "executable", "/my tools/python"), mock.patch.object(terminal, "is_powershell", return_value=powershell):
                self.assertEqual(operations.typed("wait", {}).startswith('& "'), powershell)


class Heard(unittest.TestCase):
    FIELDS = {"prompt": {"type": "string"}, "sheet": {"type": "string"}, "settings": {"type": "object"}, "asked_for": {"type": "array", "items": {"type": "string"}}}

    def test_a_word_the_operation_does_not_take_is_a_setting(self):
        self.assertEqual(command_line.heard(self.FIELDS, ["--mark", "a/b.png", "--cfg=3", "--settings", '{"steps": 8}'])[0], {"settings": {"mark": "a/b.png", "cfg": 3, "steps": 8}})

    def test_a_word_of_its_own_spelled_wrong_is_no_setting(self):
        for wrong in ("promt", "sheets", "ask_for"):
            self.assertIn(wrong, command_line.heard(self.FIELDS, [f"--{wrong}", "x"])[0])
        self.assertEqual(command_line.heard({"prompt": {"type": "string"}}, ["--mark", "x"])[0], {"mark": "x"})

    def test_json_that_lost_its_quotes_is_told_the_other_way(self):
        with mock.patch.object(shell_door.sys, "stderr", mock.Mock(**{"write.side_effect": (said := []).append})):
            self.assertEqual(shell_door.main(["make", "--settings", "{\\", "mark\\: \\a.png\\}"]), 2)
        self.assertIn("--mark NAME", "".join(said))


if __name__ == "__main__":
    unittest.main()
