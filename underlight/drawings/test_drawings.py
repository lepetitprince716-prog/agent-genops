from __future__ import annotations

import base64
import importlib.util
import io
import json
import re
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from underlight.cards import drawing as making
from underlight.cards import shelf
from underlight.circle import pixels
from underlight.drawings import desk, files, kept, redrawn, strokes_svg
from underlight.drawings.laid import Laid
from underlight.flats.areas import enlarged, find_areas
from underlight.hub import Trouble, jobs, places, settings, sheets
from underlight.hub.call import Call
from underlight.layers import read_psd
from underlight.models import catalogue

NODES = json.loads((Path(__file__).parent / "captured" / "object_info.json").read_text(encoding="utf-8"))
for beside in ("change", "cards"):
    NODES |= json.loads((places.PACK / beside / "captured" / "object_info.json").read_text(encoding="utf-8"))
BLUE = (40, 70, 200)


def house(size: int = 400, paper: tuple[int, ...] = (238, 232, 220), ink: tuple[int, ...] = BLUE) -> Image.Image:
    """A square house with a door, in blue crayon on yellowish paper."""
    image = Image.new("RGB", (size * 4, size * 4), paper)
    draw, unit = ImageDraw.Draw(image), size / 25
    for box in ((5, 8, 20, 21), (10, 14, 14, 21)):
        draw.rectangle([value * unit * 4 for value in box], outline=ink, width=round(unit * 2))
    return image.resize((size, size), Image.Resampling.LANCZOS)


