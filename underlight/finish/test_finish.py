import hashlib
import json
import re
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

from underlight.cards import drawing, from_editor, on_the_canvas, shelf, timing
from underlight.cards.drawing import list_cards
from underlight.cards.pretend import with_cards
from underlight.circle import bringing
from underlight.finish import desk, places
from underlight.finish.broken import Damaged
from underlight.hub import jobs, operations, sheets, texts
from underlight.hub.call import Call
from underlight.hub.places import PACK, Places
from underlight.hub.troubles import Trouble
from underlight.models import catalogue, missing, suits, told_size
from underlight.poster import before_letters, compositions

try:
    import torch

    from underlight.finish import onnx_file, parts
except ImportError as error:
    torch = None
    WHY = f"needs torch: {error}"
else:
    WHY = ""

HERE = Path(__file__).parent
NETWORKS = Path(sys.executable).resolve().parent.parent / "ComfyUI" / "models" / "detection"
NODES = {name: entry for part in ("finish", "poster") for name, entry in json.loads((HERE.parent / part / "captured" / "object_info.json").read_text(encoding="utf-8")).items()}
POSTER = {
    "look": "wall", "voice": "here", "script": "hans", "canvas": [1000, 666.67], "at": [0, 0], "tall": 666.67, "paper": "",
    "blocks": [{"role": "title", "words": "夜市 Night Market", "voice": "here", "way": "across", "align": "left", "loud": False, "ink": "#ffffff", "rows": [{"text": "夜市 Night Market", "size": 90, "x": 40, "y": 200}]}],
}
FACE, HAND = {"part": "face", "box": [0.2, 0.2, 0.4, 0.5]}, {"part": "hand", "box": [0.35, 0.4, 0.5, 0.6]}


def field(number, value):
    """One field of an ONNX file, written by hand so that the test does not trust the reader it checks."""
    def whole(n):
        n &= (1 << 64) - 1
        out = b""
        while n > 127:
            out += bytes([n & 127 | 128])
            n >>= 7
        return out + bytes([n])

    if isinstance(value, int):
        return whole(number << 3) + whole(value)
    if isinstance(value, float):
        return whole(number << 3 | 5) + struct.pack("<f", value)
    value = value.encode() if isinstance(value, str) else value
    return whole(number << 3 | 2) + whole(len(value)) + value


def tensor(name, values):
    kind = 1 if values.dtype == np.float32 else 7
    return field(1, b"".join(field(0, int(n))[1:] for n in values.shape)) + field(2, kind) + field(8, name) + field(9, values.tobytes())


def step(kind, takes, gives, **said):
    def attribute(name, value):
        if isinstance(value, list):
            return field(1, name) + b"".join(field(8, n) for n in value) + field(20, 7)
        return field(1, name) + (field(2, value) + field(20, 1) if isinstance(value, float) else field(3, value) + field(20, 2) if isinstance(value, int) else field(4, value) + field(20, 3))

    return field(1, b"".join(field(1, n) for n in takes) + b"".join(field(2, n) for n in gives) + field(4, kind) + b"".join(field(5, attribute(*one)) for one in said.items()))


def onnx(steps, weights, gives):
    graph = b"".join(steps) + b"".join(field(5, tensor(*one)) for one in weights.items()) + field(11, field(1, "in")) + b"".join(field(12, field(1, name)) for name in gives)
    return field(1, 8) + field(7, graph)


