import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from underlight.hub import parsing
from underlight.hub.mcp_door import McpDoor


class FromSomebodyElse(unittest.TestCase):
    def test_what_is_right_comes_out_as_it_is(self):
        for value in ({"a": [1, -2.5, True, None, "“q” \\ \" [{"], "seed": 2**64 - 1}, [], "\U0001f98a", {"deep": json.loads("[" * 60 + "]" * 60)}):
            for ascii in (True, False):
                self.assertEqual(parsing.parsed(json.dumps(value, ensure_ascii=ascii)), value)
        for encoding in ("utf-8", "utf-8-sig", "utf-16"):
            self.assertEqual(parsing.parsed('{"狐": 1}'.encode(encoding)), {"狐": 1}, encoding)

    def test_whatever_is_wrong_ends_the_same_way(self):
        deep = 100_000
        for said in ("", "{", "\0", "[" * deep, "[" * deep + "]" * deep, '{"a":' * deep, "[" * 65 + "]" * 65, "]" * 5, '"' + '\\"' * deep, "[" + "{}," * 1_000_001 + "0]", b"\x89PNG\r\n\x1a\n", b"\xff\xfe", b"\0" * 9):
            with self.assertRaises(ValueError, msg=str(said[:20])):
                parsing.parsed(said)

    def test_a_number_that_no_field_holds_is_none(self):
        self.assertEqual(parsing.parsed("[NaN, Infinity, -Infinity, 1e999, " + "9" * 5000 + "]"), [None] * 5)

    def test_half_a_character_is_never_left(self):
        for said in ('{"\\ud83e": ["\\uDD8A", "\\ud83e\\udd8a"]}', '{"\ud83e": ["\udd8a", "\U0001f98a"]}'):
            self.assertEqual(parsing.parsed(said), {"\ufffd": ["\ufffd", "\U0001f98a"]})

    def test_the_sign_that_ends_a_text_elsewhere_is_never_left(self):
        self.assertEqual(parsing.parsed('{"a\\u0000": ["\\u0000b", "c\\\\u0000"]}'), {"a": ["b", "c\\u0000"]})

    def test_a_file_is_read_no_further_than_any_is_long(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "a.json")
            path.write_text('["' + "a" * 100 + '"]', encoding="utf-8")
            self.assertEqual(parsing.parsed_file(path), ["a" * 100])
            with self.assertRaises(ValueError):
                parsing.parsed_file(path, 50)

    def test_a_text_is_read_from_its_beginning_or_its_end_and_nothing_else_is_opened(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "a.txt")
            path.write_bytes(b"\xef\xbb\xbffirst\r\n\xff\r\nlast\n")
            self.assertEqual(parsing.text_in(path), "first\n\ufffd\nlast\n")
            self.assertEqual((parsing.text_in(path, 8), parsing.text_in(path, 5, end=True)), ("first", "last\n"))
            if hasattr(os, "mkfifo"):
                os.mkfifo(Path(folder, "pipe"))
            for name in ("", "pipe", "nothing", "a.txt/b", "x" * 5000, "a\0b"):
                self.assertEqual(parsing.text_in(Path(folder, name)), "", name[:9])

    def test_the_chat_goes_on_after_a_line_that_is_nested_without_end(self):
        said = []
        door = McpDoor(mock.Mock(), said.append)
        door.hear(b"[" * 100_000)
        door.hear(b'{"jsonrpc": "2.0", "id": 1, "method": "ping"}')
        self.assertEqual([json.loads(line).get("error", {}).get("message") for line in said], ["not JSON", None])
