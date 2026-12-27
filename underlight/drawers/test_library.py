import contextlib
import json
import os
import sqlite3
import struct
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from underlight import models
from underlight.cards import shelf
from underlight.drawers import blocks, facts, families, files, fit, gallery, hand, header, library, made_up, order, ours, own, search
from underlight.hub import Trouble, places
from underlight.hub.call import Call


class Shelf(unittest.TestCase):
    """A computer with an empty library in a folder of its own."""

    def setUp(self):
        folder = places.ForNow()
        self.addCleanup(folder.cleanup)
        self.addCleanup(lambda: (gallery.close_all(), library.close_all()))
        self.root = Path(folder.name).resolve()
        self.loras, self.painters = self.root / "models" / "loras", self.root / "models" / "diffusion_models"
        for place in (self.loras, self.painters, self.root / "output"):
            place.mkdir(parents=True)
        self.comfy = mock.Mock()
        self.comfy.get.side_effect = lambda path: {"queue_running": [], "queue_pending": []} if path == "/queue" else {}
        self.page, self.chat = self.call("page"), self.call("chat")

    def call(self, door, language="en"):
        root = self.root
        shelves = {"loras": (self.loras,), "diffusion_models": (self.painters,), "checkpoints": (root / "models" / "checkpoints",)}
        return Call(language, door, places.Places(places.PACK, root, root / "user", root / "input", root / "output", shelves), self.comfy)

    def look(self, kind):
        return library.library(self.page).look(self.page, kind, patience=20)[0]

    def style(self, name, family="anima", notes=None, way="lora"):
        return made_up.style(self.loras / f"{name}.safetensors", family, notes, way)

    def another_door(self, folder):
        """A second path to the same folder."""
        door = self.root / "another door"
        try:
            os.symlink(folder, door, target_is_directory=True)
        except OSError:
            import _winapi

            _winapi.CreateJunction(str(folder), str(door))
        return door


class Reading(Shelf):
    def test_a_header_that_lies_is_not_believed_and_costs_nothing(self):
        for name, body in {
            "longer than the file": struct.pack("<Q", 90_000_000) + b"{}", "endless": struct.pack("<Q", 2**63) + b"{}", "empty": b"", "short": b"\x01\x02",
            "no json": struct.pack("<Q", 5) + b"hello", "a list": struct.pack("<Q", 2) + b"[]", "no shape": struct.pack("<Q", 8) + b'{"a": 1}', "deep": struct.pack("<Q", 40000) + b"[" * 40000,
        }.items():
            path = self.loras / f"{name}.safetensors"
            path.write_bytes(body)
            self.assertIsNone(header.read(path), name)
        self.assertEqual({thing.facts.readable for thing in self.look("style")}, {False})
        self.assertEqual(len(self.look("style")), 8)

    def test_notes_with_words_where_numbers_belong_spoil_one_file_and_not_the_drawer(self):
        self.style("fine")
        self.style("odd", notes={"ss_dataset_dirs": '{"a": {"img_count": "many"}}', "ss_tag_frequency": '{"a": {"b": 3}}'})
        self.assertEqual({thing.title: thing.facts.readable for thing in self.look("style")}, {"fine": True, "odd": False})

    def test_a_file_that_could_run_code_is_listed_and_never_opened(self):
        (self.loras / "old.ckpt").write_bytes(b"cos\nsystem\n")
        with mock.patch.object(Path, "open", side_effect=AssertionError("opened")):
            things = self.look("style")
        self.assertEqual([(thing.title, thing.facts.readable) for thing in things], [("old", False)])

    def test_a_gguf_file_tells_its_sizes(self):
        path = self.painters / "small.gguf"
        name = b"blocks.0.self_attn.q_proj.weight"
        path.write_bytes(b"GGUF" + struct.pack("<IQQ", 3, 1, 0) + struct.pack("<Q", len(name)) + name + struct.pack("<IQQIQ", 2, 2048, 4096, 1, 0))
        self.assertEqual(header.read(path).sizes, {name.decode(): (4096, 2048)})

    def test_notes_beside_a_file_and_in_its_header_come_together(self):
        path = self.style("rain", notes={"ss_base_model_version": "anima", "modelspec.trigger_phrase": "rnwndw"})
        path.with_suffix(".metadata.json").write_text(json.dumps({"model_name": "Rainy window", "civitai": {"modelId": 7, "trainedWords": ["rainy window, drops"], "creator": {"username": "someone"}}, "tags": ["雨", "창문"]}), encoding="utf-8")
        (thing,) = self.look("style")
        self.assertEqual((thing.title, thing.facts.triggers, thing.facts.made_for, thing.facts.maker, thing.facts.page), ("Rainy window", ("rainy window, drops",), "Anima", "someone", "https://civitai.com/models/7"))

    def test_notes_that_are_broken_or_of_another_kind_do_no_harm(self):
        for number, body in enumerate((b"\xff\xfe", b"[1,2]", b'{"civitai": [], "tags": 4, "usage_tips": "x"}', b"[" * 90000)):
            self.style(f"s{number}").with_suffix(".json").write_bytes(body)
        self.assertEqual(len([thing for thing in self.look("style") if thing.facts.readable]), 4)


