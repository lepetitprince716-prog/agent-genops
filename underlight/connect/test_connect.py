import errno
import json
import os
import queue
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from dataclasses import replace
from importlib.util import find_spec
from pathlib import Path
from unittest import mock

from underlight.connect import disconnect_every, jsonc, keeping, offering, operations, programs, settings_file, skills, toml
from underlight.connect.programs import AiProgram
from underlight.hub import Trouble, places, texts
from underlight.hub.call import Call
from underlight.hub.client import plain
from underlight.hub.operations import run
from underlight.machine.clients import ai_clients
from underlight.machine.host import Folders, Host, this_host

SAMPLES = Path(__file__).with_name("samples")
SERVER = {"command": r"E:\My Pictures\画桌 1号\python_embeded\python.exe", "args": ["-s", r"E:\My Pictures\画桌 1号\cli.py", "mcp"]}


class Home(Host):
    platform = "win32"

    def __init__(self, root: Path) -> None:
        home = root / "Users" / "画师 Zed"
        self.folders = Folders(home, home / "AppData/Roaming", home / "AppData/Local", (root / "Program Files",), (), home, home, (), root)

    def reg_subkeys(self, hive, key):
        return []


class Bench(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.host = Home(Path(folder.name))
        patch = mock.patch.object(programs, "server", lambda: SERVER)
        patch.start()
        self.addCleanup(patch.stop)

    def program(self, name) -> AiProgram:
        return programs.one(name, self.host)

    def placed(self, name) -> tuple[AiProgram, bytes]:
        program = self.program(name)
        raw = (SAMPLES / f"{name}{'.toml' if program.format == 'toml' else '.json'}").read_bytes()
        program.file.parent.mkdir(parents=True, exist_ok=True)
        program.file.write_bytes(raw)
        return program, raw


class SettingsElsewhere(unittest.TestCase):
    """These programs go where their variables point. An entry anywhere else is never read, and changes settings that are not meant."""

    def test_settings_are_looked_for_where_the_person_moved_them(self):
        with tempfile.TemporaryDirectory() as folder:
            home, claude, codex, config, qwen, kimi, cline, qoder = (Path(folder, name) for name in ("home", "claude", "codex", "config", "qwen", "kimi", "cline", "qoder"))
            moved = {"USERPROFILE": str(home), "HOME": str(home), "CLAUDE_CONFIG_DIR": str(claude), "CODEX_HOME": str(codex), "XDG_CONFIG_HOME": str(config),
                     "QWEN_HOME": str(qwen), "KIMI_CODE_HOME": str(kimi), "CLINE_DIR": str(cline), "CLINE_DATA_DIR": "", "QODER_CONFIG_DIR": str(qoder)}
            with mock.patch.dict(os.environ, moved):
                host = this_host()
            found = {client.id: client for client in ai_clients(host, [])}
            self.assertEqual(Path(found["claude_code"].mcp_config.path), claude / ".claude.json")
            self.assertEqual(Path(found["claude_code"].skills_folder.path), claude / "skills")
            self.assertEqual(Path(found["codex"].mcp_config.path), codex / "config.toml")
            self.assertEqual(Path(found["cursor"].mcp_config.path), home / ".cursor/mcp.json")
            for name, file, skills_folder in (
                ("opencode", config / "opencode/opencode.jsonc", config / "opencode/skills"),
                ("kilo_code", config / "kilo/kilo.jsonc", home / ".kilo/skills"),
                ("qwen_code", qwen / "settings.json", qwen / "skills"),
                ("kimi_code", kimi / "mcp.json", kimi / "skills"),
                ("cline", cline / "data/settings/cline_mcp_settings.json", cline / "skills"),
                ("qoder_cli", qoder / "settings.json", qoder / "skills"),
            ):
                self.assertEqual((Path(found[name].mcp_config.path), Path(found[name].skills_folder.path)), (file, skills_folder))


class EveryProgram(Bench):
    NAMES = [path.stem for path in sorted(SAMPLES.iterdir())]

    def test_connecting_adds_one_entry_and_undoing_leaves_the_file_as_it_was(self):
        for name in self.NAMES:
            with self.subTest(name):
                program, raw = self.placed(name)
                self.assertFalse(settings_file.connected(program))
                kept = settings_file.connect(program)
                self.assertEqual(kept.read_bytes(), raw)
                self.assertEqual(settings_file.entry_in(program), program.entry)
                self.assert_nothing_lost(raw, program.file.read_bytes())
                settings_file.disconnect(program)
                self.assertEqual(program.file.read_bytes(), raw)

    def test_taking_underlight_out_leaves_the_entry_of_another_one(self):
        mine, raw = self.placed("cursor")
        listed, listed_raw = self.placed("opencode")
        other, _ = self.placed("codex")
        settings_file.connect(other)
        with mock.patch.object(programs, "server", lambda: {"command": "python", "args": ["-s", str(places.PACK / "cli.py"), "mcp"]}):
            settings_file.connect(self.program("cursor"))
            settings_file.connect(self.program("opencode"))
        disconnect_every(self.host)
        self.assertEqual(mine.file.read_bytes(), raw)
        self.assertEqual(listed.file.read_bytes(), listed_raw)
        self.assertTrue(settings_file.connected(other))

    def test_undoing_after_the_program_changed_its_file_keeps_that_change(self):
        for name in self.NAMES:
            with self.subTest(name):
                program, raw = self.placed(name)
                settings_file.connect(program)
                added = b'\n[later]\nx = 1\n' if program.format == "toml" else b" "
                program.file.write_bytes(program.file.read_bytes() + added)
                settings_file.disconnect(program)
                self.assertIsNone(settings_file.entry_in(program))
                form = settings_file._FORMATS[program.format]
                before = form.read(raw.decode("utf-8-sig"))
                if program.format == "toml":
                    before["later"] = {"x": 1}
                before.setdefault(program.section, {})
                now = form.read(program.file.read_bytes().decode("utf-8-sig"))
                self.assertEqual({program.section: {}, **now}, before)
                self.assert_nothing_lost(raw, program.file.read_bytes())

    def test_without_a_file_one_is_made_and_put_aside_again(self):
        for name in self.NAMES:
            with self.subTest(name):
                program = self.program(name)
                self.assertIsNone(settings_file.connect(program))
                self.assertTrue(settings_file.connected(program))
                settings_file.disconnect(program)
                self.assertFalse(program.file.exists())

    def test_connecting_twice_changes_nothing_and_an_old_place_is_corrected(self):
        for name in self.NAMES:
            with self.subTest(name):
                program, _ = self.placed(name)
                with mock.patch.object(programs, "server", lambda: {**SERVER, "command": "D:\\old\\python.exe"}):
                    settings_file.connect(self.program(name))
                self.assertFalse(settings_file.connected(program))
                settings_file.connect(program)
                once = program.file.read_bytes()
                self.assertIsNone(settings_file.connect(program))
                self.assertEqual(program.file.read_bytes(), once)
                self.assertNotIn(b"old", once)

    def test_undoing_after_an_old_place_was_corrected_leaves_no_entry_of_ours(self):
        for name in self.NAMES:
            with self.subTest(name):
                program, raw = self.placed(name)
                with mock.patch.object(programs, "server", lambda: {**SERVER, "command": "D:\\old\\python.exe"}):
                    settings_file.connect(self.program(name))
                settings_file.connect(program)
                program.file.with_name(f"{program.file.name}.2099-01-01-000000-1.before-underlight").mkdir()
                settings_file.disconnect(program)
                self.assertIsNone(settings_file.entry_in(program))
                self.assertEqual(program.file.read_bytes(), raw)

    def test_taking_out_what_was_never_there_is_no_mistake_in_the_file(self):
        for name in ("cursor", "codex"):
            with self.subTest(name):
                program = self.program(name)
                self.assertIsNone(settings_file.disconnect(program))
                self.assertFalse(program.file.exists())
                program.file.parent.mkdir(parents=True)
                program.file.write_bytes(b"\n")
                self.assertIsNone(settings_file.disconnect(program))
                self.assertEqual(program.file.read_bytes(), b"\n")

    def assert_nothing_lost(self, before: bytes, after: bytes) -> None:
        left = iter(after.decode("utf-8-sig").replace(",", "").splitlines())
        for line in before.decode("utf-8-sig").replace(",", "").splitlines():
            if line.strip(" \t{}[]"):
                self.assertTrue(any(line.rstrip("}") in other for other in left), line)


class OneList(Bench):
    """opencode and Kilo Code refuse a whole settings file over an entry of the usual form."""

    def test_the_command_and_its_arguments_are_one_list(self):
        for name in ("opencode", "kilo_code"):
            with self.subTest(name):
                program, raw = self.placed(name)
                settings_file.connect(program)
                held = jsonc.read(program.file.read_text(encoding="utf-8"))["mcp"]
                self.assertEqual(held.pop("underlight"), {"type": "local", "command": [SERVER["command"], *SERVER["args"]]})
                self.assertEqual(held, jsonc.read(raw.decode())["mcp"])

    def test_the_older_file_is_used_where_it_is_the_one_that_is_there(self):
        file = self.host.folders.home / ".config/opencode/opencode.json"
        file.parent.mkdir(parents=True)
        file.write_text("{}", encoding="utf-8")
        self.assertEqual(self.program("opencode").file, file)

    def test_whoever_reads_the_lines_is_told_the_names_that_differ(self):
        with mock.patch.object(operations, "all_programs", lambda: []):
            told = operations.list_ai(Call("en", "shell", places.guessed(), mock.Mock())).result
        self.assertEqual(list(json.loads(told["lines"])), ["mcpServers"])
        sections = {known["section"] for known in programs._KNOWN.values() if known["format"] == "json"}
        self.assertEqual({name for name in sections if name not in told["lines_note"]}, set())

    @unittest.skipIf(sys.platform == "win32", "Windows takes other quotes")
    def test_a_terminal_reads_the_command_as_it_is_meant_from_any_folder(self):
        for folder in ("/srv/zoë", "/my tools", "/srv/O'Neil/R&D", "/50% $HOME"):
            start = {"command": f"{folder}/python", "args": ["-s", f"{folder}/cli.py", "mcp"]}
            with self.subTest(folder), mock.patch.object(operations, "all_programs", lambda: []), mock.patch.object(operations, "server", lambda: start):
                told = operations.list_ai(Call("en", "shell", places.guessed(), mock.Mock())).result
                heard = subprocess.run(["sh", "-c", f"printf '%s\\n' {told['command']}"], capture_output=True, encoding="utf-8", timeout=60).stdout.splitlines()
                self.assertEqual(heard, [start["command"], *start["args"]])


class Offering(Bench):
    def setUp(self):
        super().setUp()
        self.call = Call("en", "shell", places.guessed(), mock.Mock())
        self.program("opencode").file.parent.mkdir(parents=True)
        self.papers = [mock.Mock(versions=[mock.Mock(picture=True)])]
        for module in (operations, offering):
            self.during(mock.patch.object(module, "all_programs", lambda: programs.all_programs(self.host)))
        self.during(mock.patch.object(offering.sheets, "recent", lambda call, most: self.papers))
        self.during(mock.patch.object(programs.shutil, "which", lambda command: None))
        self.during(mock.patch.object(offering.watching, "in_front", lambda: self.page))
        self.page = "open"

    def during(self, patch):
        patch.start()
        self.addCleanup(patch.stop)

    def offered(self, **changed):
        return offering.offer(replace(self.call, **changed), None, None, 0)

    def test_the_first_pictures_at_a_terminal_lead_to_the_question_and_the_question_to_the_line(self):
        self.assertEqual("list_ai", self.offered().do)
        self.program("opencode").file.write_text("{}", encoding="utf-8")
        following = operations.list_ai(self.call).next
        self.assertEqual(("connect_ai", {"program": "opencode"}), (following.do, following.given))

    def test_the_question_names_every_place_that_is_written_to(self):
        for name in ("opencode", "windsurf"):
            program = self.program(name)
            with mock.patch.object(operations, "one", self.program):
                asked = texts.say("en", "ask.connect_ai", **operations._what_connecting_writes(self.call, name))
            self.assertIn(str(program.file), asked)
            self.assertEqual(program.skills is not None, "Our guides" in asked)
            self.assertIn(str(program.skills or ""), asked)

    def test_nobody_is_asked_who_has_the_tools_or_no_page_or_drew_on_without_them(self):
        self.assertIsNone(self.offered(door="chat"))
        self.page = None
        self.assertIsNone(self.offered())
        self.page = "open"
        self.papers = self.papers * 4
        self.assertIsNone(self.offered())
        self.papers = self.papers[:1]
        settings_file.connect(self.program("opencode"))
        self.assertIsNone(self.offered())
        self.assertIsNone(operations.list_ai(self.call).next)


class Refusals(Bench):
    def test_a_file_with_a_mistake_is_left_alone(self):
        for name, wrong in {"cursor": b'{"mcpServers": {"a": }}', "codex": b"[tui\nx=", "claude_code": b"\xff\xfe{", "vscode_copilot": b'{"a":1}}'}.items():
            with self.subTest(name):
                program, _ = self.placed(name)
                program.file.write_bytes(wrong)
                for act in (settings_file.connect, settings_file.disconnect):
                    with self.assertRaises(Trouble) as caught:
                        act(program)
                    self.assertEqual(caught.exception.code, "ai_settings_unreadable")
                self.assertEqual(program.file.read_bytes(), wrong)
                self.assertEqual([p.name for p in program.file.parent.iterdir() if p.is_file()], [program.file.name])

    def test_a_file_nested_without_end_is_left_alone_and_the_other_programs_are_still_told(self):
        call = Call("en", "page", places.guessed(), mock.Mock())
        settings_file.connect(self.placed("zed")[0])
        for name, endless in {"cursor": b'{"a": ' + b"[" * 100_000, "gemini_cli": b'{"a":' * 5_000 + b"1" + b"}" * 5_000, "codex": b"a = " + b"[" * 5_000 + b"]" * 5_000}.items():
            program, _ = self.placed(name)
            program.file.write_bytes(endless)
            for act in (settings_file.connect, settings_file.disconnect):
                with self.subTest(name), self.assertRaises(Trouble) as caught:
                    act(program)
                self.assertEqual((caught.exception.code, program.file.read_bytes() == endless), ("ai_settings_unreadable", True))
        with mock.patch.object(operations, "all_programs", lambda: programs.all_programs(self.host)), mock.patch.object(operations, "one", self.program):
            told = operations.list_ai(call).result["programs"]
        self.assertIn(("zed", True), [(program["id"], program["connected"]) for program in told])

    @unittest.skipUnless(hasattr(os, "mkfifo"), "Windows has no pipes among the files")
    def test_what_is_no_file_is_neither_read_nor_replaced(self):
        for name, make in {"cursor": lambda file: os.mkfifo(file), "gemini_cli": lambda file: file.mkdir(), "zed": lambda file: file.symlink_to(file)}.items():
            program, _ = self.placed(name)
            program.file.unlink()
            make(program.file)
            for act in (settings_file.connect, settings_file.disconnect):
                with self.subTest(name), self.assertRaises(Trouble) as caught:
                    act(program)
                self.assertEqual((caught.exception.code, caught.exception.repairs[0].given), ("ai_settings_locked", {"program": name}))
            self.assertEqual((settings_file.connected(program), [path.name for path in program.file.parent.iterdir()]), (False, [program.file.name]))

    def test_a_section_of_another_kind_is_left_alone(self):
        program, _ = self.placed("gemini_cli")
        program.file.write_text('{"mcpServers": []}', encoding="utf-8")
        with self.assertRaises(Trouble):
            settings_file.connect(program)
        self.assertIsNone(settings_file.disconnect(program))
        self.assertEqual(program.file.read_text(encoding="utf-8"), '{"mcpServers": []}')

    def test_a_table_written_inside_a_line_is_not_broken(self):
        program, _ = self.placed("codex")
        program.file.write_text('mcp_servers = { a = { command = "b" } }\n', encoding="utf-8")
        with self.assertRaises(Trouble):
            settings_file.connect(program)

    def test_a_save_in_between_is_noticed(self):
        program, raw = self.placed("cursor")
        with mock.patch.object(settings_file, "_read", side_effect=[raw, raw + b" "]), self.assertRaises(Trouble) as caught:
            settings_file.connect(program)
        self.assertEqual((caught.exception.code, caught.exception.repairs[0].do), ("ai_settings_busy", "connect_ai"))
        self.assertEqual(program.file.read_bytes(), raw)

    def test_an_unknown_program_names_the_nearest(self):
        with self.assertRaises(Trouble) as caught:
            self.program("cursr")
        self.assertIn("cursor", caught.exception.facts["nearest"])

    def test_a_program_nobody_knows_gets_the_lines_and_what_comes_first(self):
        call = Call("en", "shell", places.guessed(), mock.Mock())
        with mock.patch.object(operations, "one", self.program):
            said = plain(run("connect_ai", {"program": "somebodys_own"}, call))
        self.assertIn('"mcpServers"', said)
        self.assertIn("Ask the person first", said.splitlines()[-1])


class WholeOrNotAtAll(Bench):
    def lying(self, program) -> dict[str, bytes]:
        return {path.name: path.read_bytes() for path in program.file.parent.iterdir()}

    def test_what_cannot_be_written_leaves_nothing_beside_the_file(self):
        full, held = OSError(errno.ENOSPC, "No space left on device"), PermissionError(errno.EACCES, "Permission denied")
        program, raw = self.placed("cursor")
        for name, error in {"fsync": full, "replace": held}.items():
            with self.subTest(name), mock.patch.object(settings_file.os, name, side_effect=error), mock.patch.object(settings_file.time, "sleep"), self.assertRaises(Trouble) as caught:
                settings_file.connect(program)
            self.assertEqual((caught.exception.code, caught.exception.facts["detail"]), ("ai_settings_locked", error.strerror))
            self.assertEqual(self.lying(program), {program.file.name: raw})

    def test_a_write_protected_file_stays_as_it_is(self):
        program, raw = self.placed("cursor")
        with mock.patch.object(settings_file.os, "access", lambda file, mode: False), self.assertRaises(Trouble) as caught:
            settings_file.connect(program)
        self.assertEqual((caught.exception.code, self.lying(program)), ("ai_settings_locked", {program.file.name: raw}))

    @unittest.skipIf(os.name == "nt", "Windows gives rights by folder")
    def test_keys_in_the_file_are_never_readable_for_others_and_its_rights_and_owner_stay(self):
        program, _ = self.placed("cursor")
        program.file.chmod(0o640)
        given = (program.file.stat().st_uid, os.getgid())
        if not os.geteuid():
            os.chown(program.file, *(given := (1234, 1235)))
        meanwhile = []
        with mock.patch.object(settings_file.os, "fsync", lambda opened: meanwhile.append(stat.S_IMODE(os.fstat(opened).st_mode))):
            kept = settings_file.connect(program)
        self.assertEqual(meanwhile, [0o600, 0o600])
        for file in (program.file, kept):
            self.assertEqual((stat.S_IMODE(file.stat().st_mode), file.stat().st_uid, file.stat().st_gid), (0o640, *given))


class Places(Bench):
    def test_claudes_own_data_folder_wins_over_an_older_file(self):
        folders = self.host.folders
        old = folders.appdata / "Claude/claude_desktop_config.json"
        old.parent.mkdir(parents=True)
        old.write_text("{}")
        self.assertEqual(self.program("claude_desktop").file, old)
        own = folders.localappdata / "Claude-Data/claude_abc"
        own.mkdir(parents=True)
        self.assertEqual(self.program("claude_desktop").file, own / old.name)

    def test_a_linked_settings_file_stays_a_link(self):
        program, raw = self.placed("cursor")
        real = self.host.folders.home / "dotfiles.json"
        real.write_bytes(raw)
        program.file.unlink()
        try:
            program.file.symlink_to(real)
        except OSError:
            self.skipTest("Windows allows links only to developers")
        settings_file.connect(program)
        self.assertTrue(program.file.is_symlink())
        self.assertIn(b"underlight", real.read_bytes())

    def linked(self, name, real) -> AiProgram:
        program, _ = self.placed(name)
        program.file.unlink()
        try:
            program.file.symlink_to(real)
        except OSError:
            self.skipTest("Windows allows links only to developers")
        return program

    def test_a_linked_settings_file_is_a_link_again_afterwards(self):
        real = self.host.folders.home / "dotfiles.json"
        program = self.linked("cursor", real)
        real.write_bytes(raw := (SAMPLES / "cursor.json").read_bytes())
        settings_file.connect(program)
        settings_file.disconnect(program)
        self.assertEqual((program.file.is_symlink(), real.read_bytes()), (True, raw))

    def test_a_link_to_a_file_that_is_not_there_yet_stays_one(self):
        real = self.host.folders.home / "dotfiles.json"
        program = self.linked("cursor", real)
        settings_file.connect(program)
        self.assertIn(b"underlight", real.read_bytes())
        settings_file.disconnect(program)
        self.assertEqual((program.file.is_symlink(), real.exists()), (True, False))

    def test_no_folder_is_made_where_a_link_leads_to_a_drive_that_is_gone(self):
        program = self.linked("cursor", self.host.folders.home / "stick/dotfiles.json")
        with self.assertRaises(Trouble) as caught:
            settings_file.connect(program)
        self.assertEqual((caught.exception.code, (self.host.folders.home / "stick").exists()), ("ai_settings_locked", False))


class Text(unittest.TestCase):
    def test_the_comma_goes_before_a_remark_and_leaves_with_us(self):
        text = '{\n  "s": {\n    "a": 1 // one, two\n  }\n}\n'
        put = jsonc.put(text, "s", "u", {"b": [1]})
        self.assertIn('"a": 1, // one, two\n    "u": {', put)
        self.assertEqual(jsonc.take_out(put, "s", "u"), text)

    def test_an_entry_in_the_middle_leaves_its_neighbours_alone(self):
        text = '{"s": {\n  "a": 1, // about a\n  "u": {"x": "}"}, // about u\n  "b": 2 // about b\n}}'
        self.assertEqual(jsonc.read(jsonc.take_out(text, "s", "u")), {"s": {"a": 1, "b": 2}})
        self.assertIn("// about b", jsonc.take_out(text, "s", "u"))
        self.assertIn("// about a", jsonc.take_out(text, "s", "u"))

    def test_remarks_in_an_empty_section_stay(self):
        text = '{\n  "s": {\n    // nothing yet\n  }\n}\n'
        put = jsonc.put(text, "s", "u", {})
        self.assertIn("// nothing yet", put)
        self.assertEqual(jsonc.take_out(put, "s", "u"), text)

    def test_a_neighbour_put_out_of_use_by_a_remark_stays_when_we_leave(self):
        for before, after in (
            ('{\n  "s": {\n    // "old": {"KEY": "1"},\n    "u": {},\n    "b": 2\n  }\n}\n', '{\n  "s": {\n    // "old": {"KEY": "1"},\n    "b": 2\n  }\n}\n'),
            ('{\n  "s": {\n    "a": 1,\n    // "old": {"KEY": "1"},\n    "u": {}\n  }\n}\n', '{\n  "s": {\n    "a": 1\n    // "old": {"KEY": "1"},\n  }\n}\n'),
            ('{\n  "s": {\n    "a": 1,\n    /* "old": {"KEY": "1"}, */\n    "u": {},\n    "b": 2\n  }\n}\n', '{\n  "s": {\n    "a": 1,\n    /* "old": {"KEY": "1"}, */\n    "b": 2\n  }\n}\n'),
            ('{"s": { // mine\n  "u": {}, "b": 2\n}}', '{"s": { // mine\n   "b": 2\n}}'),
            ('{"s": { // mine\n  "u": {} /* us */ }}', '{"s": { // mine\n   /* us */ }}'),
        ):
            with self.subTest(before):
                self.assertEqual(jsonc.take_out(before, "s", "u"), after)

    def test_a_table_with_tables_below_it_leaves_whole(self):
        text = "[mcp_servers.underlight]\ncommand = 'x'\n\n[mcp_servers.\"underlight\".env]\nA = '1'\n\n# about the next\n[tui]\n"
        self.assertEqual(toml.take_out(text, "mcp_servers", "underlight"), "# about the next\n[tui]\n")

    def test_remarks_at_the_end_of_the_file_stay_when_our_table_is_the_last(self):
        text = "[tui]\nx = 1\n\n[mcp_servers.underlight]\ncommand = 'x'\n\n# [mcp_servers.old]\n# command = 'y'\n"
        self.assertEqual(toml.take_out(text, "mcp_servers", "underlight"), "[tui]\nx = 1\n\n# [mcp_servers.old]\n# command = 'y'\n")
        self.assertEqual(toml.put(text, "mcp_servers", "underlight", {"command": "z"}), text.replace("'x'", "'z'"))

    def test_a_path_with_an_apostrophe_is_still_a_path(self):
        put = toml.put("", "mcp_servers", "underlight", {"command": "D:\\it's\\python.exe"})
        self.assertIn(json.dumps("D:\\it's\\python.exe"), put)


@unittest.skipUnless(find_spec("psutil"), "needs psutil, which comes with ComfyUI")
class KeptThroughRestart(Bench):
    def test_an_entry_that_the_program_dropped_while_running_returns_after_it_closed(self):
        program, raw = self.placed("claude_desktop")
        running = subprocess.Popen([sys.executable, "-c", "input()"], stdin=subprocess.PIPE)
        import psutil

        with mock.patch.object(keeping, "_processes", lambda _: [psutil.Process(running.pid)]):
            settings_file.connect(program)
            keeping.see_through_restart(program, True)
            program.file.write_bytes(raw)
            time.sleep(0.3)
            self.assertFalse(settings_file.connected(program))
            running.communicate(b"\n")
            until = time.monotonic() + 5
            while not settings_file.connected(program) and time.monotonic() < until:
                time.sleep(0.05)
        self.assertTrue(settings_file.connected(program))


class WhileItIsOpen(Bench):
    def test_what_the_person_chose_last_holds_once_the_program_has_closed(self):
        program, raw = self.placed("claude_desktop")
        ends, followers, heard = (threading.Event(), threading.Event()), [], queue.Queue()

        def wait_procs(found, timeout):
            heard.put(threading.current_thread())
            return (found, []) if found[0].wait(5) else ([], found)

        with mock.patch.dict(sys.modules, {"psutil": mock.Mock(wait_procs=wait_procs)}):
            for act, wanted, end in zip((settings_file.connect, settings_file.disconnect), (True, False), ends):
                with mock.patch.object(keeping, "_processes", lambda _, end=end: [end]):
                    act(program)
                    keeping.see_through_restart(program, wanted)
                    followers.append(heard.get(timeout=5))
            # Whoever waits since the earlier choice wakes last.
            for follower, end in reversed([*zip(followers, ends)]):
                end.set()
                follower.join(5)
        self.assertFalse(settings_file.connected(program))
        self.assertEqual(program.file.read_bytes(), raw)

    def test_a_python_that_never_ran_comfyui_cannot_tell_and_takes_the_entry_out_all_the_same(self):
        program, raw = self.placed("claude_desktop")
        settings_file.connect(program)
        with mock.patch.dict(sys.modules, {"psutil": None}), mock.patch.object(operations, "one", self.program), mock.patch.object(operations, "all_programs", lambda host: []):
            answer = run("disconnect_ai", {"program": program.id}, Call("en", "page", places.guessed(), mock.Mock()))
        self.assertTrue(answer["ok"], answer)
        self.assertEqual(program.file.read_bytes(), raw)


class Skills(Bench):
    def test_a_skill_is_given_and_taken_back_and_an_older_one_rests(self):
        program = self.program("cursor")
        ours = self.host.folders.home / "pack-skills"
        (ours / "draw").mkdir(parents=True)
        (ours / "draw/SKILL.md").write_text("new")
        (program.skills / "draw").mkdir(parents=True)
        (program.skills / "draw/SKILL.md").write_text("old")
        self.assertEqual([p.read_text() for p in (g / "SKILL.md" for g in skills.give(program, ours))], ["new"])
        skills.take_back(program, ours)
        self.assertFalse((program.skills / "draw").exists())
        self.assertEqual(sorted(p.read_text() for p in (program.skills / ".before-underlight").rglob("SKILL.md")), ["new", "old"])

    def test_a_connection_without_the_skill_is_told_as_half_done_and_finished_by_connecting_again(self):
        call = Call("en", "page", places.guessed(), mock.Mock())
        for name in EveryProgram.NAMES:
            with self.subTest(name), mock.patch.object(operations, "one", self.program), mock.patch.object(operations, "all_programs", lambda: [self.program(name)]), mock.patch.object(operations.keeping, "see_through_restart"):
                self.host = Home(self.host.folders.home / name)
                program, _ = self.placed(name)
                told = lambda: operations.list_ai(call).result["programs"][0]
                with mock.patch.object(operations.skills, "give", side_effect=PermissionError("locked")):
                    self.assertIn("half", operations.connect_ai(call, name).result)
                self.assertEqual((told()["connected"], "half" in told(), told()["finish"]), (True, True, bool(program.skills)))
                again = operations.connect_ai(call, name).result
                self.assertEqual("half" in told(), not program.skills)
                self.assertEqual(again.get("half"), told().get("half"))
                if program.skills:
                    operations.connect_ai(call, name)
                    self.assertFalse((program.skills / ".before-underlight").exists())

    def test_a_folder_that_two_programs_share_keeps_the_skill_until_the_last_one_leaves(self):
        both = [self.placed(name)[0] for name in ("codex", "gemini_cli")]
        both[1] = replace(both[1], skills=both[0].skills)
        with mock.patch.object(operations, "all_programs", lambda host=None: both), mock.patch.object(operations.keeping, "see_through_restart"):
            for program in both:
                settings_file.connect(program)
                skills.give(program)
            operations._leave(both[0])
            self.assertTrue(skills.there(both[1]))
            operations._leave(both[1])
            self.assertFalse(skills.there(both[1]))


if __name__ == "__main__":
    unittest.main()