class OnTheDesk(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        for name in ("input", "output"):
            (self.root / name).mkdir()
        self.comfy = mock.Mock()
        self.comfy.get.side_effect = lambda path: {kind: NODES[kind]} if (kind := path.removeprefix("/object_info/")) in NODES else {"devices": [{"name": "none"}]}
        self.call = Call("en", "page", places.Places(places.PACK, self.root, self.root / "user", self.root / "input", self.root / "output", {}), self.comfy)
        self.addCleanup(self.layers_are_written)

    def layers_are_written(self) -> None:
        import threading

        for thread in threading.enumerate():
            if thread.name == "underlight layers":
                thread.join(20)

    def bring(self, image: Image.Image, name: str = "mine.png") -> sheets.Sheet:
        image.save(self.root / "input" / name)
        return sheets.read(self.call, desk.bring_drawing(self.call, name).result["sheet"])

    def path(self, version: sheets.Version) -> Path:
        return self.root / "output" / version.picture

    def test_a_drawing_leaves_its_paper_and_keeps_its_colour(self) -> None:
        paper = self.bring(house())
        first, second = paper.versions
        self.assertEqual((second.source, paper.now), (first.id, "v2"))
        marks = pixels.read(files.clear_beside(self.path(second))).values
        self.assertEqual(marks[60, 60, 3], 0)
        self.assertFalse(marks[marks[..., 3] <= 1].any(), "colours under clear places would show the picture to whoever gets the lines")
        line = marks[200, 80]
        self.assertGreater(line[3], 200)
        self.assertGreater(int(line[2]), int(line[0]) + 90)
        self.assertEqual(np.asarray(Image.open(self.path(first)).convert("RGB")).tolist(), np.asarray(house()).tolist())

    def test_the_whole_photo_stays_when_it_is_wanted(self) -> None:
        house().save(self.root / "input" / "mine.png")
        lifted, whole = (desk.bring_drawing(self.call, "mine.png", whole=whole).result for whole in (False, True))
        self.assertEqual((lifted["version"], lifted["photo"]), ("v2", "v1"))
        self.assertEqual((whole["version"], "photo" in whole), ("v1", False))
        paper = sheets.read(self.call, whole["sheet"])
        self.assertEqual(np.asarray(Image.open(self.path(paper.version())).convert("RGB")).tolist(), np.asarray(house()).tolist())

    def test_a_picture_that_is_no_drawing_stays_as_it_is(self) -> None:
        down, across = np.mgrid[0:200, 0:300]
        photo = np.stack([across * 0.8, down * 1.2, 255 - across * 0.5], -1).clip(0, 255).astype(np.uint8)
        paper = self.bring(Image.fromarray(photo))
        self.assertEqual(len(paper.versions), 1)
        self.assertEqual(pixels.read(self.path(paper.version())).values.tolist(), photo.tolist())
        with self.assertRaises(Trouble) as told:
            desk.open_colours(self.call, paper.id, "v1")
        self.assertEqual((told.exception.code, told.exception.repairs[0].given["card"]), ("not_a_drawing", "picture_to_lines"))

    def test_a_colour_is_set_by_number_then_by_colour_and_the_lines_stay(self) -> None:
        paper = self.bring(house())
        areas = desk.colour_areas(self.call, sheet=paper.id).result["areas"]
        door = min(areas, key=lambda area: abs(area["at"][0] - 0.48) + abs(area["at"][1] - 0.7))["number"]
        desk.colour_areas(self.call, {str(door): "#c23a2e", "#ffffff": "#F4E9D8"}, sheet=paper.id)
        desk.colour_areas(self.call, {"#c23a2e": "#204060"}, sheet=paper.id)
        self.layers_are_written()
        coloured = sheets.read(self.call, paper.id).version()
        picture = np.asarray(Image.open(self.path(coloured)).convert("RGB"))
        self.assertEqual(picture[280, 192].tolist(), [0x20, 0x40, 0x60])
        self.assertEqual(picture[160, 200].tolist(), [0xF4, 0xE9, 0xD8])
        before = files.clear_beside(self.path(sheets.read(self.call, paper.id).version("v2"))).read_bytes()
        self.assertEqual(files.clear_beside(self.path(coloured)).read_bytes(), before)
        self.assertEqual([layer.name for layer in read_psd(self.path(coloured).with_suffix(".psd")).layers], ["Flats", "Lines"])
        self.assertIn(self.path(coloured).with_suffix(".psd").name, [Path(piece.file).name for piece in coloured.pieces])

    def open_house(self, gap: int) -> sheets.Sheet:
        """The right wall of the house is missing `gap` pixels in the middle."""
        image = house()
        image.paste((238, 232, 220), (310, 220 - gap // 2, 330, 220 + gap // 2))
        return self.bring(image)

    def at(self, sheet: str, x: int, y: int) -> int:
        version = sheets.read(self.call, sheet).version()
        return int(kept.read(self.path(version))[0].labels[y, x])

    def test_an_open_outline_is_closed_by_itself_or_by_a_line(self) -> None:
        paper = self.open_house(14)
        desk.colour_areas(self.call, sheet=paper.id)
        self.assertNotEqual(self.at(paper.id, 270, 200), self.at(paper.id, 370, 200))
        paper = self.open_house(120)
        desk.colour_areas(self.call, sheet=paper.id)
        self.assertEqual(self.at(paper.id, 270, 200), self.at(paper.id, 370, 200))
        page = desk.open_colours(self.call, paper.id, "v2", close=[[0.8, 0.41], [0.8, 0.45]]).result
        self.assertFalse(page["divided"])
        page = desk.open_colours(self.call, paper.id, "v2", close=[[0.8, 0.42], [0.79, 0.68]]).result
        self.assertTrue(page["divided"])
        body = self.at(paper.id, 270, 200)
        self.assertNotEqual(body, self.at(paper.id, 370, 200))
        desk.colour_areas(self.call, {str(body): "#c23a2e"}, sheet=paper.id)
        picture = np.asarray(Image.open(self.path(sheets.read(self.call, paper.id).version())).convert("RGB"))
        self.assertEqual((picture[200, 270].tolist(), picture[200, 370].tolist()), ([0xC2, 0x3A, 0x2E], [255, 255, 255]))
        with self.assertRaises(Trouble) as told:
            desk.colour_areas(self.call, close=[[[0.5, 7]]], sheet=paper.id)
        self.assertEqual(told.exception.code, "wrong_line")

    def test_what_cannot_be_coloured_is_said(self) -> None:
        paper = self.bring(house())
        for given, code in (({"77": "#ffffff"}, "unknown_area"), ({"1": "blue"}, "wrong_chart")):
            with self.assertRaises(Trouble) as told:
                desk.colour_areas(self.call, given, sheet=paper.id)
            self.assertEqual(told.exception.code, code)

    def test_the_page_reaches_only_the_input_folder(self) -> None:
        house().save(self.root / "outside.png")
        with self.assertRaises(Trouble):
            desk.bring_drawing(self.call, str(self.root / "outside.png"))

    def test_the_cards_send_the_lines_and_never_a_coloured_picture(self) -> None:
        paper = self.bring(house())
        desk.colour_areas(self.call, {"1": "#c23a2e"}, sheet=paper.id)
        with mock.patch.object(jobs, "start") as start, mock.patch.object(making, "missing", return_value=[]):
            making.make(self.call, "a red house", card="flat_colours", model="words", sheet=paper.id, settings={"strength": 0.6, "palette": "#c23a2e #f4e9d8", "seed": 5})
            making.make(self.call, "ink", card="picture_to_lines", model="photo", sheet=paper.id, settings={"picture": "v2", "detail": 0.3})
        said = [[value for node in call.args[1].values() for value in node["inputs"].values()] for call in start.call_args_list]
        for value in (f"underlight/drawing-{paper.id}.png [output]", 0.6, 5, "#c23a2e #f4e9d8"):
            self.assertIn(value, said[0])
        self.assertIn(0.3, said[1])

    def test_only_a_drawing_in_lines_gives_its_own_lines(self) -> None:
        across, down = np.meshgrid(np.linspace(0, 1, 600), np.linspace(0, 1, 400))
        busy = Image.fromarray((np.stack([60 + 170 * across, 90 + 110 * down, 190 - 120 * across], 2)).astype(np.uint8))
        for at in range(20, 580, 40):
            ImageDraw.Draw(busy).line((at, 20, at, 380), fill="black", width=3)
        tinted = Image.new("RGB", (600, 400), (150, 180, 200))
        for at in range(20, 580, 40):
            ImageDraw.Draw(tinted).line((at, 20, at, 380), fill="black", width=3)
        cake = Image.new("RGB", (600, 400), "white")
        for at, colour in ((120, (190, 120, 60)), (190, (240, 200, 90)), (260, (150, 40, 60))):
            ImageDraw.Draw(cake).rectangle((150, at, 450, at + 60), fill=colour)
        for name, picture, way in (("a photo full of straight things", busy, "photo"), ("a cake before a white wall", cake, "photo"), ("ink on paper", house(), "drawn"), ("ink on tinted paper", tinted, "drawn")):
            with self.subTest(name), mock.patch.object(jobs, "start"), mock.patch("underlight.models.missing", return_value=[{"name": "a model"}]):
                picture.save(self.root / "input" / "seen.png")
                paper = desk.bring_drawing(self.call, "seen.png", whole=True).result["sheet"]
                self.assertEqual(desk.way_to_lines(self.call, paper, "v1").result["model"], way)
                making.make(self.call, card="picture_to_lines", sheet=paper)
                self.assertEqual(sheets.read(self.call, paper).version().choice, way)

    def test_the_model_that_closes_its_lines_comes_first_and_draws_a_painting_where_it_is(self) -> None:
        self.assertEqual(shelf.card("picture_to_lines").choices[0].id, "klein")
        paper = self.bring(Image.fromarray(np.random.default_rng(1).integers(0, 255, (300, 400, 3), np.uint8)), "busy.png")
        with mock.patch("underlight.models.missing", return_value=[]), mock.patch("underlight.models.fit", return_value="good"):
            self.assertEqual(desk.way_to_lines(self.call, paper.id, "v1").result["model"], "klein")

    def test_what_an_ai_leaves_unsaid_stands_there_in_the_language_of_the_page(self) -> None:
        paper = self.bring(house())
        settings.change(self.call, "desk", language="ko")
        with mock.patch.object(jobs, "start"):
            making.make(replace(self.call, door="chat"), card="picture_to_lines", model="photo", sheet=paper.id, settings={"picture": "v1"})
        self.assertEqual(sheets.read(self.call, paper.id).version().idea, "선화로 바꾸기")

    def test_other_lines_come_from_the_picture_again_and_not_from_the_lines(self) -> None:
        paper = self.bring(Image.fromarray((np.mgrid[:300, :400][1][..., None] / 2 + (20, 30, 40)).astype(np.uint8)), "soft.png")
        with mock.patch.object(jobs, "start") as start:
            for detail in (0.5, 0.9):
                made = making.make(self.call, card="picture_to_lines", model="photo", sheet=paper.id, settings={"detail": detail}).result["version"]
                version = sheets.read(self.call, paper.id).version(made)
                files.keep(self.root / "output" / "lines.png", files.Drawing(np.zeros((300, 400, 4), np.float32)))
                sheets.change(self.call, paper.id, made, state="done", picture="lines.png")
                self.assertEqual((version.settings["picture"], version.source), ("v1", "v1"))
        said = [node["inputs"].get("image") for call in start.call_args_list for node in call.args[1].values() if node["class_type"] == "LoadImage"]
        self.assertEqual(said[0], said[1])
        self.assertNotEqual(desk.way_to_lines(self.call, paper.id, made).result["model"], "drawn")

    def test_both_rulers_reach_every_way_to_lines(self) -> None:
        card = shelf.card("picture_to_lines")
        for choice in card.choices:
            low, high = (json.dumps(card.graph(choice, {**card.settings({}, choice), "detail": value, "weight": value})) for value in (0.1, 0.9))
            self.assertEqual((low.count("0.1"), high.count("0.9")), (2, 2), choice.id)

    def test_what_a_model_drew_lies_on_the_picture_to_the_pixel(self) -> None:
        def ring(size: tuple[int, int], shift: float, **colours: int) -> np.ndarray:
            big = Image.new("RGB", (size[0] * 4, size[1] * 4), (colours["ground"],) * 3)
            across, down = size[0] * 4, size[1] * 4
            ImageDraw.Draw(big).ellipse((across * (0.3 + shift), down * 0.2, across * (0.7 + shift), down * 0.8), outline=(colours["line"],) * 3, fill=(colours["fill"],) * 3, width=10)
            ImageDraw.Draw(big).rectangle((across * (0.05 + shift), down * 0.1, across * (0.2 + shift), down * 0.4), outline=(colours["line"],) * 3, fill=(colours["fill"],) * 3, width=10)
            return np.asarray(big.resize(size, Image.Resampling.LANCZOS), np.float32) / 255

        photo, drawn = ring((901, 603), 0, ground=60, fill=190, line=190), ring((1248, 832), 0.006, ground=255, fill=255, line=10)
        cover = redrawn.ink_over(photo, drawn)
        self.assertEqual(cover.shape, (603, 901))
        self.assertLess(abs(float(np.flatnonzero(cover[301, :450] > 0.5).mean()) - 901 * 0.3), 2.5)
        self.assertEqual(float(redrawn.ink_over(photo, np.ones((832, 1248, 3), np.float32)).max()), 0)

    def test_a_photo_is_drawn_anew_where_the_model_for_it_lies(self) -> None:
        across = np.mgrid[:300, :400][1][..., None] / 2 + (20, 30, 40)
        paper = self.bring(Image.fromarray(across.astype(np.uint8)), "soft.png")
        for lacks, how, way in (([], "good", "klein"), ([{"name": "a model"}], "good", "photo"), ([], "card", "photo")):
            with self.subTest(way=way, how=how), mock.patch("underlight.models.missing", return_value=lacks), mock.patch("underlight.models.fit", return_value=how):
                self.assertEqual(desk.way_to_lines(self.call, paper.id, "v1").result["model"], way)

    def test_the_model_that_draws_anew_hears_how_much_to_draw(self) -> None:
        self.assertEqual(len({redrawn.asked(detail) for detail in (0, 0.5, 1)}), 3)
        self.assertEqual(redrawn.model_size(4000, 3000), (1184, 880))

    def test_words_the_model_cannot_read_are_put_into_english_and_never_end_in_a_drawing_without_a_model(self) -> None:
        paper = self.bring(house())
        with mock.patch.object(jobs, "start") as start, mock.patch.object(making, "missing", return_value=[]):
            making.make(self.call, "红色的房子", card="flat_colours", sheet=paper.id)
        self.assertIn("红色的房子", [node["inputs"].get("sentence") for node in start.call_args.args[1].values()])
        self.assertEqual(sheets.read(self.call, paper.id).version().choice, "words")

    def test_another_picture_gives_its_colours_without_words_and_stays_with_them(self) -> None:
        paper, other = self.bring(house()), self.bring(Image.new("RGB", (90, 90), "#1e3ca0"), "blue.png")
        with mock.patch.object(jobs, "start") as start, mock.patch.object(making, "missing", return_value=[]):
            making.make(self.call, card="colours_from", sheet=paper.id, settings={"like": other.id})
        graph = start.call_args.args[1]
        given = {node["class_type"]: node["inputs"] for node in graph.values()}
        self.assertIn(other.id, given["UnderlightExample"]["picture"])
        self.assertIn(paper.id, given["LoadImage"]["image"])
        version = sheets.read(self.call, paper.id).version()
        self.assertEqual((version.card, version.choice), ("flat_colours", "picture"))
        self.assertLess(given["UnderlightExample"]["megapixels"], 0.1, "larger, and its people and flowers come into the figure")
        self.assertIs(given["UnderlightFlats"]["ground"], False)
        self.assertEqual(graph[given["UnderlightFlats"]["like"][0]]["class_type"], "UnderlightExample")

    def test_files_that_only_other_cards_load_do_not_stop_it(self) -> None:
        paper, other = self.bring(house()), self.bring(Image.new("RGB", (90, 90), "#1e3ca0"), "blue.png")
        lying = catalogue()["files"]
        for absent, starts in ((["find-hands", "drawn-or-photo"], True), (["flux2-vae", "find-hands"], False)):
            with self.subTest(absent=absent), mock.patch.object(jobs, "start") as start, mock.patch.object(making, "fit", return_value="good"), mock.patch.object(making, "missing", return_value=[lying[file] for file in absent]):
                if starts:
                    making.make(self.call, card="flat_colours", model="picture", sheet=paper.id, settings={"like": other.id})
                else:
                    with self.assertRaises(Trouble) as told:
                        making.make(self.call, card="flat_colours", model="picture", sheet=paper.id, settings={"like": other.id})
                    self.assertEqual(told.exception.facts["files"], lying["flux2-vae"]["name"])
                self.assertEqual(start.called, starts)

    def test_every_setting_it_offers_reaches_the_graph(self) -> None:
        card = shelf.card("flat_colours")
        for choice in card.choices:
            bound = card.recipe(choice)["bind"]
            for control in card.controls:
                if choice.model and control.is_for(choice):
                    self.assertIn(control.id, bound, choice.id)

    def test_a_painted_background_stays_when_it_is_wanted_and_always_after_words(self) -> None:
        paper, other = self.bring(house()), self.bring(Image.new("RGB", (90, 90), "#1e3ca0"), "blue.png")
        with mock.patch.object(jobs, "start") as start, mock.patch.object(making, "missing", return_value=[]):
            making.make(self.call, card="flat_colours", model="picture", sheet=paper.id, settings={"like": other.id, "ground": True})
            making.make(self.call, "a red house, blue sky", card="flat_colours", model="words", sheet=paper.id)
        for call in start.call_args_list:
            flats, = (node["inputs"] for node in call.args[1].values() if node["class_type"] == "UnderlightFlats")
            self.assertIs(flats["ground"], True)

    def test_a_photo_becomes_lines_as_a_photo_and_a_drawing_as_a_drawing(self) -> None:
        down, across = np.mgrid[:400, :600]
        beach = np.where(np.hypot(down - 200, across - 300)[..., None] < 90, (150, 115, 80), (168, 171, 174)).astype(np.uint8)
        for picture, way in ((Image.fromarray(beach).filter(ImageFilter.GaussianBlur(1.5)), "photo"), (house(), "drawn")):
            with self.subTest(way), mock.patch.object(jobs, "start"):
                paper = self.bring(picture, f"{way}.png")
                making.make(self.call, "ink", card="picture_to_lines", sheet=paper.id)
                self.assertEqual(sheets.read(self.call, paper.id).version().choice, way)
                self.assertEqual(desk.way_to_lines(self.call, paper.id, "v1").result["model"], way)

    def test_words_never_become_a_picture_to_look_at(self) -> None:
        paper = self.bring(house())
        with mock.patch.object(jobs, "start"), mock.patch.object(making, "missing", return_value=[]):
            making.make(self.call, "a red house", card="flat_colours", sheet=paper.id)
        self.assertEqual(sheets.read(self.call, paper.id).version().choice, "words")

    def test_the_colours_of_another_picture_become_the_palette(self) -> None:
        stripes = np.zeros((90, 90, 3), np.uint8)
        stripes[:30], stripes[30:60], stripes[60:] = (200, 40, 30), (30, 60, 160), (240, 230, 200)
        other = self.bring(Image.fromarray(stripes), "stripes.png")
        taken = desk._palette(self.call, other, "palette", other.id)
        self.assertEqual(set(taken.values["palette"].split()), {"#c8281e", "#1e3ca0", "#f0e6c8"})


class Files(unittest.TestCase):
    def test_the_graph_loads_the_files_that_get_ready_downloads(self) -> None:
        card = shelf.card("flat_colours")
        loaded = {value for node in card.graph(card.choice("words"), {}).values() for value in node["inputs"].values() if isinstance(value, str) and value.endswith(".safetensors")}
        self.assertEqual(loaded, {catalogue()["files"][file]["name"] for file in catalogue()["bundles"][card.choice("words").model]["files"]})

    def test_flats_with_shadows_come_back_as_they_were_kept(self) -> None:
        marks = np.zeros((90, 120, 4), np.float32)
        marks[20:70, [30, 31, 80, 81], 3] = marks[[20, 21, 68, 69], 30:82, 3] = 1
        guide = np.full((90, 120, 3), 0.9, np.float32)
        guide[22:68, 32:80] = (0.7, 0.2, 0.1)
        guide[50:68, 32:80] = (0.42, 0.12, 0.06)
        from underlight.flats import shade

        areas = find_areas(marks, guide)
        laid = Laid(files.Drawing(marks), areas, shade(guide, areas.picture(), marks[..., 3]), True)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "a.png"
            laid.save(path)
            again, shadow = kept.read(path)
            names = [(layer.name, layer.blend) for layer in read_psd(path.with_suffix(".psd")).layers]
        self.assertEqual((again.labels.tolist(), again.colours[1:].tolist()), (areas.labels.tolist(), areas.colours[1:].tolist()))
        self.assertEqual(shadow.shadow.shape, (90, 120, 3))
        self.assertEqual(names, [("Flats", "normal"), ("Shadow", "multiply"), ("Light", "screen"), ("Lines", "normal")])

    @unittest.skipUnless(importlib.util.find_spec("av"), "PyAV reads 16 bits, and ComfyUI brings it")
    def test_sixteen_bits_stay_sixteen(self) -> None:
        rng = np.random.default_rng(1)
        values = (np.asarray(house(), np.uint16) * 257 - rng.integers(0, 200, (400, 400, 3))).clip(0, 65535).astype(np.uint16)
        with tempfile.TemporaryDirectory() as folder:
            path, target = Path(folder) / "deep.png", Path(folder) / "out.png"
            pixels.write(path, pixels.Pixels(values))
            files.keep(target, files.drawing(path))
            self.assertEqual([pixels.read(one).values.dtype for one in (target, files.clear_beside(target))], [np.uint16] * 2)

    def test_a_file_that_does_not_tell_its_dots_per_inch_gets_its_layers_too(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            for name, said in (("a.tif", {}), ("b.png", {"dpi": (0, 0)}), ("c.jpg", {"dpi": (1, 1)}), ("d.tif", {"dpi": (600, 600)})):
                with self.subTest(name):
                    path, target = Path(folder) / name, Path(folder) / "out.png"
                    house(100).save(path, **said)
                    drawn = files.drawing(path)
                    Laid(drawn, find_areas(drawn.marks)).save(target)
                    self.assertEqual(round(read_psd(target.with_suffix(".psd")).dpi), 600 if name == "d.tif" else 300)

    def test_areas_grow_smoothly(self) -> None:
        down, across = np.mgrid[0:60, 0:60]
        large = enlarged((across > down).astype(np.int32) + 1, (600, 600))
        down, across = np.mgrid[0:600, 0:600]
        self.assertLess(((across > down) + 1 != large).mean(), 0.012)

    def test_strokes_follow_the_middle_and_the_width_of_a_line(self) -> None:
        cover = np.zeros((100, 200), np.float32)
        cover[47:53, 20:180] = 1
        drawn = strokes_svg.svg(cover)
        self.assertEqual(drawn.count("<path"), 1)
        x, y = map(float, re.search(r'd="M([\d.]+) ([\d.]+)', drawn).groups())
        self.assertLess(abs(y - 49.5) + min(abs(x - 20), abs(x - 180)), 6)
        self.assertLess(abs(float(re.search(r'stroke-width="([\d.]+)"', drawn)[1]) - 6), 1)

    def test_strokes_go_straight_into_a_corner_and_on_along_a_curve(self) -> None:
        drawn = Image.new("L", (300, 300))
        ImageDraw.Draw(drawn).rectangle((50, 50, 249, 249), outline=255, width=4)
        ImageDraw.Draw(drawn).ellipse((90, 90, 209, 209), outline=255, width=4)
        cover = np.asarray(drawn, np.float32) / 255
        for x, y in along(strokes_svg.svg(cover)):
            self.assertTrue(cover[int(y), int(x)], f"a stroke leaves its line at {x:.0f}, {y:.0f}")

    def test_strokes_hold_every_dot(self) -> None:
        for wide in range(2, 13):
            cover = np.zeros((40, 40), np.float32)
            down, across = np.mgrid[:40, :40] - (19.5 - wide % 2 / 2)
            cover[np.hypot(down, across) <= wide / 2] = 1
            with self.subTest(wide=wide):
                drawn = strokes_svg.svg(cover)
                self.assertEqual(drawn.count("<path"), 1)
                self.assertLess(np.abs(along(drawn) - 20).max(), 1.1)


def along(drawn: str) -> np.ndarray:
    """Points on the way of every stroke."""
    found = []
    for way in re.findall(r'<path d="([^"]+)"', drawn):
        points = np.array(re.findall(r"-?[\d.]+", way), float).reshape(-1, 2)
        share = np.linspace(0, 1, 9)[:, None]
        if "C" not in way:
            found += [a + share * (b - a) for a, b in zip(points, points[1:])]
        for at in range(0, len(points) - 1 if "C" in way else 0, 3):
            a, one, two, b = points[at:at + 4]
            found.append((1 - share) ** 3 * a + 3 * (1 - share) ** 2 * share * one + 3 * (1 - share) * share**2 * two + share**3 * b)
    return np.concatenate(found)


if __name__ == "__main__":
    unittest.main()