class Listing(Shelf):
    def test_folders_that_overlap_and_folders_that_are_gone(self):
        self.style("sub/one")
        roots = (self.loras, self.loras / "sub", self.root / "not there")
        self.page.places.models["loras"] = roots
        self.assertEqual([file.name for file in files.listed(self.page, "style")], [str(Path("sub/one.safetensors"))])

    def test_two_doors_to_one_folder_give_one_file(self):
        self.style("one")
        self.page.places.models["loras"] = (self.loras, self.another_door(self.loras))
        self.assertEqual(len(files.listed(self.page, "style")), 1)

    @unittest.skipUnless(hasattr(os, "mkfifo"), "there are no pipes among the files here")
    def test_what_is_no_file_does_not_keep_the_drawer_shut(self):
        self.style("fine"), self.style("other")
        for name in ("fine.json", "fine.png", "gone.safetensors"):
            (self.loras / name).symlink_to(self.root / "not there")
        for name in ("pipe.safetensors", "other.json", "other.png"):
            os.mkfifo(self.loras / name)
        self.assertEqual([(thing.title, thing.read, thing.file.beside) for thing in self.look("style")], [("fine", True, ()), ("other", True, ())])

    def test_what_is_put_away_is_not_listed(self):
        self.style("_put_away/one")
        self.assertEqual(files.listed(self.page, "style"), [])

    def test_what_only_enlarges_or_measures_is_no_base_model(self):
        for name in ("seedvr2_3b_int8_convrot", "anima-turbo-v1.2b"):
            made_up.base(self.painters / f"{name}.safetensors", "anima")
        found, _ = order.bases(self.page, library.library(self.page), hand.Hand(), "", 5)
        self.assertEqual([base.thing.file.path.stem for base in found], ["anima-turbo-v1.2b"])

    def test_a_style_is_found_the_way_a_sheet_or_a_person_writes_it(self):
        self.style("mine/Ink_Wash-v2"), self.style("ink_wash")
        lib = library.library(self.page)
        for said in ("mine\\Ink_Wash-v2.safetensors", "Ink_Wash-v2", "ink wash v2", "InkWash V2"):
            self.assertEqual(lib.find(self.page, "style", said).file.path.stem, "Ink_Wash-v2", said)
        self.assertEqual(lib.find(self.page, "style", "Ink Wash").file.path.stem, "ink_wash")
        self.assertIsNone(lib.find(self.page, "style", "ink"))

    def test_the_persons_name_and_usual_strength_go_before_what_the_file_says(self):
        self.style("ink_v3", notes={"ss_output_name": "ink v3"})
        self.look("style")
        id = library.library(self.page).find(self.page, "style", "ink_v3.safetensors").file.id
        own.name_thing(self.page, id, "  My   brush ", 0.7)
        [thing] = self.look("style")
        self.assertEqual((thing.title, thing.facts.strength), ("My brush", 0.7))
        self.assertEqual(library.library(self.page).find(self.page, "style", "my brush").file.id, id)
        self.assertEqual(search.score(search.words("brush"), thing.fields) > 0, True)
        own.name_thing(self.page, id)
        [thing] = self.look("style")
        self.assertEqual((thing.called, thing.facts.strength), ("", facts.Facts().strength))
        self.assertEqual(own.kept(self.page), {})
        for broken in ("[]", '{"ink_v3.safetensors": 4}', '{"ink_v3.safetensors": {"name": 3, "strength": "much"}}'):
            own._file(self.page).write_text(broken, encoding="utf-8")
            self.assertEqual(own.kept(self.page), {})
            self.assertEqual(self.look("style")[0].called, "")
        with self.assertRaises(Trouble):
            own.name_thing(self.page, "nobody", "x")

    def test_a_base_model_in_a_subfolder_is_in_hand(self):
        name = "anima-turbo-v1.2b.safetensors"
        made_up.base(self.painters / "mine" / name, "anima")
        card = shelf.card("text_to_picture")
        with mock.patch("underlight.drawers.hand.names_in_comfy", return_value={name: str(Path("mine", name))}):
            self.assertEqual(hand.of_choice(self.page, card, card.choice("anima")).thing.file.path.name, name)

    def test_a_second_start_opens_no_file_again(self):
        for number in range(12):
            self.style(f"s{number}")
        self.look("style")
        library.close_all()
        with mock.patch.object(header, "read", side_effect=AssertionError("read again")):
            self.assertEqual(sum(thing.read for thing in self.look("style")), 12)

    def test_a_file_that_changed_is_read_again(self):
        path = self.style("s", "anima")
        self.look("style")
        made_up.style(path, "sdxl")
        os.utime(path, (1, 1))
        library.library(self.page).look_again()
        self.assertEqual(library.library(self.page).family(self.look("style")[0]).id, "sdxl")

    def test_a_file_that_helps_a_model_is_no_style_and_comes_last(self):
        self.style("anima_ref_adapter_v2", notes={"anima_ref_adapter": "v2"})
        self.style("depth", notes={"hayate_control": "1"})
        self.style("change it", notes={"adapter_config": '{"format": "moss-edit-lora"}'})
        self.style("openpose_controlnet")
        self.style("controlled chaos", notes={"ss_control": "0"})
        self.style("ink", "krea2")
        found, _ = order.styles(self.page, library.library(self.page), hand.Hand(), "", 20)
        self.assertEqual({style.thing.title for style in found if style.thing.facts.helper}, {"anima ref adapter v2", "depth", "change it", "openpose controlnet"})
        self.assertEqual({style.thing.title for style in found[:2]}, {"ink", "controlled chaos"})

    def test_a_file_of_our_list_that_no_style_names_is_a_helper(self):
        known = models.catalogue()
        named = {id for style in known["styles"].values() for id in style["files"]}
        for id, one in known["files"].items():
            if one["folder"] == "loras":
                file = mock.Mock(kind="style", size=one["bytes"], path=Path(one["name"]), notes=())
                self.assertEqual(ours.told(file, facts.Facts()).helper, id not in named, id)

    def test_an_index_from_before_helpers_were_told_reads_the_styles_again_and_keeps_the_rest(self):
        self.style("s", notes={"hayate_control": "1"})
        self.look("style")
        library.close_all()
        [index] = self.root.rglob("seen.db")
        with contextlib.closing(sqlite3.connect(index)) as old, old:
            old.execute("update files set facts = '{}'")
            old.execute("insert into used values ('kept', 5)")
            old.execute("pragma user_version = 1")
        self.assertEqual([thing.facts.helper for thing in self.look("style")], [True])
        self.assertEqual(library.library(self.page).used("kept"), 5)
        self.assertFalse(list(self.root.rglob("seen-damaged-*")))

    def test_a_file_from_before_1970_comes_last_and_the_drawer_opens(self):
        for name, date in ("new", 2_000_000_000), ("old", -1_000_000_000), ("begun", 0):
            os.utime(self.style(name), (date, date))
        found, _ = order.styles(self.page, library.library(self.page), hand.Hand(), "", 5)
        self.assertEqual([style.thing.title for style in found], ["new", "begun", "old"])

    def test_names_are_there_before_the_files_are_read(self):
        for number in range(40):
            self.style(f"s{number}")
        slow, go_on = header.read, threading.Event()
        self.addCleanup(go_on.set)

        def slowly(path):
            go_on.wait(20)
            go_on.set()
            return slow(path)

        drawer = library.library(self.page)
        with mock.patch.object(header, "read", slowly):
            with mock.patch.object(drawer._changed, "wait_for", side_effect=drawer._changed.wait_for) as waited:
                things, unread = drawer.look(self.page, "style", patience=0.02)
            self.assertEqual((len(things), unread, waited.call_args.args[1]), (40, 40, 0.02))
            go_on.set()
            _, unread = drawer.look(self.page, "style", patience=20)
        self.assertEqual(unread, 0)


