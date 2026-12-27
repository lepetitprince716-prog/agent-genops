from __future__ import annotations

import base64
import json
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from importlib.util import find_spec
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlsplit

import numpy as np
from PIL import Image, ImageCms

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from underlight import cards
from underlight.cards import first_part, from_editor, knobs, posters, pretend, shelf, turning
from underlight.cards.test_dials import GoingOn
from underlight.circle import pixels
from underlight.hub import Trouble, operations, sheets
from underlight.hub.call import Call
from underlight.hub.places import ForNow, Places
from underlight.hub.texts import LANGUAGES
from underlight.light import desk, lamps, shade, store
from underlight.light.forms import Forms, forms
from underlight.light.lamps import Lamp

PAGE = Path(__file__).resolve().parents[1] / "desk" / "page" / "lamp"
ROUND, WALL, SKY = (0.8, 0.55, 0.4), (0.5, 0.5, 0.5), (0.6, 0.7, 0.9)


def ball_before_the_sky(size: int = 240) -> tuple[np.ndarray, np.ndarray]:
    """A ball on a floor near the viewer, and nothing behind it for a long way."""
    down, across = np.mgrid[0:size, 0:size] / size
    away = np.hypot(across - 0.5, down - 0.5) / 0.28
    ball, floor = away < 1, down > 0.85
    picture = np.where(ball[..., None], ROUND, np.where(floor[..., None], WALL, SKY)).astype(np.float32)
    depth = np.where(ball, 1.0 - 0.28 * np.sqrt(np.clip(1 - away**2, 0, 1)), np.where(floor, 1.3 - down * 0.4, 6.0)).astype(np.float32)
    return picture, depth


def luma(picture: np.ndarray) -> np.ndarray:
    return picture.mean(-1)


class LightTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.picture, cls.depth = ball_before_the_sky()
        cls.forms = forms(cls.picture, cls.depth)

    def change(self, *lit: Lamp, background: bool = False) -> np.ndarray:
        return luma(shade.lit(self.picture, self.forms, lit, background)) - luma(self.picture)

    def test_the_side_to_the_lamp_is_light_and_the_other_dark(self) -> None:
        for x, towards, away in ((-0.1, np.s_[110:130, 65:80], np.s_[110:130, 160:175]), (1.1, np.s_[110:130, 160:175], np.s_[110:130, 65:80])):
            change = self.change(Lamp(x=x, y=0.5, front=0.1, strength=0.8, warm=0))
            self.assertGreater(change[towards].mean(), 0.05)
            self.assertLess(change[away].mean(), -0.1)

    def test_a_lamp_behind_draws_a_rim_and_leaves_the_middle_dark(self) -> None:
        change = self.change(Lamp(x=0.9, y=0.1, front=-0.6, strength=0.9, warm=0, hard=0.8))
        diagonal = [change[120 - n, 120 + n] for n in range(48)]
        self.assertGreater(max(diagonal[42:]), 0.05)
        self.assertLess(max(diagonal[:25]), -0.05)

    def test_what_lies_far_away_keeps_its_bytes_unless_asked_for(self) -> None:
        far = np.s_[:30, :]
        self.assertEqual(np.abs(shade.gain(self.forms, (Lamp(),), False, self.picture.shape[:2])[far] - 1).max(), 0)
        self.assertGreater(np.abs(self.change(Lamp(), background=True)[far]).mean(), 0.02)

    def test_no_glow_beside_the_outline(self) -> None:
        change = self.change(Lamp(x=0.9, y=0.1, front=-0.6, strength=1, warm=0))
        ring = np.hypot(*(np.mgrid[0:240, 0:240] / 240 - 0.5)) / 0.28
        sky = (ring > 1.04) & (np.mgrid[0:240, 0:240][0] < 190)
        self.assertLess(np.abs(change[sky]).max(), 2 / 255)

    def test_what_the_model_says_inside_the_sky_does_not_stain_it(self) -> None:
        down, across = np.mgrid[0:240, 0:240]
        nonsense = np.where(self.depth > 5, 1 + 0.8 * np.sin(across / 17) * np.cos(down / 23), self.depth).astype(np.float32)
        doubt = np.where(self.depth > 5, 0.65 + 0.5 * np.sin(across / 3.2), 0).clip(0, 1).astype(np.float32)
        found = forms(self.picture, nonsense, doubt)
        sky = (self.depth > 5) & (np.hypot(down / 240 - 0.5, across / 240 - 0.5) > 0.3) & (down < 195)
        self.assertLess(found.near[sky].max(), 0.02)
        self.assertGreater(found.near[90:150, 90:150].min(), 0.98)

    def test_light_does_not_stop_in_the_middle_of_blank_paper(self) -> None:
        down, across = np.mgrid[0:240, 0:240] / 240
        thing = np.hypot((across - 0.5) / 2.1, down - 0.4) < 0.2
        paper = np.where(thing[..., None], ROUND, WALL).astype(np.float32)
        depth = np.where(thing, 1.0, 2.1 - 0.9 * np.clip((down - 0.62) / 0.12, 0, 1)).astype(np.float32)
        near = forms(paper, depth).near
        self.assertGreater(near[~thing].min(), 0.98)

    def test_the_wall_behind_a_thing_does_not_glow_around_it(self) -> None:
        depth = np.where(np.hypot(*(np.mgrid[0:240, 0:240] / 240 - 0.5)) < 0.28, 1.0, 1.4).astype(np.float32)
        rim = np.hypot(*np.moveaxis(forms(self.picture, depth).rim, -1, 0))
        ring = np.hypot(*(np.mgrid[0:240, 0:240] / 240 - 0.5)) / 0.28
        self.assertGreater(rim[(ring > 0.9) & (ring < 0.98)].max(), 0.2)
        self.assertLess(rim[ring > 1.04].max(), 0.01)

    def test_a_wall_that_swells_towards_a_thing_stays_flat(self) -> None:
        """In real pictures the swelling is gone after a fiftieth of the longer side."""
        picture, _ = ball_before_the_sky(720)
        beyond = np.hypot(*(np.mgrid[0:720, 0:720] / 720 - 0.5)) - 0.28
        depth = np.where(beyond < 0, 1.0, 1.5 - 0.06 * np.exp(-np.maximum(beyond, 0) / 0.006)).astype(np.float32)
        lean = np.hypot(*np.moveaxis(forms(picture, depth).lean, -1, 0))
        self.assertLess(lean[(beyond > 0.006) & (beyond < 0.1)].max(), 0.15)

    def test_the_light_ends_on_the_drawn_edge_and_not_on_the_staircase_of_depth(self) -> None:
        down, across = np.mgrid[0:2560, 0:2560] / 2560
        ball = np.hypot(across - 0.5, down - 0.5) < 0.28
        hair = (np.abs(across - 0.5) < 0.0007) & (down < 0.23) & (down > 0.215)
        share = (ball | hair).reshape(640, 4, 640, 4).mean((1, 3))
        picture = (np.array((0.35, 0.25, 0.2)) * share[..., None] + np.array(SKY) * (1 - share[..., None])).astype(np.float32)
        depth = np.where(ball[8::16, 8::16], 1.0, 6.0).repeat(4, 0).repeat(4, 1).astype(np.float32)
        near = forms(picture, depth).near
        edge = (share > 0.02) & (share < 0.98)
        self.assertLess(np.abs(near - share)[edge].mean(), 0.2)
        self.assertGreater(near[140:142, 320].min(), 0.3)

    def test_the_far_distance_is_a_flat_sheet_that_takes_the_colour_of_the_lamp(self) -> None:
        sky = shade.gain(self.forms, (Lamp(x=0.1, y=0.1, front=-0.3, warm=0.9),), True, (240, 240))[:30]
        self.assertGreater((sky[..., 0] / sky[..., 2]).min(), 1.5)
        self.assertLess(np.abs(np.diff(sky, axis=1)).max(), 0.03)

    def test_a_room_is_lit_to_its_back_wall(self) -> None:
        depth = np.linspace(3, 1, 240, dtype=np.float32)[:, None].repeat(240, 1)
        self.assertGreater(forms(self.picture, depth).near.min(), 0.99)

    def test_no_lamp_changes_nothing(self) -> None:
        self.assertTrue(np.array_equal(shade.gain(self.forms, (Lamp(strength=0),), False, (240, 240)), np.ones((240, 240, 3), np.float32)))

    def test_a_larger_picture_is_lit_alike(self) -> None:
        small = shade.gain(self.forms, (Lamp(),), False, (240, 240))
        large = shade.gain(self.forms, (Lamp(),), False, (720, 720))[1::3, 1::3]
        self.assertLess(np.abs(large - small).max(), 0.02)

    def test_forms_come_back_from_the_store(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            store.write(Path(folder), "ab12", self.forms)
            back = store.read(Path(folder), "ab12")
            self.assertLess(max(np.abs(getattr(back, name) - getattr(self.forms, name)).max() for name in ("lean", "height", "near", "rim")), 1e-3)
            store.path_of(Path(folder), "ab12").write_bytes(b"cut off")
            self.assertIsNone(store.read(Path(folder), "ab12"))


class StillTest(unittest.TestCase):
    """What a browser gets that cannot draw the light itself."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.picture, depth = ball_before_the_sky()
        cls.forms = forms(cls.picture, depth)

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.call = Call("en", "page", Places(*[self.folder] * 5, {}), mock.Mock())

    def still(self, own: pixels.Pixels, *lit: Lamp) -> Image.Image:
        pixels.write(self.folder / "own.png", own)
        store.write(self.call.places.data, store.key_of(self.folder / "own.png"), self.forms)
        paper = sheets.new(self.call, "own")
        version = sheets.add(self.call, paper.id, card="", choice="", picture="own.png", state="done", width=240, height=240)
        with mock.patch.dict(sys.modules, {"folder_paths": mock.Mock(get_temp_directory=lambda: str(self.folder / "temp"))}):
            answer = operations.run("shine", {"sheet": paper.id, "version": version.id, "lamps": lamps.told(lit)}, self.call)
        return Image.open(self.folder / "temp" / parse_qs(urlsplit(answer["result"]["picture"]).query)["filename"][0])

    def test_what_is_clear_in_a_picture_stays_clear_and_its_hidden_colours_unseen(self) -> None:
        clear = np.hypot(*(np.mgrid[0:240, 0:240] / 240 - 0.5)) > 0.3
        colours = np.where(clear[..., None], 0, self.picture * 255).round().astype(np.uint8)
        with self.still(pixels.Pixels(np.dstack([colours, np.where(clear, 0, 255).astype(np.uint8)])), Lamp()) as still:
            seen = np.asarray(still.convert("RGBA"))
        self.assertEqual((seen[clear][:, 3].max(), seen[100:140, 100:140, 3].min()), (0, 255))

    def test_colours_are_those_of_the_picture_that_is_kept(self) -> None:
        own = pixels.Pixels((self.picture * 255).round().astype(np.uint8), profile=ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes())
        with self.still(own, Lamp()) as still:
            self.assertEqual(still.info.get("icc_profile"), own.profile)
            seen = np.asarray(still.convert("RGB")) / 255
        self.assertLess(np.abs(seen - shade.lit(own.shares(), self.forms, [Lamp()])).mean(), 0.01)

    @unittest.skipUnless(find_spec("av"), "sixteen bits are read with PyAV")
    def test_a_grey_picture_of_sixteen_bits_is_not_burnt_white(self) -> None:
        grey = np.linspace(0, 65535, 240 * 240).round().astype(np.uint16).reshape(240, 240, 1)
        with self.still(pixels.Pixels(grey), Lamp(strength=0)) as still:
            self.assertLess(np.abs(np.asarray(still.convert("RGB")) / 255 - grey / 65535).max(), 0.02)


class LampsTest(unittest.TestCase):
    def test_what_an_ai_sends_is_kept_within_the_limits(self) -> None:
        self.assertEqual(lamps.read({"x": 9, "warm": -4}), (Lamp(x=1.3, warm=-1),))
        for wrong in ([], [{}, {}, {}], [{"left": 1}], [{"x": "left"}], "left", [{"x": True}]):
            with self.assertRaises(Trouble):
                lamps.read(wrong)

    def test_lamps_survive_the_way_through_the_node(self) -> None:
        for given in ((Lamp(x=0.3),), (Lamp(), Lamp(x=0.9, front=-0.4))):
            self.assertEqual(lamps.from_node(lamps.to_node(given)), given)

    def test_lamps_are_named_in_words(self) -> None:
        call = Call("en", "page", Places(Path(), Path(), Path(), Path(), Path(), {}), None)
        self.assertEqual(lamps.in_words(call, (Lamp(x=0.05, y=0.9, front=0.2, warm=0.8),)), "from the left, low, warm, soft")
        self.assertIn("from behind on the right", lamps.in_words(call, (Lamp(), Lamp(x=0.95, front=-0.6))))


class AskedTest(unittest.TestCase):
    def setUp(self) -> None:
        self.call = Call("en", "page", Places(*[Path()] * 5, {}), mock.Mock())

    def ask(self, answer: str) -> dict:
        return operations.run("lamps_in_answer", {"answer": answer}, self.call)

    def test_the_letter_carries_the_wish_and_its_own_example_can_be_read(self) -> None:
        letter = operations.run("ask_for_light", {"wish": "evening {sun}"}, self.call)["result"]["letter"]
        self.assertTrue(letter.startswith("evening {sun}"))
        self.assertEqual(self.ask(letter)["result"]["lamps"][0]["warm"], 0.8)

    def test_lamps_are_found_in_what_a_chat_writes(self) -> None:
        lamp = '{"lamps": [{"x": 0.1, "warm": 0.9}, {"x": 1, "front": -0.5}], "background": true}'
        for answer in (lamp, f"Warm sun, {{as you like}}.\n```json\n{lamp}\n```\nEnjoy!", lamp.replace('"', "\u201d"), '{"lamps": [{"x": 0.5}]}\n' + lamp, json.dumps(json.loads(lamp), indent=2)):
            read = self.ask(answer)["result"]
            self.assertEqual((read["lamps"][0]["x"], len(read["lamps"]), read["background"]), (0.1, 2, True), answer)

    def test_an_answer_without_lamps_says_so(self) -> None:
        for answer in ("A warm light from the left.", "{}", '{"lamps": []}', '{"lamps": [{"x": 0.1'):
            self.assertEqual(self.ask(answer)["trouble"]["code"], "wrong_lamps")


class EditorTest(unittest.TestCase):
    def test_lamps_moved_in_the_editor_come_back_with_their_words(self) -> None:
        card = shelf.card("light")
        graph = card.graph(card.choices[0], {})
        graph["light"]["inputs"] |= lamps.to_node((Lamp(x=0.9, front=-0.5, warm=-0.8),))
        recipe = json.loads((Path(cards.__file__).parent / "light" / "graphs" / "light.json").read_text("utf-8"))["_sheet"]
        with tempfile.TemporaryDirectory() as folder:
            call = Call("en", "page", Places(*[Path(folder)] * 5, {}), mock.Mock())
            mark = {"card": "light", "choice": "lamp", "sheet": "zzzz", "version": "v1", "parts": {name: name for name in graph}, "recipe": recipe, "settings": {}}
            version, _ = from_editor.keep(call, graph, mark)
        self.assertEqual(version.settings["lamps"], lamps.told((Lamp(x=0.9, front=-0.5, warm=-0.8),)))
        self.assertEqual((version.idea, version.prompt), ("from behind on the right, high, cold, soft", ""))


class RulersTest(GoingOn):
    ONE, OTHER = {"x": 0.12, "y": 0.15, "front": 0.4, "strength": 0.7, "warm": 0.5, "hard": 0.2}, {"x": 0.9, "y": 0.2, "front": -0.5, "strength": 0.7, "warm": -0.4, "hard": 0.3}

    def setUp(self) -> None:
        super().setUp()
        nodes = mock.patch.dict(pretend.NODES, json.loads((Path(__file__).parent / "captured" / "object_info.json").read_text(encoding="utf-8")))
        nodes.start()
        self.addCleanup(nodes.stop)

    def lit(self) -> str:
        sheet = self.first(model="anima")
        self.page.places.output.mkdir(exist_ok=True)
        Image.new("RGB", (832, 1216)).save(self.page.places.output / "a.png")
        sheets.change(self.page, sheet, self.top(sheet).id, state="done", picture="a.png", width=832, height=1216)
        self.make(sheet=sheet, card="light", model="", settings={"lamps": [self.ONE], "background": True})
        return sheet

    def by_hand(self, sheet: str, **values: object) -> dict:
        return turning.turn_by_hand(self.page, sheet, values).result["turned"]

    def test_the_rulers_are_those_of_both_lamps_by_the_names_of_the_page(self) -> None:
        told = knobs.knobs_of(self.page, card="light").result
        self.assertEqual([(knob["at"], knob["id"]) for knob in told["knobs"] if knob.get("of") == "lamps"], [(at, name) for at in (0, 1) for name in lamps.NAMES])
        self.assertEqual([place["name"] for place in told["places"]["lamps"]], ["Key light", "Fill light"])
        self.assertEqual(told["places"]["lamps"][1]["begins"], self.OTHER)
        self.assertNotIn("places", knobs.knobs_of(self.page, card="text_to_picture").result)

    def test_a_lamp_that_is_turned_or_hung_beside_it_is_in_the_next_picture(self) -> None:
        sheet = self.lit()
        turned = self.by_hand(sheet, lamps=[{**self.ONE, "warm": -0.63}, self.OTHER])
        self.assertEqual((turned["lamps"]["was"], turned["lamps"]["to"][0]["warm"]), ([self.ONE], -0.63))
        self.make(sheet=sheet, card="light", model="")
        self.assertEqual((self.top(sheet).settings["lamps"], self.top(sheet).settings["background"]), ([{**self.ONE, "warm": -0.63}, self.OTHER], True))
        self.assertIn(-0.63, [value for node in self.started.call_args.args[1].values() for value in node["inputs"].values()])

    def test_an_ai_that_names_one_value_leaves_the_rest_of_the_lamps(self) -> None:
        sheet, chat = self.lit(), replace(self.page, door="chat", ai="Claude")
        self.by_hand(sheet, lamps=[self.ONE, self.OTHER])
        self.make(sheet=sheet, card="light", model="")
        felt = mock.patch.object(desk, "_forms", return_value="")
        felt.start()
        self.addCleanup(felt.stop)
        turning.turn_values(chat, {"warm": -0.8}, why="like the moon", sheet=sheet)
        shown = desk.take_lamp(self.page, sheet, wait=False).result
        self.assertEqual((shown["lamps"], shown["background"]), ([{**self.ONE, "warm": -0.8}, self.OTHER], True))
        self.assertEqual((shown["by"], shown["why"]), ("Claude", "like the moon"))
        turning.turn_values(chat, {"lamps": [{"hard": 0.9}]}, sheet=sheet)
        self.assertEqual(desk.take_lamp(self.page, sheet, wait=False).result["lamps"], [{**self.ONE, "warm": -0.8, "hard": 0.9}, self.OTHER])

    def test_a_second_lamp_without_strength_is_none_and_what_is_no_lamp_is_refused(self) -> None:
        sheet = self.lit()
        self.assertEqual(self.by_hand(sheet, lamps=[{**self.ONE, "hard": 0.5}, {**self.OTHER, "strength": 0}])["lamps"]["to"], [{**self.ONE, "hard": 0.5}])
        self.assertEqual(self.refused(lambda: self.by_hand(sheet, lamps="bright")).code, "wrong_lamps")


class MissingModelTest(unittest.TestCase):
    def test_a_missing_depth_model_is_told_in_every_language_with_its_repair(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            places = Places(*[Path(folder)] * 5, {})
            Image.new("RGB", (64, 64)).save(Path(folder) / "one.png")
            for language in LANGUAGES:
                call = Call(language, "page", places, mock.Mock())
                paper = sheets.new(call, "one")
                sheets.add(call, paper.id, card="", choice="", picture="one.png", state="done", width=64, height=64)
                with mock.patch.object(first_part, "missing", return_value=[{"name": "depth.safetensors", "bytes": 1_300_000_000}]):
                    answer = operations.run("take_lamp", {"sheet": paper.id}, call)
                self.assertEqual(answer["trouble"]["code"], "model_missing", answer)
                self.assertIn("Depth Anything 3", answer["trouble"]["say"], "people know a model by its name, not by its file")
                self.assertEqual(answer["trouble"]["repairs"][0]["do"], "get_ready")


class FeelingTest(unittest.TestCase):
    def test_forms_that_were_cleared_away_are_felt_anew_and_work_that_leaves_none_says_so(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            comfy = mock.Mock()
            comfy.get.side_effect = lambda path, *_: {path.rpartition("/")[2]: {"status": {"messages": [["execution_success", {}]]}}}
            call = Call("en", "page", Places(*[Path(folder)] * 5, {}), mock.Mock(return_value=comfy))
            Image.new("RGB", (64, 64)).save(Path(folder) / "one.png")
            paper = sheets.new(call, "one")
            sheets.add(call, paper.id, card="", choice="", picture="one.png", state="done", width=64, height=64)
            with mock.patch.object(first_part, "missing", return_value=[]), mock.patch.object(first_part, "as_comfy_names", side_effect=lambda _call, _model, graph: graph), \
                    mock.patch.object(Call, "running", return_value=comfy), mock.patch.object(desk, "loadable", return_value="one.png"):
                answers = [operations.run("take_lamp", {"sheet": paper.id, "wait": True}, call) for _ in range(2)]
            self.assertEqual([answer["trouble"]["code"] for answer in answers], ["forms_gone"] * 2, answers)
            first, second = (asked.args[1]["prompt"] for asked in comfy.post.call_args_list)
            self.assertNotEqual(first, second, "ComfyUI answers a graph it knows from memory and writes nothing")


ON_THE_CARD = """<!doctype html><meta charset=utf-8><body><script type=module>
%s
const { width, height, picture, forms, lamps } = %s
const bytes = text => Uint8Array.from(atob(text), letter => letter.charCodeAt(0))
try {
  const canvas = Object.assign(document.createElement('canvas'), { width, height })
  const lit = new Lit(canvas)
  lit.picture(new ImageData(new Uint8ClampedArray(bytes(picture)), width, height), width, height)
  lit.forms(await readForms(new Response(new Blob([bytes(forms)]).stream().pipeThrough(new DecompressionStream('deflate')))))
  lit.relief = 1
  const gl = canvas.getContext('webgl2'), seen = []
  for (const [some, far] of lamps.flatMap(some => [[some, false], [some, true]])) {
    lit.draw(some, far)
    const pixels = new Uint8Array(width * height * 4)
    gl.readPixels(0, 0, width, height, gl.RGBA, gl.UNSIGNED_BYTE, pixels)
    let text = ''
    for (const byte of pixels) text += String.fromCharCode(byte)
    seen.push(btoa(text))
  }
  document.body.textContent = 'SEEN' + seen.join(' ') + 'END'
} catch (error) { document.body.textContent = 'SEENfailed: ' + error.message + 'END' }
</script>"""


def on_the_graphics_card(picture: np.ndarray, found: Forms, lamp_sets: list[tuple[Lamp, ...]]) -> list[np.ndarray]:
    """The same picture, lit by the page's own rule in a browser."""
    none_here = posters.BrowserNotFound if posters else Trouble
    try:
        browser = posters.find_browser()
    except none_here:
        raise unittest.SkipTest("no Edge or Chrome on this computer, so the page's rule cannot be tried") from None
    height, width = picture.shape[:2]
    rgba = np.dstack([(picture * 255).round().astype(np.uint8), np.full((height, width), 255, np.uint8)])
    with ForNow() as folder:
        store.write(Path(folder), "ab", found)
        given = {
            "width": width, "height": height, "picture": base64.b64encode(rgba.tobytes()).decode(),
            "forms": base64.b64encode(store.path_of(Path(folder), "ab").read_bytes()).decode(), "lamps": [lamps.told(some) for some in lamp_sets],
        }
        page = Path(folder) / "page.html"
        page.write_text(ON_THE_CARD % ((PAGE / "shade.js").read_text("utf-8").replace("export ", ""), json.dumps(given)), "utf-8")
        flags = ["--headless=new", "--no-first-run", "--disable-extensions", "--enable-unsafe-swiftshader", "--use-angle=swiftshader", "--virtual-time-budget=60000", f"--user-data-dir={folder}/browser", "--dump-dom"]
        told = subprocess.run([str(browser), *posters.SYSTEM_FLAGS, *flags, page.as_uri()], capture_output=True, timeout=240).stdout.decode("utf-8", "replace")
    said = told.partition("SEEN")[2].partition("END")[0]
    if not said or said.startswith("failed"):
        raise AssertionError(f"the browser drew nothing: {said or told[-400:]}")
    return [np.frombuffer(base64.b64decode(one), np.uint8).reshape(height, width, 4)[::-1, :, :3] for one in said.split(" ")]


class ImportTest(unittest.TestCase):
    def test_a_terminal_call_does_not_wait_for_numpy(self) -> None:
        asked = "import sys; sys.path.insert(0, sys.argv[1]); import underlight.light; print('numpy' in sys.modules)"
        done = subprocess.run([sys.executable, "-B", "-s", "-c", asked, str(Path(__file__).resolve().parents[2])], capture_output=True, text=True)
        self.assertEqual(done.stdout.strip(), "False", done.stderr)


class TheTwoRulesTest(unittest.TestCase):
    def test_the_page_shows_what_the_picture_becomes(self) -> None:
        picture, depth = ball_before_the_sky()
        found = forms(picture, depth)
        sets = [(Lamp(),), (Lamp(x=0.9, y=0.1, front=-0.6, strength=1, warm=-0.8, hard=1),), (Lamp(hard=0.9), Lamp(x=1.1, front=-0.3, strength=0.6, warm=-0.5))]
        for (some, far), seen in zip([(some, far) for some in sets for far in (False, True)], on_the_graphics_card(picture, found, sets)):
            made = (shade.lit(picture, found, some, far) * 255).round()
            apart = np.abs(made - seen)
            self.assertLess(apart.mean(), 0.3)
            self.assertLessEqual(np.quantile(apart, 0.999), 2)


if __name__ == "__main__":
    unittest.main()
