"""What an AI is given to look at, and what the person finds in their folder."""
import io
import random
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import underlight.export.desk  # noqa: F401
import underlight.hub.table  # noqa: F401
from PIL import Image
from underlight.hub import operations, pictures, places, saving, sheets
from underlight.hub.call import Call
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

    def test_see_through_paper_is_white(self):
        self.assertEqual(self.seen(self.drawn(Image.new("RGBA", (50, 50), (0, 0, 0, 0)))).getpixel((5, 5)), (255, 255, 255))

    def test_the_words_say_size_whose_words_and_what_changed(self):
        sheet = self.drawn(noise(64, 48), settings={"shape": "wide"}, written_by="Claude")
        self.drawn(Image.new("RGB", (64, 48), "#102030"), sheet=sheet, idea="a red fox", settings={"shape": "tall"}, source="v1")
        first, second = self.do("look", sheet=sheet, version="v1")["result"], self.do("look", sheet=sheet)["result"]
        self.assertEqual((first["size"], first["words_by"], first["changed"]), ("64x48", "Claude", None))
        self.assertEqual((second["words_by"], second["changed"], second["looks_empty"]), ("the person", "since v1: idea, shape wide -> tall", "one flat colour, #102030"))

    def test_the_test_word_changes_and_only_the_right_one_counts(self):
        words = set()
        for _ in range(20):
            self.do("look", sheet="test")
            words.add(pictures._test_word)
            self.assertTrue(self.do("look", sheet="test", version=f"I read {pictures._test_word.lower()}.")["ok"])
            self.assertEqual(self.do("look", sheet="test", version="a white picture with text")["trouble"]["code"], "cannot_see")
        self.assertGreater(len(words), 5)
        self.assertNotIn(pictures._test_word, str(self.do("look", sheet="test")))


class Saving(Table):
    def test_the_idea_is_the_name_and_nothing_is_replaced(self):
        sheet = self.drawn(noise(8, 8), idea="A fox: what does it say?")
        saved = [Path(self.do("save_as", sheet=sheet)["result"]["file"]) for _ in range(3)]
        self.assertEqual([file.name for file in saved], ["A fox what does it say.png", "A fox what does it say 2.png", "A fox what does it say 3.png"])
        self.assertEqual(saved[0].parent, self.home / "Pictures")
        self.assertEqual({file.read_bytes() for file in saved}, {pictures.path_of(self.call, sheet).read_bytes()})

    def test_names_windows_takes(self):
        for idea, name in (("雨夜的图书馆", "雨夜的图书馆"), ("con", "con picture"), ("NUL.txt", "NUL.txt picture"), ("../../etc/passwd", "etc passwd"), ("...", "picture"), ("", "picture"), ("line\nbreak\ttab", "line break tab"), ("x" * 300, "x" * 60)):
            self.assertEqual(saving.name_from(idea), name)

    def test_the_folder_the_person_named_is_remembered(self):
        sheet, mine = self.drawn(noise(8, 8)), self.home / "foxes"
        self.assertEqual(Path(self.do("save_as", sheet=sheet, folder=str(mine))["result"]["file"]).parent, mine)
        self.assertEqual(Path(self.do("save_as", sheet=sheet)["result"]["file"]).parent, mine)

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


if __name__ == "__main__":
    unittest.main()
