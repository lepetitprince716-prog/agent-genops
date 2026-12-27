"""One file for each place: what is cut, what the words do, and what a copy for others gives away."""
import base64
import errno
import io
import re
import unittest
import zlib
from dataclasses import replace
from pathlib import Path
from unittest import mock

import numpy as np
import underlight.export.desk  # noqa: F401
import underlight.hub.table  # noqa: F401
from PIL import Image, ImageDraw
from PIL.PngImagePlugin import PngInfo
from underlight.drawings import desk as colouring, test_drawings
from underlight.cards.pretend import with_cards
from underlight.export import desk, press
from underlight.export.cut import cut, ground, whole, with_faces
from underlight.export.places import SHEET_EDGE, SHOWN, place_of, places, things
from underlight.export.test_export import cmyk_profile, screen_profile
from underlight.hub import Trouble, operations, pictures, saving, settings, sheets
from underlight.hub.test_pictures import Table, noise
from underlight.layers import read_psd
from underlight.poster.setting import Letters


def drawing(width=600, height=900, at=(420, 700)):
    """Even ground with one thing on it."""
    image = Image.new("RGB", (width, height), "#8fb0b8")
    ImageDraw.Draw(image).rectangle((at[0] - 50, at[1] - 50, at[0] + 50, at[1] + 50), fill="#a01818", outline="black", width=6)
    return image


def poster(tall=1500, blocks=((60, 60, 700, 200),), paper="", canvas=None):
    said = [{"role": "title" if n == 0 else "where", "words": f"Words {n}", "voice": "loud", "way": "across", "align": "left", "loud": n == 0, "ink": "#101010",
             "rows": [{"text": f"Words {n}", "size": b - t, "x": l, "y": b}], "box": (l, t, r, b)} for n, (l, t, r, b) in enumerate(blocks)]
    return {"look": "open", "voice": "loud", "script": "latin", "canvas": canvas or [1000, tall], "at": [0, 0], "tall": tall, "paper": paper, "blocks": said}


def letters(_call, composition, scale, _picture, _part=(0, 0, 1, 1)):
    """Blocks of ink instead of a browser."""
    made = []
    for block in composition["blocks"]:
        left, top, right, bottom = (round(side * scale) for side in block["box"])
        made.append(Letters(block["role"], block["words"], block["ink"], np.full((bottom - top, right - left), 255, np.uint8), left, top))
    return made


