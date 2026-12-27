"""What an AI is given to look at, and what the person finds in their folder."""
import io
import random
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

import underlight.hub.table  # noqa: F401
from PIL import Image, ImageChops, ImageStat
from underlight.cards.pretend import with_cards
from underlight.hub import operations, pictures, places, saving, sheets, shell_door
from underlight.hub.call import Call
from underlight.hub.client import Desk
from underlight.hub.troubles import Trouble


class Table(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name).resolve()
        for name in ("user", "output", "Pictures"):
            (self.home / name).mkdir()
        self.call = Call("en", "chat", places.Places(places.PACK, self.home, self.home / "user", self.home / "input", self.home / "output", {}), mock.Mock())
        quiet = mock.patch.object(saving, "pictures_folder", lambda: self.home / "Pictures")
        quiet.start()
        self.addCleanup(quiet.stop)

    def drawn(self, *images, idea="a fox", sheet="", **more):
        paper = sheets.read(self.call, sheet) if sheet else sheets.new(self.call, idea)
        version = sheets.add(self.call, paper.id, card="c", choice="d", idea=idea, **more)
        files = []
        for n, image in enumerate(images):
            files.append(f"{paper.id}-{version.id}-{n}.png")
            image.save(self.call.places.output / files[-1])
        pieces = [sheets.Piece(file, "picture", {}) for file in files]
        sheets.change(self.call, paper.id, version.id, state="done", pieces=pieces, picture=files[0])
        return paper.id

    def do(self, name, **given):
        return operations.run(name, given, self.call)

    def seen(self, sheet, version="v1", **more):
        body, kind = pictures.for_ai(self.call, sheet, version, **more)
        self.assertEqual(kind, "image/jpeg")
        self.assertLessEqual(len(body), pictures.LARGEST)
        return Image.open(io.BytesIO(body))


def noise(width, height):
    return Image.frombytes("RGB", (width, height), random.Random(1).randbytes(width * height * 3))