@unittest.skipIf(torch is None, WHY)
class Reading(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "small.onnx"

    def test_a_network_gives_what_its_steps_say(self):
        weight = np.array([[[[1, 2], [3, 4]]]], np.float32)
        self.path.write_bytes(onnx([
            step("Conv", ["in", "w"], ["a"], strides=[1, 1], pads=[0, 0, 1, 1]),
            step("Slice", ["a", "from", "to", "axis"], ["b"]),
            step("Resize", ["b", "", "twice"], ["c"], mode="nearest"),
            step("Reshape", ["c", "flat"], ["d"]),
        ], {"w": weight, "from": np.array([1]), "to": np.array([3]), "axis": np.array([2]), "twice": np.array([1, 1, 2, 2], np.float32), "flat": np.array([0, -1])}, ["d"]))
        picture = np.arange(9, dtype=np.float32).reshape(1, 1, 3, 3)
        wide = np.pad(picture, ((0, 0), (0, 0), (0, 1), (0, 1)))[0, 0]
        slid = np.array([[(wide[y : y + 2, x : x + 2] * weight[0, 0]).sum() for x in range(3)] for y in range(3)])
        told = onnx_file.Network(self.path)(torch.from_numpy(picture))["d"].numpy()
        np.testing.assert_allclose(told, slid[1:3].repeat(2, 0).repeat(2, 1).reshape(1, -1))

    def test_a_step_nobody_taught_it_is_named(self):
        self.path.write_bytes(onnx([step("Einsum", ["in"], ["a"])], {}, ["a"]))
        with self.assertRaisesRegex(ValueError, "Einsum"):
            onnx_file.Network(self.path)

    def test_a_file_that_is_cut_short_or_empty_says_that_it_is_damaged(self):
        whole = onnx([step("Relu", ["in"], ["a"])], {"w": np.arange(40, dtype=np.float32)}, ["a"])
        for broken in (b"", bytes(4096), whole[: len(whole) // 2], whole[:-1], whole[:-60] + bytes(60), whole[:40] + b"\xff" * 60):
            self.path.write_bytes(broken)
            with self.assertRaises(Damaged, msg=broken[:20]):
                onnx_file.Network(self.path)

    def test_a_place_found_twice_counts_once_and_the_surer_one_stays(self):
        one, same, other = parts.Found("face", 0.1, 0.1, 0.3, 0.3, 0.7), parts.Found("face", 0.11, 0.1, 0.32, 0.31, 0.9), parts.Found("face", 0.6, 0.1, 0.8, 0.3, 0.8)
        self.assertEqual(parts._once([one, same, other]), [same, other])

    def test_paper_has_grain_and_flat_colour_has_none(self):
        flat = np.zeros((200, 300, 3), np.float32)
        flat[:, 150:] = (0.8, 0.3, 0.2)
        paper = np.clip(flat + np.random.default_rng(1).normal(0, 1.5 / 255, flat.shape[:2])[..., None], 0, 1).astype(np.float32)
        self.assertEqual((parts.is_grainy(flat), parts.is_grainy(paper)), (False, True))

    def test_a_picture_smaller_than_a_calm_place_has_no_grain(self):
        for size in ((1, 1), (2, 300), (16, 16), (300, 17)):
            with self.subTest(size):
                self.assertFalse(parts.is_grainy(np.random.default_rng(1).random((*size, 3), np.float32)))

    def test_places_come_from_left_to_right_where_they_are(self):
        """A stand-in for the network marks one place in its own pixels; the answer is in shares of the picture."""
        def network(picture):
            height, width = picture.shape[2:]
            row = lambda x, y, size, sure: [x * width, y * height, size * width, size * height, sure]
            return {"output0": torch.tensor([row(0.8, 0.5, 0.1, 0.9), row(0.2, 0.5, 0.2, 0.8), row(0.5, 0.5, 0.2, 0.1)]).T[None]}

        with mock.patch.object(parts, "_network", return_value=network):
            found = parts.find(np.zeros((600, 1500, 3), np.float32), ["hand"], Path)
        self.assertEqual([one.part for one in found], ["hand", "hand"])
        np.testing.assert_allclose([one.box for one in found], [(0.1, 0.4, 0.3, 0.6), (0.75, 0.45, 0.85, 0.55)], atol=1e-6)


class Choosing(unittest.TestCase):
    def test_a_hand_before_a_face_keeps_what_it_covers(self):
        face, hand = places.areas(places.read([FACE, HAND]), 400, 300)
        self.assertFalse((face & hand).any())
        alone, = places.areas(places.read([HAND]), 400, 300)
        np.testing.assert_array_equal(hand, alone)
        self.assertGreater(face.sum(), 0.6 * places.areas(places.read([FACE]), 400, 300)[0].sum())

    def test_a_tiny_place_is_still_a_place(self):
        tiny = {"part": "face", "box": [0.5, 0.5, 0.5001, 0.5001]}
        self.assertTrue(places.areas(places.read([tiny]), 200, 200)[0].any())

    def test_what_is_no_place_says_why(self):
        for wrong, why in (([{"part": "foot", "box": [0, 0, 1, 1]}], "part"), ([{"part": "face", "box": [0.5, 0, 0.2, 1]}], "box"), ([{"part": "face", "box": [0, 0, 1, 40]}], "box"), ("{", ""), ({"part": "face"}, "list")):
            with self.assertRaisesRegex(ValueError, why):
                places.read(wrong)


class Copy(unittest.TestCase):
    def test_the_enlarger_is_the_named_commit(self):
        source = json.loads((HERE / "sr" / "source.json").read_text("utf-8"))
        here = {path.name: hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest() for path in (HERE / "sr").glob("*.py") if path.name != "__init__.py"}
        self.assertEqual(here, source["files"])

    def test_every_network_can_be_downloaded(self):
        if torch is None:
            self.skipTest(WHY)
        for choice in shelf.card(desk.CARD).choices:
            files = [catalogue()["files"][file] for file in catalogue()["bundles"][choice.model]["files"]]
            self.assertLessEqual({*parts.NAMES}, {file["name"] for file in files if file["folder"] == "detection"})


class Doors(unittest.TestCase):
    def test_every_step_a_card_names_is_there_while_comfyui_is_closed(self):
        """A chat program and a terminal load the pack without ComfyUI, and with it only the parts that `__init__.py` names."""
        told = subprocess.run([sys.executable, "-B", str(PACK / "cli.py"), "help"], capture_output=True, encoding="utf-8", timeout=120, check=True).stdout
        for text in PACK.glob("cards/*/texts/en.json"):
            for step in re.findall(r'(?:read|do)_more\(what="(\w+)"', " ".join(json.loads(text.read_text("utf-8")).values())):
                self.assertRegex(told, rf"(?m)^{step} ", text.parent.parent.name)


class Example(unittest.TestCase):
    FOLDER = shelf.card("face_and_hands").folder

    def given(self):
        return [place.box for place in places.read(json.loads((self.FOLDER / "tour.json").read_text(encoding="utf-8"))["make"]["settings"]["places"])]

    def test_its_faces_have_the_room_around_them_that_the_card_looks_at(self):
        """A picture cut close to a face is found by nobody, and enlarged so far that the model leaves it blurred."""
        for left, top, right, bottom in self.given():
            self.assertLess(max(right - left, bottom - top), 0.5)

    @unittest.skipUnless(torch and all((NETWORKS / name).is_file() for name in (parts.NAMES if torch else ())), "needs the networks that find faces")
    def test_the_card_finds_them_by_itself(self):
        with Image.open(self.FOLDER / "from.webp") as shown:
            found = parts.find(np.asarray(shown.convert("RGB"), np.float32) / 255, ("face",), NETWORKS.joinpath)
        self.assertEqual(len(found), len(self.given()))
        for one, box in zip(found, self.given()):
            self.assertGreater(parts.shared(one.box, box), 0.9)


class Desk(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.comfy = mock.Mock()
        self.comfy.get.side_effect = lambda path: {kind: NODES[kind]} if (kind := path.removeprefix("/object_info/")) in NODES else {"devices": [{"name": "none"}]}
        self.seen, self.material = [FACE, HAND], "drawing"
        patches = (
            mock.patch.dict("sys.modules", {"folder_paths": mock.Mock(get_temp_directory=lambda: str(self.root / "temp"))}),
            mock.patch.object(drawing, "missing", return_value=[]), mock.patch.object(desk, "missing", return_value=[]),
            mock.patch.object(desk, "_seen", side_effect=lambda call, picture: places.read(self.seen)),
            mock.patch.object(desk, "_material", side_effect=lambda *_: self.material),
            mock.patch.object(texts, "computers", return_value="en"),
        )
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        started = mock.patch.object(jobs, "start")
        self.started = started.start()
        self.addCleanup(started.stop)
        for name in ("input", "output"):
            (self.root / name).mkdir()
        Image.new("RGB", (600, 400), (90, 120, 150)).save(self.root / "input" / "mine.png")
        self.page, self.chat = self.at("page"), self.at("chat")
        self.sheet = bringing.bring_picture(self.page, "mine.png", "").result["sheet"]

    def at(self, door):
        root = self.root
        return Call("en", door, Places(PACK, root, root / "user", root / "input", root / "output", {}), self.comfy)

    def make(self, card, call=None, **given):
        answer = drawing.make(call or self.chat, card=card, sheet=self.sheet, **given)
        return sheets.read(self.page).version(answer.result["version"])

    def finish(self, version, size=(600, 400), seconds=0):
        Image.new("RGB", size).save(self.root / "output" / f"{version.id}.png")
        return sheets.change(self.page, self.sheet, version.id, state="done", picture=f"{version.id}.png", width=size[0], height=size[1], seconds=seconds)

    def sent(self, kind):
        return next(node["inputs"] for node in self.started.call_args.args[1].values() if node["class_type"] == kind)

    def test_with_nothing_said_every_face_is_made_clear_and_no_hand(self):
        version = self.make(desk.CARD)
        self.assertEqual((version.settings["places"], version.choice, version.idea), ([FACE], "clear", "1 face"))
        self.assertEqual(json.loads(self.sent("UnderlightFindParts")["places"]), [FACE])

    def test_clear_leaves_what_is_finer_already_and_redraw_puts_back_all_it_drew(self):
        self.finish(self.make(desk.CARD))
        self.assertIs(self.sent("UnderlightPutAllBack")["keep_finer"], True)
        self.make(desk.CARD, model="redraw")
        self.assertIs(self.sent("UnderlightPutAllBack")["keep_finer"], False)

    def test_an_ai_reads_what_happens_when_it_names_no_way(self):
        card = shelf.card(desk.CARD)
        stands = suits(self.chat, card.choices).id
        self.assertIn(f"{stands} is taken when you name no model", list_cards(self.chat, desk.CARD).result["how"])
        self.assertNotIn("anew", desk.find_parts(self.chat).next.say)

    def test_what_has_grain_goes_to_the_model_that_keeps_it_unless_somebody_names_one(self):
        self.assertEqual(self.finish(self.make(desk.ENLARGE)).choice, "drawing")
        self.sheet = bringing.bring_picture(self.page, "mine.png", "another").result["sheet"]
        self.material = "photo"
        self.assertEqual(self.finish(self.make(desk.ENLARGE)).choice, "photo")
        self.assertEqual(self.make(desk.ENLARGE, model="quick").choice, "quick")

    def test_a_face_is_redrawn_with_the_words_for_it_only_when_somebody_asks(self):
        self.finish(self.make(desk.CARD))
        version = self.make(desk.CARD, model="redraw", settings={"denoise": 0.6})
        self.assertEqual((version.choice, version.source, self.sent("UnderlightRedraw")["denoise"]), ("redraw", "v1", 0.6))
        self.assertNotIn("detail", version.settings)

    def test_a_setting_only_another_model_has_says_which(self):
        with self.assertRaises(Trouble) as raised:
            self.make(desk.CARD, model="redraw", settings={"detail": 0.5})
        self.assertEqual((raised.exception.code, raised.exception.repairs[0].given["model"]), ("dial_not_here", "clear"))

    def test_an_ai_sees_the_numbers_and_can_send_what_it_got_with_its_own_words(self):
        answer = desk.find_parts(self.chat)
        self.assertEqual([(one["number"], one["part"], one["pixels"]) for one in answer.result["places"]], [(1, "face", 120), (2, "hand", 90)])
        self.assertTrue((self.root / "temp" / answer.result["pictures"][0]["path"].partition("filename=")[2].partition("&")[0]).is_file())
        given = answer.next.given["settings"]
        given["places"][0]["words"] = "man with a grey beard"
        version = self.make(desk.CARD, settings=given)
        self.assertEqual((version.source, version.settings["places"][0]["words"]), ("v1", "man with a grey beard"))
        self.assertIn("grey beard", self.sent("UnderlightFindParts")["places"])

    def test_another_strength_starts_from_the_same_picture_and_places_on_the_new_one_from_that(self):
        first = self.finish(self.make(desk.CARD, model="redraw"))
        again = self.finish(self.make(desk.CARD, settings={"denoise": 0.6}))
        self.assertEqual((again.source, again.settings["places"], again.settings["seed"]), ("v1", first.settings["places"], first.settings["seed"]))
        self.assertEqual(self.make(desk.CARD, settings={"picture": again.id, "places": [HAND]}).source, again.id)

    def test_a_picture_is_never_enlarged_twice(self):
        large = self.finish(self.make(desk.ENLARGE), (2400, 1600))
        self.assertEqual(self.make(desk.ENLARGE, settings={"picture": large.id, "scale": 2}).source, "v1")
        self.assertEqual(self.sent("UnderlightToSize")["scale"], 2)

    def lettered(self, *looks):
        """The picture with words on it, as the card for them leaves it."""
        shown = compositions.read([{**POSTER, "look": look} for look in looks or ("wall",)])
        version = sheets.add(self.page, self.sheet, card="lettering", choice="type", idea="夜市 Night Market", source=sheets.read(self.page).now, settings={"picture": "v1", "poster": {"words": "title: 夜市 Night Market", "shown": shown}})
        return self.finish(version)

    def drawn(self, version, size):
        """ComfyUI has finished, and what the pack does by itself after that is done too."""
        self.finish(version, size)
        follows = desk.sets_letters_again(self.chat, self.sheet, version.id)
        desk.set_letters_again(self.chat, self.sheet, version.id)
        return follows, sheets.read(self.page).version()

    @with_cards("lettering")
    def test_a_poster_grows_without_its_letters_and_the_same_are_set_on_it_anew(self):
        worn = self.lettered()
        for door, given in ((self.chat, {}), (self.page, {"settings": {"picture": worn.id, "scale": 2}})):
            with self.subTest(door.door):
                sheets.update(self.page, self.sheet, lambda paper: sheets.on_top(paper, worn.id))
                large = self.make(desk.ENLARGE, door, **given)
                self.assertEqual(large.source, "v1", "the picture under the letters is made larger")
                self.assertIn("brought", self.sent("LoadImage")["image"])
                follows, made = self.drawn(large, (2400, 1600))
                self.assertTrue(follows, "who waits for the sheet stays between the two")
                self.assertEqual((made.card, made.source, made.idea, made.settings["poster"]), ("lettering", large.id, worn.idea, worn.settings["poster"]))
                self.assertIn(large.id, self.sent("LoadImage")["image"])
                self.assertEqual(json.loads(self.sent("UnderlightLetters")["poster"]), worn.settings["poster"])
        self.assertEqual(before_letters(sheets.read(self.page), made).id, large.id, "the words can still be changed, on the large picture")

    @with_cards("lettering")
    def test_a_poster_that_is_large_grows_from_the_first_picture_and_three_stay_three(self):
        worn = self.lettered("wall", "tower", "open")
        _, made = self.drawn(self.make(desk.ENLARGE), (2400, 1600))
        self.finish(made, (2400, 1600))
        large = self.make(desk.ENLARGE, settings={"scale": 2})
        self.assertEqual((large.source, large.settings["picture"]), ("v1", made.id))
        _, again = self.drawn(large, (1200, 800))
        self.assertEqual([one["look"] for one in again.settings["poster"]["shown"]], ["wall", "tower", "open"])
        self.assertEqual(worn.settings["poster"], again.settings["poster"])

    @with_cards("lettering")
    def test_faces_of_a_poster_are_made_clear_under_its_letters_and_the_same_are_set_on_it_anew(self):
        worn = self.lettered()
        for door, given in ((self.chat, {}), (self.page, {"settings": {"picture": worn.id, "places": [FACE]}})):
            with self.subTest(door.door):
                sheets.update(self.page, self.sheet, lambda paper: sheets.on_top(paper, worn.id))
                clear = self.make(desk.CARD, door, **given)
                self.assertEqual((clear.source, clear.settings["picture"]), ("v1", worn.id))
                self.assertIn("brought", self.sent("LoadImage")["image"], "the letters are no part of what is mended")
                follows, made = self.drawn(clear, (600, 400))
                self.assertTrue(follows)
                self.assertEqual((made.card, made.source, made.settings["poster"]), ("lettering", clear.id, worn.settings["poster"]))
        again = self.make(desk.CARD, settings={"detail": 0.4})
        self.assertEqual(again.source, "v1", "another try begins with the picture as it was")

    def test_a_try_that_failed_on_a_poster_leaves_the_poster_on_top(self):
        worn = self.lettered()
        clear = self.make(desk.CARD)
        sheets.change(self.page, self.sheet, clear.id, state="failed")
        self.assertEqual(self.make(desk.ENLARGE).settings["picture"], worn.id)

    def test_a_large_face_is_told_apart_because_it_is_often_clear_already(self):
        sheets.change(self.page, self.sheet, "v1", width=1200)
        self.seen = [FACE, {"part": "face", "box": [0.6, 0.2, 0.7, 0.4]}, {"part": "hand", "box": [0.1, 0.5, 0.5, 0.9]}]
        with mock.patch.object(desk, "_opened", return_value=Image.new("RGB", (1200, 800))):
            page, chat = (desk.find_parts(who).result for who in (self.page, self.chat))
        for told in (page, chat):
            self.assertEqual([one.get("large", False) for one in told["places"]], [True, False, False])
        self.assertIn("1", chat["large"])

    def test_faces_are_looked_for_in_the_picture_under_the_letters(self):
        worn = self.lettered()
        sheets.change(self.page, self.sheet, worn.id, picture=f"{worn.id}.png")
        Image.new("RGB", (600, 700)).save(self.root / "output" / f"{worn.id}.png")
        with mock.patch.object(desk, "_seen", side_effect=lambda call, picture: self.assertEqual(picture.size, (600, 400)) or places.read(self.seen)):
            told = desk.find_parts(self.chat)
        self.assertEqual((told.result["version"], told.next.given["settings"]["picture"]), (worn.id, worn.id))

    def test_a_grey_picture_of_sixteen_bits_is_looked_at_as_it_is(self):
        grey = np.linspace(0, 65535, 600).astype(np.uint16)[None].repeat(400, 0)
        Image.fromarray(grey).save(self.root / "output" / "deep.png")
        sheets.change(self.page, self.sheet, "v1", picture="deep.png")
        with mock.patch.object(desk, "_seen", return_value=[]) as looked:
            desk.find_parts(self.chat)
        np.testing.assert_allclose(np.asarray(looked.call_args.args[1])[0], np.rint(grey[0] / 257)[:, None].repeat(3, 1), atol=1)

    def test_others_can_ask_how_many_faces_are_too_small_to_grow(self):
        self.seen = [{"part": "face", "box": [0.2, 0.2, 0.3, 0.4]}, FACE]
        worn = self.lettered()
        self.assertEqual(desk.small_faces(self.chat, self.sheet, worn.id), 1)
        _, made = self.drawn(self.make(desk.CARD), (600, 400))
        self.assertEqual(desk.small_faces(self.chat, self.sheet, made.id), 0)

    def test_a_picture_without_letters_stays_alone_when_it_has_grown(self):
        self.lettered()
        large = self.make(desk.ENLARGE, settings={"picture": "v1"})
        self.assertEqual(self.drawn(large, (2400, 1600)), (False, sheets.read(self.page).version(large.id)))

    def test_the_page_is_told_the_size_of_the_poster_and_sends_the_poster(self):
        worn = self.lettered()
        told = desk.ways_to_enlarge(self.page, self.sheet, worn.id).result
        self.assertEqual((told["version"], told["source"]), (worn.id, "v1"))

    def test_typefaces_that_are_gone_are_told_before_anything_grows(self):
        self.lettered()
        paper = sheets.read(self.page)
        poster = paper.version().settings["poster"]
        for block in poster["shown"][0]["blocks"]:
            block["voice"] = "loud"
        sheets.change(self.page, self.sheet, paper.now, settings={"poster": poster})
        with self.assertRaises(Trouble) as raised:
            self.make(desk.ENLARGE)
        self.assertEqual((raised.exception.code, self.started.call_count), ("fonts_wanted", 0))

    def test_small_faces_are_named_before_the_picture_grows_and_not_once_they_are_drawn_anew(self):
        self.seen = [{"part": "face", "box": [0.2, 0.2, 0.3, 0.4]}, FACE]
        self.assertEqual(desk.ways_to_enlarge(self.page, self.sheet, "v1").result["small_faces"], 1)
        made = self.finish(self.make(desk.CARD))
        self.assertEqual(desk.ways_to_enlarge(self.page, self.sheet, made.id).result["small_faces"], 0)

    def test_without_a_face_the_magnifier_begins_where_there_is_most_to_see(self):
        rows = np.full((800, 1200, 3), 120, np.uint8)
        rows[560:720, 840:1080] = np.random.default_rng(1).integers(0, 255, (160, 240, 3), np.uint8)
        for picture, right, down in ((rows, 0.8, 0.8), (np.full_like(rows, 120), 0.5, 0.4)):
            with mock.patch.object(desk, "_seen", return_value=[]), mock.patch.object(desk, "_opened", return_value=Image.fromarray(picture)):
                aim = desk.ways_to_enlarge(self.page, self.sheet, "v1").result["look_at"]
            self.assertAlmostEqual(aim[0], right, delta=0.09)
            self.assertAlmostEqual(aim[1], down, delta=0.09)

    def test_a_picture_that_is_large_already_stays(self):
        self.finish(sheets.add(self.page, self.sheet, card="", choice=""), (9000, 6000))
        with self.assertRaises(Trouble) as raised:
            self.make(desk.ENLARGE)
        self.assertEqual(raised.exception.code, "large_enough")

    def test_without_a_face_the_person_marks_the_place(self):
        self.seen = [HAND]
        with self.assertRaises(Trouble) as raised:
            self.make(desk.CARD)
        self.assertEqual((raised.exception.code, raised.exception.repairs[0].do), ("no_parts", "mark_place"))

    def test_places_that_cannot_be_read_are_a_trouble_with_a_way_on(self):
        with self.assertRaises(Trouble) as raised:
            self.make(desk.CARD, settings={"places": [{"part": "nose", "box": [0, 0, 1, 1]}]})
        self.assertEqual((raised.exception.code, raised.exception.repairs[0].do), ("wrong_places", "find_parts"))

    def test_time_grows_with_the_places_and_with_the_size(self):
        card = shelf.card(desk.CARD)
        self.finish(self.make(desk.CARD), seconds=5)
        self.assertEqual(timing.expected(self.page, card, card.choices[0], {"places": [FACE] * 3}), 15)
        big = shelf.card(desk.ENLARGE)
        self.finish(self.make(desk.ENLARGE, settings={"scale": 2}), (1200, 800), seconds=2)
        self.assertAlmostEqual(timing.expected(self.page, big, big.choices[0], {"scale": 4}, size=(600, 400)), 8, delta=0.2)

    def test_places_changed_in_the_editor_come_back(self):
        self.finish(self.make(desk.CARD))
        document = on_the_canvas.lay_sheet(self.page).result["document"]
        graph, mark = json.loads(json.dumps(self.started.call_args.args[1])), document["extra"]["underlight"]
        graph[next(id for id, name in mark["parts"].items() if name == "find")]["inputs"]["places"] = json.dumps([HAND])
        kept, _ = from_editor.keep(self.page, graph, mark)
        self.assertEqual((kept.settings["places"], kept.source), ([HAND], "v1"))

    def test_the_graphs_load_what_get_ready_downloads(self):
        for card in (desk.CARD, desk.ENLARGE):
            for choice in shelf.card(card).choices:
                files = [catalogue()["files"][file] for file in catalogue()["bundles"][choice.model]["files"]]
                loaded = {value for node in shelf.card(card).graph(choice, {}).values() for value in node["inputs"].values() if isinstance(value, str) and value.endswith((".safetensors", ".pth"))}
                self.assertLessEqual(loaded, {file["name"] for file in files}, f"{card} {choice.id}")


@unittest.skipIf(torch is None, WHY)
class Broken(unittest.TestCase):
    """A file of the finder that arrived broken, met from both doors and in ComfyUI."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = root = Path(folder.name)
        self.lying = root / "models" / "detection"
        for path in (self.lying, root / "input", root / "output"):
            path.mkdir(parents=True)
        self.fill()
        Image.new("RGB", (600, 400), (90, 120, 150)).save(root / "input" / "mine.png")
        self.at = lambda door: Call("en", door, Places(PACK, root, root / "user", root / "input", root / "output", {"detection": [self.lying]}), mock.Mock())
        self.sheet = bringing.bring_picture(self.at("page"), "mine.png", "").result["sheet"]

    def fill(self):
        """Every file has its right size and nothing in it, as a download leaves it that was broken off."""
        for name in parts.NAMES:
            with (self.lying / name).open("wb") as out:
                out.truncate(next(file for file in catalogue()["files"].values() if file["name"] == name)["bytes"])

    def refused(self, door, name="find_parts"):
        answer = operations.run(name, {"sheet": self.sheet}, self.at(door))
        self.assertFalse(answer["ok"], answer)
        return answer["trouble"]

    def test_both_doors_name_the_file_and_can_fetch_it_again(self):
        for door in ("page", "chat"):
            told = self.refused(door)
            self.assertEqual((told["code"], told["facts"]["name"], told["repairs"][0]["do"]), ("network_damaged", parts.MANNER, "get_ready"), told)
            self.assertIn(parts.MANNER, [file["name"] for file in missing(self.at(door), told["repairs"][0]["with"]["model"])], "the way out has something to fetch")
            self.assertTrue([*self.lying.glob(f"{parts.MANNER}.damaged*")], "it is kept")
            self.fill()

    def test_it_is_still_damaged_when_somebody_asks_again_and_the_way_out_is_the_one_for_faces(self):
        first, again, page = self.refused("chat"), self.refused("chat"), self.refused("page")
        for told in (first, again, page):
            self.assertEqual((told["code"], told["facts"]["name"], told["repairs"][0]["with"]["model"]), ("network_damaged", parts.MANNER, "clear-faces"))
        self.assertEqual(len([*self.lying.glob("*.damaged*")]), 1)
        with mock.patch.object(desk, "_colours", return_value=np.zeros((4, 4, 3), np.float32)), mock.patch.object(parts, "find", side_effect=Damaged(self.lying / parts.NAMES[0])):
            self.fill()
            small = self.refused("page")
            name = small["facts"]["name"]
            with mock.patch("underlight.finish.broken.to_fetch", return_value={"clear-faces": 0}):  # a whole one lies elsewhere on this computer
                near = self.refused("page")
        size = next(file["bytes"] for file in catalogue()["files"].values() if file["name"] == name)
        for told in (small, near):
            self.assertEqual(told["facts"]["size"], told_size(size))
        self.assertEqual((told_size(232589), told_size(0)), ("233 KB", "0 KB"))

    def test_who_has_another_model_with_the_same_file_gets_that_file_alone(self):
        self.refused("page")
        size = next(file["bytes"] for file in catalogue()["files"].values() if file["name"] == parts.MANNER)
        with mock.patch("underlight.finish.broken.to_fetch", return_value={"clear-faces": 4 * 10**9, "klein-4b": 8 * 10**9, "moss-edit": size}):
            told = self.refused("page")
        self.assertEqual((told["repairs"][0]["with"]["model"], told["facts"]["size"]), ("moss-edit", told_size(size)))

    def test_every_network_says_it(self):
        for name in parts.NAMES:
            with self.subTest(name), self.assertRaises(Damaged):
                parts._network(self.lying / name)

    def test_a_node_that_met_it_tells_the_same(self):
        broken = Damaged(self.lying / parts.NAMES[0])
        told = jobs.explained(self.at("chat"), jobs.Failure("underlight.finish.broken.Damaged", str(broken)))
        self.assertEqual((told.code, told.facts["name"], told.repairs[0].do), ("network_damaged", parts.NAMES[0], "get_ready"))

    def test_a_picture_can_be_enlarged_although_the_file_that_tells_photos_is_broken(self):
        call = self.at("page")
        self.assertEqual(desk._material(call, self.sheet, "v1"), "")
        self.assertEqual(desk._material(call, self.sheet, "v1"), "")


if __name__ == "__main__":
    unittest.main()