class Leaving(Table):
    def setUp(self):
        super().setUp()
        (self.home / "user" / "underlight" / "profiles").mkdir(parents=True)
        inks = cmyk_profile()
        path = self.home / "user" / "underlight" / "profiles" / "small.icc"
        path.write_bytes(inks)
        listed = {"url": "https://example.org/small.icc", "bytes": len(inks), "sha256": "", "registered_as": "TEST"}
        for name, value in (("_listed", lambda: listed), ("_letters", letters)):
            patch = mock.patch.object(desk, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        # The Python of a portable ComfyUI finds this one, and what an AI is to look at first would lie in the person's own temp folder.
        closed = mock.patch.dict("sys.modules", {"folder_paths": None})
        closed.start()
        self.addCleanup(closed.stop)
        desk._inks.clear()

    def saved(self, sheet, place, **more):
        answer = self.do("save_as", sheet=sheet, place=place, **{"cut_is_right": True, **more})
        self.assertTrue(answer["ok"], answer)
        return Path(answer["result"]["file"]), answer["result"]

    def lettered(self, composition, image=None):
        sheet = self.drawn(image or drawing(), idea="my secret idea")
        self.drawn(image or drawing(), sheet=sheet, idea="my secret idea", source="v1", settings={"poster": {"words": "Words", "shown": [composition]}})
        return sheet, sheets.change(self.call, sheet, "v2", card="lettering")

    def of_file(self, name, image, **more):
        """A sheet whose picture is this file."""
        sheet = self.drawn(drawing())
        image.save(self.call.places.output / name, **more)
        sheets.change(self.call, sheet, "v1", pieces=[sheets.Piece(name, "picture", {})], picture=name)
        return sheet

    def seen(self, sheet, place, **more):
        answer = operations.run("show_save", {"sheet": sheet, "place": place, **more}, self.call.__class__(self.call.language, "page", self.call.places, self.call.comfy))
        self.assertTrue(answer["ok"], answer)
        return answer["result"]

    def test_an_own_copy_of_a_clip_keeps_the_kind_of_file_it_is(self):
        clip = self.call.places.output / "brought.webm"
        clip.parent.mkdir(parents=True, exist_ok=True)
        clip.write_bytes(b"as it came")
        self.assertEqual(desk._film(clip, "mine"), (".webm", b"as it came"))

    def test_a_copy_for_others_tells_nothing_and_one_for_oneself_keeps_all(self):
        sheet = self.drawn(drawing(), idea="my secret idea")
        told = PngInfo()
        told.add_text("prompt", "my secret idea D:\\home")
        source = self.call.places.output / f"{sheet}-v1-0.png"
        drawing().save(source, pnginfo=told)
        mine, _ = self.saved(sheet, "mine")
        self.assertEqual(mine.read_bytes(), source.read_bytes())
        self.assertEqual(mine.stem, "my secret idea")
        for place in ("web", "phone", "square", "story", "banner", "a4"):
            file, _ = self.saved(sheet, place)
            self.assertNotIn("secret", file.name)
            body = file.read_bytes()
            for word in (b"secret", b"home", b"prompt", b"Exif"):
                self.assertNotIn(word, body, place)

    def test_every_screen_gets_its_own_size_and_keeps_what_the_picture_is_about(self):
        sheet = self.drawn(drawing())
        for place, size in (("phone", (1206, 2622)), ("square", (1080, 1080)), ("story", (1080, 1920)), ("banner", (1500, 500))):
            file, _ = self.saved(sheet, place)
            with Image.open(file) as image:
                self.assertEqual(image.size, size)
                pixels = np.asarray(image.convert("RGB")).astype(int)
            red = (pixels[..., 0] > 130) & (pixels[..., 1] < 60)
            share = red.sum() / (90 * 90 * (size[0] / 600 if place != "phone" and place != "story" else size[1] / 900) ** 2)
            self.assertGreater(share, 0.9, place)

    def test_a_picture_with_holes_stays_one_on_the_web_and_tells_nothing_of_what_lay_there(self):
        image = drawing().convert("RGBA")
        image.putalpha(Image.linear_gradient("L").resize(image.size))
        sheet = self.drawn(image)
        file, _ = self.saved(sheet, "web")
        self.assertEqual(file.suffix, ".png")
        now, before = np.asarray(Image.open(file)).astype(int), np.asarray(image).astype(int)
        holes = before[..., 3] <= 1
        self.assertTrue(holes.any() and before[holes].any())
        self.assertFalse(now[holes].any())
        np.testing.assert_array_equal(now[~holes][:, :3], before[~holes][:, :3])
        self.assertLessEqual(np.abs(now - before)[..., 3].max(), 1)
        self.assertEqual(self.saved(sheet, "square")[0].suffix, ".jpg")

    def test_a_picture_in_printing_inks_looks_as_its_own_profile_says(self):
        sheet = self.of_file("inks.tif", Image.new("CMYK", (9, 9), (255, 0, 0, 0)), icc_profile=cmyk_profile())
        with Image.open(self.saved(sheet, "web")[0]) as saved:
            np.testing.assert_allclose(saved.getpixel((4, 4)), (108, 255, 255), atol=6)

    def test_a_grey_picture_with_a_profile_keeps_its_tones(self):
        ramp = Image.fromarray(np.tile(np.arange(256, dtype=np.uint8), (16, 1)))
        ramp.info["icc_profile"] = screen_profile("Gray Gamma 1.8", 1.8, grey=True)
        file, _ = self.saved(self.drawn(ramp), "web")
        light = (np.arange(256) / 255) ** 1.8
        meant = 255 * np.where(light <= 0.0031308, 12.92 * light, 1.055 * light ** (1 / 2.4) - 0.055)
        self.assertLess(np.abs(np.asarray(Image.open(file).convert("RGB")).astype(float) - meant[None, :, None]).max(), 3)

    def test_the_person_puts_the_frame_elsewhere_and_a_chat_saves_it_there(self):
        sheet = self.drawn(drawing())
        first = self.seen(sheet, "square")
        self.assertGreater(first["room"][1], 0.4)
        top = self.seen(sheet, "square", at=[0, 0])
        self.assertEqual(top["window"][1], 0)
        file, _ = self.saved(sheet, "square")
        pixels = np.asarray(Image.open(file).convert("RGB")).astype(int)
        self.assertFalse(((pixels[..., 0] > 130) & (pixels[..., 1] < 60)).any())

    def test_the_bare_edge_of_a_print_goes_on_all_sides_or_stays_on_all(self):
        image = Image.new("RGB", (600, 900), "#f4efe0")
        image.paste(drawing(480, 740, at=(300, 560)), (60, 80))
        sheet = self.drawn(image)
        edge = lambda file: [np.abs(np.asarray(Image.open(file).convert("RGB")).astype(int)[at] - [244, 239, 224]).max() < 30 for at in ((8, slice(None)), (-8, slice(None)), (slice(None), 8), (slice(None), -8))]
        for place, bare in (("phone", False), ("square", False), ("web", True)):
            self.assertEqual(edge(self.saved(sheet, place)[0]), [bare] * 4, place)
        told = self.seen(sheet, "a4")
        self.assertAlmostEqual(told["window"][1], (1 - told["window"][3]) / 2, delta=0.005)

    def test_a_picture_without_a_bare_edge_goes_out_down_to_its_last_row(self):
        for size in ((300, 200), (208, 304)):
            with self.subTest(size):
                self.assertEqual(desk._about(np.asarray(drawing(*size, at=(100, 100)))).printed, (0, 0, 1, 1))
        file, told = self.saved(self.drawn(drawing(300, 200, at=(100, 100))), "3:2")
        self.assertEqual((Image.open(file).size, told.get("cut")), ((300, 200), None))

    def test_what_is_there_to_choose_is_told_before_the_picture_is_read(self):
        sheet = self.drawn(drawing())
        self.saved(sheet, "phone")
        with mock.patch.object(desk, "_laid_out", side_effect=AssertionError):
            self.assertEqual(self.seen(sheet, "")["place"], "phone")

    def test_a_file_is_named_in_the_language_of_its_poster(self):
        sheet, _ = self.lettered({**poster(blocks=((60, 700, 940, 900),)), "script": "hans"})
        self.assertEqual(self.saved(sheet, "square")[0].name, "Words 0 方图.jpg")

    def test_what_was_used_last_comes_first(self):
        sheet = self.drawn(drawing())
        self.assertEqual(self.seen(sheet, "")["place"], "mine")
        self.saved(sheet, "story")
        self.assertEqual(self.seen(sheet, "")["place"], "story")
        self.assertEqual([one["id"] for one in self.seen(sheet, "")["places"]], list(SHOWN))

    def test_words_are_moved_with_the_frame_or_set_anew_but_never_cut(self):
        sheet, _ = self.lettered(poster(blocks=((60, 700, 940, 900),)))
        _, told = self.saved(sheet, "square")
        self.assertNotIn("words", told)
        wide = poster(blocks=((60, 40, 940, 200), (60, 1300, 500, 1400)))
        sheet, _ = self.lettered(wide)
        anew = {**poster(tall=1000, blocks=((60, 60, 400, 200),)), "voice": "book"}
        with mock.patch.object(desk, "_set_anew", side_effect=lambda call, picture, composition, windows, *_, **__: (next(iter(windows)), anew)) as asked:
            file, told = self.saved(sheet, "square")
        self.assertEqual(told["words"], "set again for this shape")
        left, top, right, bottom = next(iter(asked.call_args.args[3]))
        self.assertAlmostEqual((right - left) * 600, (bottom - top) * 900, delta=1)
        pixels = np.asarray(Image.open(file).convert("RGB")).astype(int)
        self.assertLess(pixels[70:210, 70:425].max(), 60)
        self.assertGreater(((pixels[..., 0] > 130) & (pixels[..., 1] < 60)).sum(), 20000)

    def on_paper(self, width=900, height=600):
        tall = round(1000 * height / width, 2)
        composition = {**poster(tall=tall, canvas=[1000, tall + 560], paper="#4350a6", blocks=((60, tall + 60, 940, tall + 300), (60, tall + 400, 500, tall + 480))), "look": "sheet"}
        for block in composition["blocks"]:
            block["ink"] = "#fdeff0"
        return composition, self.lettered(composition, drawing(width, height, at=(width - 60, 300)))[0]

    def test_a_poster_on_paper_keeps_its_colour_and_its_whole_picture_in_another_shape(self):
        composition, sheet = self.on_paper()
        def best(tries, words, fonts, *, paper, **_):
            asked.append((tries, paper))
            wide, high = tries[0]["sheet"]
            return 0, {**composition, "canvas": [wide, high], "paper": paper or "#c02c50", "blocks": [{**block, "ink": "#101010"} for block in composition["blocks"]]}
        for place in ("a3", "story", "banner"):
            asked = []
            desk._anew.cache_clear()
            with self.subTest(place), mock.patch("underlight.poster.setting.propose_for", side_effect=best), mock.patch.object(desk, "_reach", return_value=(60, 700, 940, 1100)), mock.patch.object(desk, "_flat", wraps=desk._flat) as laid, mock.patch("underlight.poster.compositions.read", side_effect=lambda given: given):
                _, told = self.saved(sheet, place)
                self.assertEqual((len(asked[0][0]), asked[0][1]), (1, "#4350a6"))
                self.assertNotIn("cut", told)
                self.assertNotIn("paper", told)
                if laid.called:
                    layout = laid.call_args.args[2]
                    self.assertEqual({block["ink"] for block in layout.composition["blocks"]}, {"#fdeff0"})

    def test_a_picture_in_the_corner_of_its_paper_stays_there_on_a_sheet_that_stands(self):
        composition = {**poster(tall=1500, canvas=[1470, 2340], paper="#4350a6", blocks=((60, 60, 1400, 500),)), "look": "sheet", "at": [470, 840]}
        asked = []
        desk._anew.cache_clear()
        with mock.patch("underlight.poster.setting.propose_for", side_effect=lambda tries, *_, **__: asked.append([one["sheet"] for one in tries])):
            desk._set_anew(self.call, np.zeros((900, 600, 3), np.uint8), composition, {(0, 0, 1, 1): 0.0}, {(0, 0, 1, 1): 0.0}, 210 / 297)
        self.assertTrue(asked[0])
        for wide, high in asked[0]:
            self.assertGreater(wide, 1300)
            self.assertGreater(high, 1.2 * 1500)

    def test_a_cut_goes_through_no_head(self):
        weight = np.ones((60, 40))
        weight[40:, 10:30] = 20
        head = (0.4, 0.2, 0.6, 0.3)
        for aspect in (3, 2):
            left, top, right, bottom = cut(whole(600, 900), aspect, with_faces(weight, [head])).frame
            with self.subTest(aspect):
                self.assertLess(top, 0.2 * 1500)
                self.assertGreater(bottom, 0.3 * 1500)
                self.assertGreater(cut(whole(600, 900), aspect, weight).frame[1], 0.3 * 1500)
        self.assertIs(with_faces(weight, []), weight)

    def test_a_strip_beside_a_picture_stays_one_on_a_sheet_that_stands(self):
        composition = {**poster(tall=1500, canvas=[1400, 1500], paper="#4350a6", blocks=((1060, 60, 1340, 700),)), "look": "spine"}
        weight = np.full((60, 40), 1e-3)
        weight[20:50, 5:25] = 1
        asked = []
        cut(whole(600, 900, composition), 210 / 297, weight, ink=[(1060, 60, 1340, 700)], set_anew=lambda windows, papered: asked.append(papered))
        full_height = [part for part in asked[0] if part[3] - part[1] == 1 and part[2] - part[0] < 1]
        self.assertEqual(len(full_height), 1)
        self.assertLess(full_height[0][0], 5 / 40)
        self.assertGreater(full_height[0][2], 25 / 40)

    def test_a_chat_hears_and_sees_what_a_new_shape_did(self):
        composition, sheet = self.on_paper()
        temp = self.call.places.output.parent / "temp"
        anew = {**poster(tall=1000, blocks=((60, 60, 400, 200),)), "paper": "#c02c50", "canvas": [1000, 1414], "tall": 1111}
        with mock.patch.dict("sys.modules", {"folder_paths": mock.Mock(get_temp_directory=lambda: str(temp))}), mock.patch.object(desk, "_set_anew", return_value=((0.2, 0, 0.8, 1), anew)), mock.patch.object(desk, "_reach", return_value=(60, 700, 940, 1100)):
            _, told = self.saved(sheet, "a3")
        self.assertEqual(told["paper"], "#c02c50 under the words instead of #4350a6")
        self.assertEqual(told["cut"], "60% of the picture is on it")
        self.assertTrue((temp / told["pictures"][0]["path"].partition("filename=")[2].partition("&")[0]).is_file())
        self.assertNotIn("pictures", self.saved(self.drawn(drawing(2480, 3508)), "a4")[1])

    def test_a_shape_keeps_the_pixels_and_lies_as_it_was_said(self):
        sheet = self.drawn(drawing())
        for said, size, name in (("16:9", (600, 338), "Picture 16x9.jpg"), ("3:4", (600, 800), "Picture 3x4.jpg"), ("1.5：1", (600, 400), "Picture 1.5x1.jpg")):
            file, told = self.saved(sheet, said)
            self.assertEqual((Image.open(file).size, file.name, told["size"]), (size, name, "%d x %d px" % size))
            self.assertNotIn("soft", told)
        self.assertEqual(self.seen(sheet, "16:9")["size"], [600, 338])
        self.assertEqual([place_of(said) for said in ("0:1", "40:1", "16:9 photo", ":", "1:")], [None] * 5)

    def test_the_words_of_a_poster_are_set_anew_for_a_shape(self):
        sheet, _ = self.lettered(poster(blocks=((60, 40, 940, 200), (60, 1300, 500, 1400))))
        anew = poster(tall=round(1000 * 9 / 16, 2), blocks=((60, 60, 400, 200),))
        with mock.patch.object(desk, "_set_anew", side_effect=lambda call, picture, composition, windows, *_, **__: (next(iter(windows)), anew)):
            file, told = self.saved(sheet, "16:9")
        self.assertEqual((Image.open(file).size, told["words"]), ((600, 338), "set again for this shape"))
        self.assertLess(np.asarray(Image.open(file).convert("RGB"))[40:115, 40:235].max(), 60)

    def test_a_chat_sees_a_cut_before_there_is_a_file(self):
        sheet, temp, folder = self.drawn(drawing()), self.call.places.output.parent / "temp", self.home / "Pictures"
        with mock.patch.dict("sys.modules", {"folder_paths": mock.Mock(get_temp_directory=lambda: str(temp))}):
            first = self.do("save_as", sheet=sheet, place="16:9")
            self.assertEqual((first["result"]["saved"], len(first["result"]["pictures"]), list(folder.iterdir())), ("nothing yet", 1, []))
            self.assertEqual(settings.read(self.call).get("saving"), None)
            following = first["next"]
            second = self.do(following["do"], **following["with"])["result"]
            self.assertEqual([file.name for file in folder.iterdir()], [second["saved"]])
            self.assertEqual(self.do("save_as", sheet=sheet, place="web")["result"]["saved"], "Picture.jpg")

    def test_a_chat_tells_names_and_no_path(self):
        sheet = self.drawn(drawing())
        _, told = self.saved(sheet, "web")
        self.assertIn("Picture.jpg", told["tell_the_person"])
        self.assertIn("the Pictures folder", told["tell_the_person"])
        self.assertNotIn(str(self.home), told["tell_the_person"])
        self.assertIn("the mine folder", self.saved(sheet, "web", folder=str(self.home / "mine"))[1]["tell_the_person"])

    def test_the_page_begins_with_a_place_it_shows(self):
        sheet = self.drawn(drawing())
        self.saved(sheet, "story")
        for place in ("16:9", "x_landscape"):
            self.saved(sheet, place)
            self.assertEqual(self.seen(sheet, "")["place"], "story")

    def test_a_try_that_failed_is_not_what_is_saved(self):
        sheet = self.drawn(drawing())
        good = sheets.read(self.call, sheet).version()
        sheets.add(self.call, sheet, **{name: getattr(good, name) for name in ("card", "choice", "idea", "prompt", "settings")}, source=good.id)
        sheets.change(self.call, sheet, sheets.read(self.call, sheet).now, state="failed")
        self.assertEqual(Path(self.saved(sheet, "web")[0]).suffix, ".jpg")

    @with_cards("face_and_hands")
    def test_small_faces_come_before_a_larger_picture(self):
        sheet = self.drawn(drawing())
        with mock.patch.object(desk, "_small_faces", return_value=5):
            following = self.do("save_as", sheet=sheet, place="a4")["next"]
            self.assertEqual((following["do"], following["with"]["card"]), ("make", "face_and_hands"))
            self.assertIn("5", following["say"])

    def test_a_poster_that_cannot_be_set_anew_gets_more_paper(self):
        sheet, _ = self.lettered(poster(blocks=((60, 40, 940, 200), (60, 1300, 500, 1400))))
        with mock.patch.object(desk, "_set_anew", return_value=None):
            file, _ = self.saved(sheet, "square")
        pixels = np.asarray(Image.open(file).convert("RGB")).astype(int)
        self.assertLess(np.ptp(pixels[:, :100].reshape(-1, 3), axis=0).max(), 12)
        self.assertLess(pixels[60, 400].max(), 60)

    @with_cards("enlarge")
    def test_paper_is_told_how_sharp_it_will_be(self):
        small, large = self.drawn(drawing()), self.drawn(drawing(2480, 3508, (1700, 2600)))
        told = self.seen(small, "a4")
        self.assertTrue(told["soft"])
        self.assertAlmostEqual(told["sharp_cm"][1] / told["sharp_cm"][0], 297 / 210, delta=0.02)
        with mock.patch.object(desk, "_can_enlarge", return_value=False):
            self.assertEqual(self.seen(small, "a4")["enlarge"], "")
        self.assertFalse(self.seen(large, "a4")["soft"])
        self.assertEqual(self.seen(large, "b2")["sharp_paper"], "a3")
        answer = self.do("save_as", sheet=small, place="a4")
        self.assertEqual((answer["next"]["do"], answer["next"]["with"]["card"]), ("make", "enlarge"))
        self.assertEqual(told["enlarge"], "enlarge")

    def test_the_page_for_the_print_shop(self):
        sheet, _ = self.lettered(poster(tall=1500, blocks=((60, 700, 940, 900), (60, 960, 400, 980))))
        file, told = self.saved(sheet, "a3")
        body = file.read_bytes()
        self.assertEqual(told["print"], "CMYK TEST, 3 mm bleed, cut marks")
        boxes = {name: [float(side) / press.POINT for side in re.search(rf"/{name} \[([^\]]+)\]".encode(), body)[1].split()] for name in ("MediaBox", "TrimBox", "BleedBox")}
        self.assertAlmostEqual(boxes["TrimBox"][2] - boxes["TrimBox"][0], 297, delta=0.01)
        self.assertAlmostEqual(boxes["TrimBox"][3] - boxes["TrimBox"][1], 420, delta=0.01)
        self.assertAlmostEqual(boxes["BleedBox"][2] - boxes["TrimBox"][2], 3, delta=0.01)
        self.assertAlmostEqual(boxes["TrimBox"][0], 9, delta=0.01)
        streams = [zlib.decompress(found[1]) for found in re.finditer(rb"stream\n(.*?)\nendstream", body, re.S)]
        page = streams[0].decode()
        self.assertIn("1 1 1 1 K", page)
        self.assertEqual(page.count("/Over gs 0 0 0 1 k"), 1, "only the small line is printed with black alone")
        self.assertEqual(page.count("/Inks cs"), 1)
        width = int(re.search(rb"/Width (\d+) /Height (\d+) /ImageMask", body)[1])
        self.assertGreater(width / (880 / 1000 * 297 / 25.4), 900, "dots per inch of the letters")
        image = re.search(rb"/Width (\d+) /Height (\d+) /ColorSpace", body)
        self.assertGreaterEqual(int(image[1]) / (303 / 25.4), 199)

    def test_a_size_as_one_writes_it_is_printed_in_that_size(self):
        sheet = self.drawn(drawing(1200, 1800, (700, 900)))
        file, told = self.saved(sheet, "4x6in")
        trim = [float(side) / press.POINT for side in re.search(rb"/TrimBox \[([^\]]+)\]", file.read_bytes())[1].split()]
        self.assertAlmostEqual(trim[2] - trim[0], 101.6, delta=0.05)
        self.assertAlmostEqual(trim[3] - trim[1], 152.4, delta=0.05)
        wide = self.drawn(drawing(1800, 1200, (700, 900)))
        self.assertEqual(self.seen(wide, "4x6in")["size"], [152.4, 101.6], "the paper lies as the picture does")

    def test_a_round_sticker_is_cut_round(self):
        file, _ = self.saved(self.drawn(drawing(900, 900, (450, 450))), "round 5cm")
        body = file.read_bytes()
        self.assertIn(b"/CutContour", body)
        page = zlib.decompress(re.search(rb"stream\n(.*?)\nendstream", body, re.S)[1]).decode()
        self.assertEqual(len(re.findall(r" c\b", page)), 4, "four curves make the circle")
        self.assertNotIn(b"/CutContour", self.saved(self.drawn(drawing(900, 900, (450, 450))), "5x5cm")[0].read_bytes())

    def test_a_photo_printer_gets_the_picture_in_exactly_that_size(self):
        file, _ = self.saved(self.drawn(drawing(1200, 1800, (700, 900))), "4x6in photo")
        with Image.open(file) as image:
            self.assertEqual(image.format, "JPEG")
            for side, inches in zip(image.size, (4, 6)):
                self.assertAlmostEqual(side / image.info["dpi"][0], inches, delta=0.02)

    def test_on_a_sheet_the_whole_picture_lies_inside_the_edge_a_copier_leaves(self):
        sheet = self.drawn(drawing(600, 900))
        told = self.seen(sheet, "a4 sheet")
        self.assertEqual(told["size"], [210, 297])
        self.assertAlmostEqual(told["picture_mm"][0] / told["picture_mm"][1], 600 / 900, delta=0.01)
        self.assertLessEqual(told["picture_mm"][1], 297 - 2 * SHEET_EDGE + 0.1)
        body = self.saved(sheet, "a4 sheet")[0].read_bytes()
        self.assertTrue(body.startswith(b"%PDF"))
        self.assertNotIn(b"DeviceCMYK", body)

    def test_the_layers_give_the_poster_when_they_are_put_together(self):
        sheet, _ = self.lettered(poster(blocks=((60, 60, 700, 200), (60, 300, 400, 340))))
        file, _ = self.saved(sheet, "layers")
        document = read_psd(file)
        self.assertEqual([layer.name for layer in document.layers], ["Picture", "Words 0", "Words 1"])
        np.testing.assert_array_equal(document.layers[0].pixels[..., :3], np.asarray(drawing()))
        self.assertEqual((document.layers[1].x, document.layers[1].y, document.layers[1].pixels.shape[:2]), (36, 36, (84, 384)))
        with Image.open(file) as image:
            self.assertLess(max(image.convert("RGB").getpixel((50, 50))), 30)

    def test_a_card_that_made_layers_itself_knows_better(self):
        sheet = self.drawn(drawing())
        (self.call.places.output / "own.psd").write_bytes(b"8BPS")
        version = sheets.read(self.call, sheet).version()
        sheets.change(self.call, sheet, version.id, pieces=(*version.pieces, sheets.Piece("own.psd", "other", {})))
        self.assertEqual(self.saved(sheet, "layers")[0].read_bytes(), b"8BPS")

    def test_what_the_picture_was_before_stays_here(self):
        sheet = self.drawn(drawing())
        self.drawn(drawing(at=(100, 100)), sheet=sheet, source="v1")
        document = read_psd(self.saved(sheet, "layers")[0])
        self.assertEqual([(layer.name, layer.visible) for layer in document.layers], [("Picture", True)])

    def test_troubles(self):
        sheet = self.drawn(drawing())
        trouble = self.do("save_as", sheet=sheet, place="the moon")["trouble"]
        self.assertEqual(trouble["code"], "not_a_choice")
        self.assertIn("banner", trouble["facts"]["choices"])
        with mock.patch.object(desk, "_profile", return_value=None):
            trouble = self.do("save_as", sheet=sheet, place="a4")["trouble"]
        self.assertEqual(trouble["code"], "colours_unreachable")
        repair = trouble["repairs"][0]
        self.assertTrue(self.do(repair["do"], **repair["with"])["ok"])
        page = self.call.__class__("en", "page", self.call.places, self.call.comfy)
        self.assertEqual(operations.run("show_saved", {"file": "C:\\Windows\\win.ini"}, page)["trouble"]["code"], "saved_file_gone")

    def test_looking_at_a_print_fetches_nothing_and_says_what_saving_would(self):
        sheet = self.drawn(drawing())
        self.assertEqual((self.seen(sheet, "a4")["printed"], self.seen(sheet, "a4")["fetches"]), (True, ""))
        with mock.patch.object(desk, "_listed", lambda: {"url": "https://example.org/other.icc", "bytes": 9_000_000, "sha256": "", "registered_as": "TEST"}), mock.patch.object(desk, "_fetch") as fetched:
            seen = self.seen(sheet, "a4")
        self.assertEqual((seen["printed"], seen["fetches"]), (False, "9 MB"))
        fetched.assert_not_called()

    def test_the_size_and_the_kind_of_a_whole_picture_are_known_before_it_is_saved(self):
        sheet = self.drawn(drawing())
        for place, kind in (("mine", "PNG"), ("web", "JPG")):
            seen = self.seen(sheet, place)
            with Image.open(self.saved(sheet, place)[0]) as image:
                self.assertEqual((tuple(seen["pixels"]), seen["format"]), (image.size, kind))

    def test_each_scene_of_the_same_person_is_called_after_its_own_words(self):
        sheet = self.drawn(drawing(), idea="a girl in the rain")
        self.drawn(drawing(), sheet=sheet, idea="the girl builds a castle", source="v1")
        sheets.change(self.call, sheet, "v2", card="same_person")
        self.assertEqual(self.saved(sheet, "mine")[0].stem, "the girl builds a castle")

    def test_a_poster_is_called_after_its_title(self):
        sheet, _ = self.lettered(poster())
        self.assertEqual(self.saved(sheet, "a4")[0].name, "Words 0 A4.pdf")
        self.assertEqual(self.saved(sheet, "web")[0].name, "Words 0.jpg")
        self.assertEqual(self.saved(sheet, "layers")[0].name, "Words 0.psd")

    def test_a_print_says_what_is_on_it_also_when_the_poster_was_made_larger(self):
        sheet, version = self.lettered(poster())
        lies = sheets.read(self.call, sheet).version("")
        sheets.add(self.call, sheet, card="enlarge", choice="", source=lies.id, state="done", picture=lies.picture, pieces=lies.pieces, width=lies.width, height=lies.height)
        self.assertEqual(self.saved(sheet, "a4")[0].name, "Words 0 A4.pdf")
        self.assertEqual(self.saved(self.drawn(drawing()), "a4")[0].name, "Picture A4.pdf")

    def test_the_picture_shown_before_is_what_is_saved(self):
        sheet = self.drawn(drawing())
        told = self.seen(sheet, "square")
        shown = np.asarray(Image.open(io.BytesIO(base64.b64decode(told["picture"].split(",")[1]))).convert("RGB"), np.float32)
        left, top, wide, high = told["window"]
        height, width = shown.shape[:2]
        part = Image.fromarray(shown[round(top * height):round((top + high) * height), round(left * width):round((left + wide) * width)].astype(np.uint8)).resize((200, 200))
        saved = Image.open(self.saved(sheet, "square")[0]).convert("RGB").resize((200, 200))
        self.assertLess(np.abs(np.asarray(part, np.float32) - np.asarray(saved, np.float32)).mean(), 2)

    def test_places_are_remembered_for_the_last_sixty_only(self):
        for n in range(70):
            desk._keep_place(self.call, f"s/{n}", [0.5, 2])
        cuts = settings.read(self.call)["saving"]["cuts"]
        self.assertEqual((len(cuts), cuts["s/69"]), (60, [0.5, 1]))


class Cutting(unittest.TestCase):
    def test_own_pixels_stay_and_the_edge_is_mirrored_only_where_the_picture_ends(self):
        picture = np.random.default_rng(3).integers(0, 255, (300, 200, 3), np.uint8)
        layout = cut(whole(200, 300), 1.0, np.ones((30, 20)))
        seen, scale, edge = ground(picture, layout, bleed=25)
        self.assertEqual((seen.shape, scale, edge), ((210, 210, 3), 0.2, 5))
        top = round(layout.frame[1] * scale)
        np.testing.assert_array_equal(seen[:, 5:205], picture[top - 5:top + 205])
        np.testing.assert_array_equal(seen[:, :5], seen[:, 5:10][:, ::-1])

    def test_paper_goes_on_beyond_the_cut(self):
        composition = poster(tall=1000, paper="#ff0000", canvas=[1000, 1400])
        layout = cut(whole(100, 100, composition), 1.0, np.ones((10, 10)), ink=[(60, 60, 500, 200), (60, 1200, 500, 1300)])
        seen, _, edge = ground(np.zeros((100, 100, 3), np.uint8), layout, bleed=30)
        self.assertEqual(seen.shape[0], seen.shape[1])
        self.assertEqual(tuple(seen[-1, edge + 50]), (255, 0, 0))

    def test_paper_around_a_picture_or_beside_it_grows_and_the_picture_stays_whole(self):
        words, weight = [(130, 1100, 900, 1300)], np.ones((10, 10))
        framed = whole(100, 100, {**poster(tall=1000, paper="#f0f0f0", canvas=[1260, 1500]), "at": [130, 130]})
        for aspect in (0.6, 0.9, 1.2):
            left, top, right, bottom = cut(framed, aspect, weight, ink=words).frame
            self.assertAlmostEqual((right - left) / (bottom - top), aspect)
            self.assertTrue(left <= 0 and top <= 0 and right >= 1260 - 1e-6 and bottom >= 1500 - 1e-6)
        for at, canvas in (([300, 0], 300), ([0, 0], 0)):
            strip = whole(100, 100, {**poster(tall=1000, paper="#802020", canvas=[1300, 1000]), "at": at})
            left, top, right, bottom = cut(strip, 1.0, weight, ink=[(60 if canvas else 1060, 100, 250 if canvas else 1250, 900)]).frame
            self.assertEqual([round(side) for side in (left, top, right, bottom)], [0, -300, 1300, 1000])

    def test_the_picture_ends_where_the_words_below_it_begin(self):
        composition = poster(tall=1000, paper="#ff0000", canvas=[1000, 2000])
        whole_picture = np.zeros((300, 300, 3), np.uint8)
        whole_picture[200:] = 255
        words = poster(tall=1500, blocks=((60, 60, 940, 200), (60, 1300, 940, 1450)))
        layout = cut(whole(300, 300, {**words, "tall": 1000, "canvas": [1000, 1000]}), 0.5, np.ones((10, 10)), ink=[(20, 60, 980, 200)], set_anew=lambda windows, papered: ((0, 0, 1, 2 / 3), {**composition, "tall": 667}))
        seen, _, _ = ground(whole_picture, layout)
        self.assertEqual(tuple(seen[190, 150]), (0, 0, 0))
        self.assertEqual(tuple(seen[210, 150]), (255, 0, 0))

    def test_a_full_picture_gets_paper_beside_it_or_below_it(self):
        words = {**poster(tall=667, blocks=((60, 40, 940, 200), (60, 500, 500, 640))), "canvas": [1000, 667]}
        for aspect, share in ((3.0, 1.86), (0.5, 0.5 / 0.62)):
            asked = []
            cut(whole(900, 600, words), aspect, np.ones((20, 30)), ink=[(60, 40, 940, 640)], set_anew=lambda windows, papered: asked.append(papered))
            whole_one, (left, top, right, bottom) = asked[0]
            self.assertEqual(whole_one, (0, 0, 1, 1))
            self.assertAlmostEqual((right - left) * 1.5 / (bottom - top), share, delta=0.01)

    def test_a_part_that_leaves_something_out_says_how_much(self):
        words = {**poster(tall=667, blocks=((60, 40, 940, 200), (60, 500, 500, 640))), "canvas": [1000, 667]}
        weight, asked = np.full((20, 30), 1e-5), []
        weight[8:14, [2, 27]] = 1
        cut(whole(900, 600, words), 0.707, weight, ink=[(60, 40, 940, 640)], set_anew=lambda windows, papered: asked.append(papered))
        self.assertEqual([round(lost, 1) for lost in asked[0].values()], [0, 0.5])

    def test_a_banner_never_shows_the_paper_of_a_poster_without_its_picture(self):
        composition = poster(tall=600, paper="#ff0000", canvas=[1000, 900], blocks=((60, 660, 940, 860),))
        asked = []
        layout = cut(whole(500, 300, composition), 3.0, np.ones((10, 10)), ink=[(60, 660, 940, 860)], set_anew=lambda *given: asked.append(given))
        self.assertTrue(asked)
        self.assertLess(layout.frame[1], layout.picture[3])

    def test_what_nobody_can_print_is_no_place(self):
        for said in ("1x1cm", "9x9in photo sheet", "300x400cm", "round 5cm sheet", "large", "30x40"):
            self.assertIsNone(place_of(said), said)
        self.assertEqual([place_of(said).way for said in ("a3", "a3 photo", "8.5x11in sheet", "30×40cm")], ["press", "photo", "sheet", "press"])

    def test_every_thing_one_can_hold_has_sizes_for_every_way(self):
        for thing in things():
            for size in thing["sizes"]:
                for way in thing["ways"]:
                    self.assertIsNotNone(place_of(size["place"] if way == "press" else f"{size['place']} {way}"), size)

    def test_every_place_is_known(self):
        self.assertEqual(list(places())[: len(SHOWN)], list(SHOWN))
        self.assertNotIn("badge_58", places())


class Saving(Table):
    def test_the_idea_is_the_name_and_nothing_is_replaced(self):
        sheet = self.drawn(noise(8, 8), idea="A fox: what does it say?")
        saved = [Path(self.do("save_as", sheet=sheet)["result"]["file"]) for _ in range(3)]
        self.assertEqual([file.name for file in saved], ["A fox what does it say.png", "A fox what does it say 2.png", "A fox what does it say 3.png"])
        self.assertEqual(saved[0].parent, self.home / "Pictures")
        self.assertEqual({file.read_bytes() for file in saved}, {pictures.path_of(self.call, sheet).read_bytes()})

    def test_a_changed_picture_keeps_the_name_of_what_is_on_it(self):
        sheet = self.drawn(noise(8, 8), idea="A fox in the snow")
        lies = sheets.read(self.call, sheet).version("")
        sheets.add(self.call, sheet, card="circle_it", choice="", idea="without the tree", source=lies.id, state="done", picture=lies.picture, pieces=lies.pieces, width=8, height=8)
        self.assertEqual(Path(self.do("save_as", sheet=sheet)["result"]["file"]).name, "A fox in the snow.png")

    def test_a_file_has_its_name_only_when_it_is_whole(self):
        sheet, folder = self.drawn(noise(8, 8), idea="fox"), self.home / "Pictures"
        with mock.patch.object(saving.os, "fsync", side_effect=OSError(errno.ENOSPC, "No space left on device")):
            self.assertEqual(self.do("save_as", sheet=sheet)["trouble"]["code"], "cannot_save")
        self.assertEqual([*folder.iterdir()], [])

    def test_what_has_the_name_already_is_left_alone_on_every_drive(self):
        folder = self.home / "Pictures"
        (folder / "fox.png").mkdir()
        (folder / "fox 2.png").write_bytes(b"mine")
        try:
            (folder / "fox 3.png").symlink_to(self.home / "nowhere")
        except OSError:  # Windows allows links only to developers
            (folder / "fox 3.png").touch()
        self.assertEqual(saving.write_new(folder, "fox", ".png", b"new").name, "fox 4.png")
        with mock.patch.object(saving.os, "link", side_effect=PermissionError(errno.EPERM, "no second names here")):
            self.assertEqual(saving.write_new(folder, "fox", ".png", b"newer").name, "fox 5.png")
        self.assertEqual(sorted(file.name for file in folder.iterdir()), ["fox 2.png", "fox 3.png", "fox 4.png", "fox 5.png", "fox.png"])
        self.assertEqual([(folder / f"fox {n}.png").read_bytes() for n in (2, 4, 5)], [b"mine", b"new", b"newer"])
        self.assertFalse((self.home / "nowhere").exists())

    def test_names_windows_takes(self):
        for idea, name in (("雨夜的图书馆", "雨夜的图书馆"), ("con", "con picture"), ("NUL.txt", "NUL.txt picture"), ("../../etc/passwd", "etc passwd"), ("...", "picture"), ("", "picture"), ("line\nbreak\ttab", "line break tab"), ("x" * 300, "x" * 60), ("a lighthouse keeper paints the railing while seagulls watch him closely", "a lighthouse keeper paints the railing while seagulls watch"), ("雨" * 40 + "，" + "雪" * 40, "雨" * 40)):
            self.assertEqual(saving.name_from(idea), name)

    def test_names_show_every_letter_they_have_and_fit_on_every_drive(self):
        for idea, name in (("\u202egnp.xof", "gnp.xof"), ("a fox\ud83e\x7f 2", "a fox 2"), ("\u200b\u2066", "picture"), ("com¹", "com¹ picture"), ("CONIN$.a", "CONIN$.a picture"), ("e\u0301té", "e\u0301té"), ("\U0001f468\u200d\U0001f469 می\u200cشود", "\U0001f468\u200d\U0001f469 می\u200cشود")):
            self.assertEqual(saving.name_from(idea), name)
        for letter in "狐\U0001f98a":
            self.assertLess(len(f"{saving.name_from(letter * 300)} 1000.jpg".encode()), 143, letter)

    def test_the_folder_the_person_named_is_remembered(self):
        sheet, mine = self.drawn(noise(8, 8)), self.home / "foxes"
        self.call = replace(self.call, door="page")
        self.assertEqual(Path(self.do("save_as", sheet=sheet, folder=str(mine))["result"]["file"]).parent, mine)
        self.assertEqual(Path(self.do("save_as", sheet=sheet)["result"]["file"]).parent, mine)

    def test_a_folder_an_ai_names_counts_for_that_picture_alone(self):
        sheet, chat = self.drawn(noise(8, 8)), replace(self.call, door="chat")
        said = operations.run("save_as", {"sheet": sheet, "folder": str(self.home / "elsewhere")}, chat)["result"]
        self.assertEqual(Path(said["file"]).parent, self.home / "elsewhere")
        self.assertEqual(Path(self.do("save_as", sheet=sheet)["result"]["file"]).parent, self.home / "Pictures")

    def test_a_folder_that_cannot_be_used_leads_to_one_that_can(self):
        sheet = self.drawn(noise(8, 8))
        (self.home / "a file").write_text("x")
        self.assertEqual(self.do("save_as", sheet=sheet, folder=str(self.home / "mistyped" / "foxes"))["trouble"]["code"], "cannot_save")
        self.assertEqual(self.do("save_as", sheet=sheet, folder="somewhere")["trouble"]["code"], "folder_unclear")
        trouble = self.do("save_as", sheet=sheet, folder=str(self.home / "a file"))["trouble"]
        self.assertEqual(trouble["code"], "cannot_save")
        repair = trouble["repairs"][0]
        self.assertTrue(self.do(repair["do"], **repair["with"])["ok"])

    def test_one_of_several_and_a_picture_that_is_no_png(self):
        sheet = self.drawn(Image.new("RGB", (9, 9), "red"), Image.new("RGB", (9, 9), "blue"))
        with Image.open(self.do("save_as", sheet=sheet, number=2)["result"]["file"]) as saved:
            self.assertEqual(saved.getpixel((1, 1)), (0, 0, 255))
        noise(9, 9).save(self.call.places.output / "x.webp")
        sheets.change(self.call, sheet, "v1", pieces=[sheets.Piece("x.webp", "picture", {})], picture="x.webp")
        with Image.open(self.do("save_as", sheet=sheet)["result"]["file"]) as saved:
            self.assertEqual(saved.format, "PNG")


class Coloured(unittest.TestCase):
    def test_the_layers_are_there_however_soon_they_are_saved(self) -> None:
        at_work = test_drawings.OnTheDesk()
        at_work.setUp()
        self.addCleanup(at_work.doCleanups)
        call, root, paper = at_work.call, at_work.root, at_work.bring(test_drawings.house())
        with mock.patch.object(colouring, "_layers"):
            colouring.colour_areas(call, {"1": "#c23a2e"}, sheet=paper.id, idea="a red sky")
            colouring.colour_areas(call, {"#c23a2e": "#204060"}, sheet=paper.id)
        saved = Path(desk.save_as(call, paper.id, place="layers", folder=str(root)).result["file"])
        self.assertEqual([layer.name for layer in read_psd(saved).layers], ["Flats", "Lines"])
        self.assertNotIn("red", saved.name)
        shown = desk.show_save(call, paper.id, place="clear").result
        self.assertEqual([place["id"] for place in shown["places"]][-1], "clear")
        lines = Image.open(io.BytesIO(base64.b64decode(shown["picture"].split(",")[1])))
        self.assertGreater(min(lines.getpixel((5, 5))), 250)
        clear = Path(desk.save_as(call, paper.id, place="clear", folder=str(root)).result["file"])
        self.assertEqual(Image.open(clear).mode, "RGBA")
        with self.assertRaises(Trouble):
            desk.save_as(call, paper.id, place="strokes", folder=str(root))


if __name__ == "__main__":
    unittest.main()