class Looking(Table):
    def test_a_wall_of_many_pictures_is_small_one_sheet_of_them(self):
        colours = [(20 * n, 200 - 10 * n, 90) for n in range(12)]
        sheet = self.drawn(*(Image.new("RGB", (60, 90), colour) for colour in colours))
        small = Image.open(io.BytesIO(pictures.shown(self.call, sheet, "v1", "320")[0])).convert("RGB")
        self.assertGreater(small.width, small.height * 0.8)
        for (across, down), colour in (((20, 20), colours[0]), ((small.width - 20, small.height - 20), colours[11])):
            self.assertLess(max(abs(one - other) for one, other in zip(small.getpixel((across, down)), colour)), 9)
        large = Image.open(io.BytesIO(pictures.shown(self.call, sheet, "v1", "640")[0]))
        self.assertEqual(large.size, (60, 90))
        self.assertEqual(Image.open(io.BytesIO(pictures.shown(self.call, sheet, "v1", "320", number="2")[0])).size, (60, 90))

    def test_a_small_picture_is_light_and_a_large_one_is_there_quickly_and_nearly_as_it_was(self):
        drawn = noise(18, 12).resize((1800, 1200))
        sheet = self.drawn(drawn)
        for width, kind in (("320", "image/webp"), ("640", "image/webp"), ("1600", "image/jpeg")):
            body, said = pictures.shown(self.call, sheet, "v1", width)
            small = Image.open(io.BytesIO(body))
            self.assertEqual((said, small.get_format_mimetype(), small.width), (kind, kind, int(width)))
            far = ImageStat.Stat(ImageChops.difference(small.convert("RGB"), drawn.resize(small.size))).mean
            self.assertLess(max(far), 3, width)

    def test_another_file_has_another_mark(self):
        sheet = self.drawn(Image.new("RGB", (60, 90), "red"), Image.new("RGB", (60, 90), "blue"))
        whole, second = pictures.mark(self.call, sheet, "v1"), pictures.mark(self.call, sheet, "v1", "2")
        self.assertEqual((whole, second), (pictures.mark(self.call, sheet, "v1"), pictures.mark(self.call, sheet, "v1", "2")))
        noise(60, 90).save(self.call.places.output / f"{sheet}-v1-1.png")
        self.assertEqual(pictures.mark(self.call, sheet, "v1"), whole)
        self.assertNotEqual(pictures.mark(self.call, sheet, "v1", "2"), second)

    def test_a_grey_picture_of_sixteen_bits_is_as_grey_as_it_is(self):
        sheet = self.drawn(Image.new("I;16", (64, 64), 90 * 257))
        self.assertLess(abs(self.seen(sheet).convert("RGB").getpixel((30, 30))[0] - 90), 3)

    def test_every_kind_of_sixteen_bits_is_read(self):
        for kind in ("I", "I;16", "I;16B"):
            deep = Image.new(kind, (4, 2), 0)
            deep.putpixel((1, 0), 90 * 257)
            deep.putpixel((2, 0), 65535)
            self.assertEqual([pictures.upright(deep).convert("RGB").getpixel((x, 0))[0] for x in range(3)], [0, 90, 255], kind)

    def test_of_two_pictures_both_are_seen(self):
        red, blue = (Image.new("RGB", (64, 64), colour) for colour in ("red", "blue"))
        with Image.open(io.BytesIO(pictures.for_ai(self.call, self.drawn(red, blue), "v1")[0])) as shown:
            colours = {pixel for _, pixel in shown.convert("RGB").resize((64, 64)).quantize(8).convert("RGB").getcolors()}
        self.assertTrue(any(r > 200 and b < 60 for r, _, b in colours) and any(b > 200 and r < 60 for r, _, b in colours), colours)

    def test_a_card_shows_itself_in_the_language_of_the_page(self):
        here = self.call.places
        folder = here.data / "cards" / "mine"
        folder.mkdir(parents=True)
        for name in ("to.webp", "to.en.webp", "to.ja.webp"):
            (folder / name).write_bytes(b"x")
        shown = {language: pictures.of_card(here, "mine", "to", language).name for language in ("zh-Hans", "zh-Hant", "ja", "ko", "en")}
        self.assertEqual(shown, {"zh-Hans": "to.webp", "zh-Hant": "to.webp", "ja": "to.ja.webp", "ko": "to.en.webp", "en": "to.en.webp"})
        self.assertIsNone(pictures.of_card(here, "mine", "from", "en"))
        self.assertIsNone(pictures.of_card(here, "..", "to", "en"))
        self.assertIsNone(pictures.of_card(here, "mine", "card.json", "en"))

    def test_the_worst_picture_still_arrives(self):
        sheet = self.drawn(noise(1536, 1536))
        self.drawn(noise(1536, 1536), sheet=sheet)
        self.seen(sheet)
        self.seen(sheet, beside="v2")
        self.seen(self.drawn(*[noise(700, 700)] * 9))

    def test_the_second_version_stands_to_the_right(self):
        sheet = self.drawn(Image.new("RGB", (300, 400), "red"))
        self.drawn(Image.new("RGB", (400, 300), "blue"), sheet=sheet)
        both = self.seen(sheet, beside="v2")
        left, right = both.getpixel((60, both.height // 2)), both.getpixel((both.width - 200, both.height // 2))
        self.assertTrue(left[0] > 200 > left[2] and right[2] > 200 > right[0], (left, right))
        self.assertEqual(self.do("look", sheet=sheet, beside="v1")["result"]["you_see"], "v2 on the left, v1 on the right")

    @with_cards("circle_it")
    def test_what_was_found_out_about_a_picture_is_told_in_words(self):
        sheet = self.drawn(Image.new("RGB", (300, 400), "red"), Image.new("RGB", (300, 400), "blue"))
        facts = [{"reach": {"text": "circle.reach.inside"}}, {"reach": {"text": "circle.reach.beyond", "percent": 40}}]
        pieces = [sheets.Piece(piece.file, piece.kind, fact) for piece, fact in zip(sheets.read(self.call, sheet).version().pieces, facts)]
        sheets.change(self.call, sheet, "v1", pieces=pieces)
        self.assertIn("40%", self.do("look", sheet=sheet, number=2)["result"]["reach"])
        self.assertNotIn("%", self.do("look", sheet=sheet)["result"]["reach"])

    def test_a_part_is_enlarged_and_a_wrong_part_is_told(self):
        image = Image.new("RGB", (400, 400), "red")
        image.paste("blue", (200, 200, 400, 400))
        sheet = self.drawn(image)
        part = self.seen(sheet, part="0.5,0.5,1,1")
        self.assertEqual(part.size, (512, 512))
        self.assertGreater(part.getpixel((9, 9))[2], 200)
        for wrong in ("1,2", "a,b,c,d", "0.5,0.5,0.5,0.5", "0.9,0,0.1,1", "nan,0,1,1"):
            with self.assertRaises(Trouble, msg=wrong):
                self.seen(sheet, part=wrong)

    def test_a_part_is_seen_while_comfyui_is_closed_too(self):
        image = Image.new("RGB", (400, 400), "red")
        image.paste("blue", (200, 200, 400, 400))
        sheet, desk = self.drawn(image), Desk("chat")
        last = places.LastStart("http://127.0.0.1:1", 1, "", (), "", self.call.places)
        with mock.patch.object(places, "last_start", lambda: last), mock.patch.object(Desk, "running", lambda self: None):
            told = desk.do("look", {"sheet": sheet, "part": "0.5,0.5,1,1"})
            body, _ = desk.picture(told["result"]["pictures"][0]["path"])
        part = Image.open(io.BytesIO(body))
        self.assertEqual(part.size, (512, 512))
        self.assertGreater(part.getpixel((9, 9))[2], 200)

    def test_a_terminal_gets_the_same_piece_as_a_file_and_is_told_that_nobody_has_seen_it(self):
        sheet = self.drawn(noise(400, 300))

        class AtTheShell:
            do = staticmethod(lambda name, given: operations.run(name, given, replace(self.call, door="shell")))
            picture = staticmethod(lambda path: pictures.for_ai(self.call, sheet, "v1", part="0,0,0.5,0.5"))

        said = io.StringIO()
        said.reconfigure = lambda **_: None
        with mock.patch.object(shell_door, "Desk", lambda door: AtTheShell()), mock.patch.object(places, "PACK", self.home), mock.patch.object(shell_door.sys, "stdout", said):
            self.assertEqual(shell_door.main(["look", "--sheet", sheet, "--part", "0,0,0.5,0.5"]), 0)
        lines = said.getvalue().splitlines()
        file, told = next((lines[n].removeprefix("look_at: "), lines[n + 1]) for n, line in enumerate(lines) if line.startswith("look_at: "))
        with Image.open(file) as piece:
            self.assertEqual(piece.size, (512, 384))
        self.assertTrue(told.startswith("YOU HAVE NOT SEEN IT"))
        self.assertFalse([line for line in lines if line.startswith("you_see")])

    def test_see_through_paper_is_white(self):
        self.assertEqual(self.seen(self.drawn(Image.new("RGBA", (50, 50), (0, 0, 0, 0)))).getpixel((5, 5)), (255, 255, 255))

    def test_the_words_say_size_whose_words_and_what_changed(self):
        sheet = self.drawn(noise(64, 48), settings={"shape": "wide"}, written_by="Claude")
        self.drawn(Image.new("RGB", (64, 48), "#102030"), sheet=sheet, idea="a red fox", settings={"shape": "tall"}, source="v1")
        first, second = self.do("look", sheet=sheet, version="v1")["result"], self.do("look", sheet=sheet)["result"]
        self.assertEqual((first["size"], first["words_by"], first["changed"]), ("64x48", "Claude", None))
        self.assertEqual((second["words_by"], second["changed"], second["looks_empty"]), ("the person", "since v1: idea, shape wide -> tall, by an AI", "one flat colour, #102030"))

    def test_a_picture_that_got_larger_says_so_in_numbers(self):
        sheet = self.drawn(noise(64, 48), width=64, height=48)
        self.drawn(noise(64, 60), sheet=sheet, source="v1", width=64, height=60)
        self.assertEqual(self.do("look", sheet=sheet)["result"]["size"], "64x48 in v1 -> 64x60")
        self.assertIn("v1", self.do("look", sheet=sheet, beside=f"{sheet}/v1")["result"]["you_see"])

    def test_a_picture_that_failed_was_never_there(self):
        sheet = self.drawn(noise(64, 48))
        sheets.add(self.call, sheet, card="c", choice="m", state="failed", source="v1", trouble={"code": "drawing_lost", "facts": {"sheet": sheet, "version": "v2"}, "repairs": []})
        self.assertEqual(self.do("look", sheet=sheet)["trouble"]["code"], "never_drawn")
        self.assertTrue(self.do("look", sheet=sheet, version="v1")["ok"])

    def test_a_picture_knows_which_one_lay_there_before_it(self):
        sheet = self.drawn(noise(64, 48))
        self.drawn(noise(64, 48), sheet=sheet, source="v1")
        five = sheets.add(self.call, sheet, card="c", choice="d", source="v1")
        sheets.change(self.call, sheet, five.id, state="done", picture="a.png", pieces=[sheets.Piece("a.png", "picture", {"cfg": 1}), sheets.Piece("b.png", "picture", {"cfg": 2})])
        sheets.add(self.call, sheet, card="c", choice="d", source="v1", state="failed")
        paper = sheets.read(self.call, sheet)
        self.assertEqual([version.before for version in paper.versions], ["", "v1", "v2", "v2"])
        self.assertEqual(sheets.under(paper, paper.version("v4")).id, "v2")

    def test_the_words_say_which_lamp_changed_and_who_turned_it(self):
        lamp = {"x": 0.1, "warm": 0.5}
        sheet = self.drawn(noise(64, 48), settings={"lamps": [lamp]})
        its = {"to": [{**lamp, "warm": -0.8}], "was": [lamp], "by": "person", "why": "", "held": True}
        sheets.add(self.call, sheet, card="c", choice="m", idea="a red fox", source="v1", settings={"lamps": its["to"]}, begun_with={"lamps": its})
        now = sheets.read(self.call, sheet)
        self.assertIn("lamps 1 warm 0.5 -> -0.8, by the person", sheets.changed(now.version("v1"), now.version("v2")))
        self.assertIn("lamps 1: x 0.1 warm -0.8", sheets.settings_of(now.version("v2")))

    def test_the_test_word_changes_and_only_the_right_one_counts(self):
        words = set()
        for _ in range(20):
            self.do("look", sheet="test")
            words.add(pictures._test_word)
            self.assertTrue(self.do("look", sheet="test", version=f"I read {pictures._test_word.lower()}.")["ok"])
            self.assertEqual(self.do("look", sheet="test", version="a white picture with text")["trouble"]["code"], "cannot_see")
        self.assertGreater(len(words), 5)
        self.assertNotIn(pictures._test_word, str(self.do("look", sheet="test")))


if __name__ == "__main__":
    unittest.main()