class Fitting(Shelf):
    def measured(self, style, base, way="lora"):
        one = blocks.of_style(header.read(self.style("s", style, way=way)).sizes)[0]
        other = blocks.of_base(header.read(made_up.base(self.painters / "b.safetensors", base)).sizes)
        return fit.measure(one, other), fit.measure_kind(one, families.families()[base])

    def test_every_kind_of_style_fits_its_own_kind_of_model_and_no_other(self):
        for style in families.families():
            for base in families.families():
                if {style[:5], base[:5]} == {"anima"} and style != base:
                    continue
                with self.subTest(style=style, base=base):
                    for found in self.measured(style, base):
                        self.assertEqual(found.state, "fits" if style == base else "other")
                        self.assertEqual(found.needs, families.families()[style].name)

    def test_the_other_ways_to_write_a_style_are_measured_too(self):
        for way in ("lokr", "loha"):
            self.assertEqual(self.measured("anima", "anima", way)[0].state, "fits", way)
            self.assertEqual(self.measured("anima", "krea2", way)[0].state, "other", way)

    def test_a_style_for_the_small_model_is_not_promised_for_the_deep_one(self):
        self.assertEqual(self.measured("anima", "anima-2.9b")[0].state, "unsure")

    def test_a_file_that_says_nothing_is_unsure(self):
        self.assertEqual(fit.measure({}, {"a": (1, 2)}).state, "unsure")

    def test_a_new_kind_is_learnt_from_one_of_its_files(self):
        kept, model = self.root / "families.json", made_up.weights(self.painters / "new.safetensors", {f"double_blocks.{n}.img_attn.proj.weight": (3072, 3072) for n in range(19)})
        kept.write_bytes(families._FILE.read_bytes())
        self.addCleanup(families.families.cache_clear)
        with mock.patch.object(families, "_FILE", kept), mock.patch("builtins.print") as said:
            families.main(["learn", "new", "New kind", str(model)])
            families.families.cache_clear()
            known = families.nearest(blocks.of_base(header.read(model).sizes))
        self.assertEqual((known.id, known.name, known.layers), ("new", "New kind", 19))
        self.assertIn(str(kept), said.call_args.args[0])

    def test_the_line_that_learns_runs_in_a_pack_folder_of_any_name_and_says_what_it_needs(self):
        pack, before = Path(families.__file__).parents[1], families._FILE.read_bytes()
        for words, answer in ((), "<model file>"), (("new", "New", str(self.root / "gone.safetensors")), "gone.safetensors is not there"), (("new", "New", str(self.style("rain"))), "rain.safetensors is a style"):
            done = subprocess.run([sys.executable, "-B", "drawers", "learn", *words], cwd=pack, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual((done.returncode, answer in done.stderr, len(done.stderr.splitlines())), (1, True, 1), done.stderr)
        self.assertEqual(families._FILE.read_bytes(), before)

    def test_the_families_belong_to_files_of_the_model_list(self):
        from underlight.models import catalogue

        for family in families.families().values():
            self.assertLessEqual(set(family.files), set(catalogue()["files"]), family.id)


class Searching(unittest.TestCase):
    def test_words_in_any_script_and_parts_of_words(self):
        fields = ((3, search.plain("Rainy Window 雨の窓 창가")), (1, search.plain("玻璃上的水珠")))
        for words in ("rain", "WINDOW", "雨", "の窓", "창", "水珠", "rainy 玻璃", "ｒａｉｎ"):
            self.assertGreater(search.score(search.words(words), fields), 0, words)
        for words in ("sun", "rainy sun", "雪"):
            self.assertFalse(search.score(search.words(words), fields), words)


if __name__ == "__main__":
    unittest.main()
