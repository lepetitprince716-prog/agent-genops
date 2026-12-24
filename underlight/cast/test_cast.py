import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image, ImageDraw

from underlight.cards import drawing, from_editor, on_the_canvas, shelf
from underlight.cast import casting, colours, desk, figure, people
from underlight.circle import bringing
from underlight.hub import jobs, places, sheets
from underlight.hub.call import Call
from underlight.hub.troubles import Trouble

NODES = json.loads((Path(__file__).parent / "captured" / "object_info.json").read_text(encoding="utf-8"))
CARD = shelf.card("same_person")


def somebody(coat="#d9a514", sock="#2f9e44", ground="#ddddcc"):
    picture = Image.new("RGB", (240, 360), ground)
    pen = ImageDraw.Draw(picture)
    pen.ellipse((95, 20, 145, 75), fill="#3a2a20")
    pen.rectangle((80, 75, 160, 230), fill=coat)
    pen.rectangle((90, 230, 112, 330), fill=sock)
    pen.rectangle((128, 230, 150, 330), fill="#f4f4f4")
    return picture


class Cast(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.comfy = mock.Mock()
        self.comfy.get.side_effect = lambda path: {kind: NODES[kind]} if (kind := path.removeprefix("/object_info/")) in NODES else {"devices": [{"name": "none"}]}
        self.call = self.at("page")
        for patch in (mock.patch.object(drawing, "missing", return_value=[]), mock.patch.object(desk, "missing", return_value=["birefnet"]), mock.patch.object(jobs, "start")):
            self.started = patch.start()
            self.addCleanup(patch.stop)
        for name in ("input", "output"):
            (self.root / name).mkdir()
        for name, coat in (("mori", "#d9a514"), ("jonas", "#1d2b52"), ("suri", "#a33a2a"), ("wick", "#888888")):
            somebody(coat).save(self.root / "input" / f"{name}.png")

    def at(self, door):
        return Call("en", door, places.Places(places.PACK, self.root, self.root / "user", self.root / "input", self.root / "output", {}), self.comfy)

    def keep(self, *names):
        for name in names:
            desk.keep_person(self.call, name, f"{name.lower()}.png")

    def make(self, idea="", door="page", **given):
        answer = drawing.make(self.at(door), idea, **given).result
        return sheets.read(self.call, answer["sheet"]).version(answer["version"])

    def graph(self):
        return self.started.call_args.args[1]

    def seen(self):
        return [node["inputs"]["picture"] for node in self.graph().values() if node["class_type"] == "UnderlightExample"]

    def words(self):
        return next(node["inputs"]["value"] for node in self.graph().values() if node["class_type"] == "PrimitiveStringMultiline")

    def refused(self, *what, **given):
        with self.assertRaises(Trouble) as caught:
            what[0](*what[1:], **given)
        return caught.exception.code

    def finished(self, version, sheet):
        somebody().save(self.root / "output" / f"{version.id}.png")
        sheets.change(self.call, sheet, version.id, state="done", picture=f"{version.id}.png", width=240, height=360)


class Names(Cast):
    def test_a_name_is_kept_with_a_copy_of_the_picture(self):
        self.keep("Mori")
        (self.root / "input" / "mori.png").write_bytes(b"")
        (one,) = people.known(self.call)
        self.assertEqual(one.name, "Mori")
        with Image.open(casting.file_of(self.call, one.picture)) as kept:
            self.assertEqual(kept.size, (240, 360))

    def test_a_new_picture_under_an_old_name_replaces_the_old_one_and_keeps_the_signs(self):
        desk.keep_person(self.call, "Mori", "mori.png", "one green sock")
        before = people.by_name(self.call, "mori")
        desk.keep_person(self.call, "Mori", "jonas.png")
        after = people.by_name(self.call, "mori")
        self.assertEqual((after.id, after.signs, len(people.known(self.call))), (before.id, "one green sock", 1))
        self.assertNotEqual(after.picture, before.picture)

    def test_a_name_belongs_to_one(self):
        self.keep("Mori", "Jonas")
        self.assertEqual(self.refused(desk.keep_person, self.call, "jonas", was="Mori"), "name_taken")
        desk.keep_person(self.call, "Moritz", was="Mori")
        self.assertEqual({one.name for one in people.known(self.call)}, {"Moritz", "Jonas"})

    def test_what_is_no_name_is_refused(self):
        for given in ("", "  ", "...", "x" * 25):
            self.assertEqual(self.refused(desk.keep_person, self.call, given, "mori.png"), "name_of_nobody", given)

    SAID = {
        "Mori waits": ["Mori"], "memorials and Morition": [], "MORI!": ["Mori"], "让小森去赶末班车": ["小森"], "모리가 기다려요": ["모리"], "Mori가 귤을 팔아요": ["Mori"],
        "Zoë und Mori": ["Zoë", "Mori"], "Mori在等车": ["Mori"], "Zoëlle": [], "это Ваня": ["Ваня"], "Иваняков": [],
    }
    NAMES = ("Mori", "小森", "모리", "Zoë", "Ваня")

    def test_names_are_found_as_words_in_every_script(self):
        here = [people.Person(str(number), name, "") for number, name in enumerate(self.NAMES)]
        for words, wanted in self.SAID.items():
            self.assertEqual([one.name for one in people.named_in(here, words)], wanted, words)
        self.assertEqual(people.named_in(here, "a mori tree", exactly=True), [])

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_the_page_finds_the_same_names(self):
        script = (places.PACK / "desk" / "page" / "cast" / "spelled.js").read_text(encoding="utf-8")
        code = f"{script}\nconsole.log(JSON.stringify({json.dumps(list(self.SAID))}.map(said => {json.dumps(self.NAMES)}.filter(name => spelled(name).test(said)))))"
        done = subprocess.run(["node", "--input-type=module"], input=code, capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(done.stderr, "")
        self.assertEqual([sorted(found) for found in json.loads(done.stdout)], [sorted(wanted) for wanted in self.SAID.values()])

    def test_letting_go_leaves_the_picture_for_older_sheets(self):
        self.keep("Mori")
        picture = people.by_name(self.call, "Mori").picture
        version = self.make("Mori on a tram", card="same_person")
        desk.forget_person(self.call, "Mori")
        self.assertEqual(people.known(self.call), [])
        self.assertTrue(casting.file_of(self.call, picture).is_file())
        self.assertEqual(casting.read(self.call, None, version.settings["cast"])[0].name, "Mori")

    def test_a_file_that_is_broken_loses_nobody_who_draws(self):
        (self.root / "user").mkdir()
        (self.root / "user" / "cast.json").write_text("{", encoding="utf-8")
        self.assertEqual(people.known(self.call), [])


class Drawing(Cast):
    def test_a_name_in_the_sentence_is_enough(self):
        self.keep("Mori", "Jonas")
        self.make("Jonas buys fish from Mori", card="same_person")
        self.assertEqual(self.seen(), [people.by_name(self.call, "Jonas").picture, people.by_name(self.call, "Mori").picture, ""])
        self.assertTrue(self.words().startswith("Jonas buys fish from Mori\nImage 1 shows Jonas: "))
        self.assertIn("\nImage 2 shows Mori: ", self.words())
        self.assertIn("nobody wears what belongs to another", self.words())

    def test_the_picture_on_the_table_is_who_is_meant_when_nobody_is_named(self):
        sheet = bringing.bring_picture(self.call, "mori.png", "mine").result["sheet"]
        version = self.make("waits in the snow", card="same_person", sheet=sheet)
        self.assertEqual(self.seen()[1:], ["", ""])
        self.assertEqual(self.seen()[0], version.settings["cast"][0]["picture"])
        self.assertEqual(version.source, "v1")

    def test_a_second_wish_goes_back_to_the_first_picture(self):
        """Each picture is a little off. Taken from the last one, the figure would drift away."""
        sheet = bringing.bring_picture(self.call, "mori.png", "mine").result["sheet"]
        first = self.make("waits in the snow", card="same_person", sheet=sheet)
        seen = self.seen()
        self.finished(first, sheet)
        self.make("sleeps in a boat", card="same_person", sheet=sheet)
        self.assertEqual(self.seen(), seen)

    def test_whoever_was_laid_down_counts_more_than_a_name(self):
        self.keep("Mori")
        self.make("Mori waves", card="same_person", settings={"cast": ["jonas.png"]})
        self.assertEqual(self.seen(), ["jonas.png", "", ""])

    def test_four_are_too_many_and_nobody_is_nobody(self):
        self.assertEqual(self.refused(self.make, "a feast", card="same_person", settings={"cast": ["mori.png", "jonas.png", "suri.png", "wick.png"]}), "too_many_people")
        self.assertEqual(self.refused(self.make, "a feast", card="same_person", settings={"cast": ["../secret.png"]}), "nobody_there")
        self.assertEqual(self.refused(self.make, "a feast", card="same_person", settings={"cast": ["Mori"]}), "nobody_there")

    def test_an_ai_hears_who_is_in_which_picture_before_it_writes(self):
        desk.keep_person(self.call, "Mori", "mori.png", "one green sock")
        answer = drawing.make(self.at("chat"), "Mori waits for the last tram")
        self.assertFalse(self.started.called)
        self.assertEqual(answer.result["in_the_picture"], [{"image": 1, "name": "Mori", "signs": "one green sock"}])
        self.assertEqual((answer.next.do, answer.next.given["card"]), ("make", "same_person"))
        given = {**answer.next.given, "prompt": "Mori stands at a tram stop in heavy snow."}
        self.make(door="chat", **given)
        self.assertEqual(self.seen()[0], people.by_name(self.call, "Mori").picture)
        self.assertIn("(one green sock)", self.words())

    def test_a_word_that_is_also_a_name_draws_nobody(self):
        desk.keep_person(self.call, "Rose", "mori.png")
        self.assertEqual(shelf.meant_by(self.call, "a rose in a glass"), "")
        self.assertEqual(shelf.meant_by(self.call, "Rose in a rowing boat"), "same_person")

    def test_who_is_who_is_said_once_and_as_somebody_rewrote_it(self):
        cast = [casting.Member("a.png", "Mori")]
        once = casting.with_told("Mori sails", cast)
        self.assertEqual(casting.with_told(once, cast), once)
        mine = once.replace("head and face", "crooked nose")
        self.assertEqual(casting.with_told(mine, cast), mine)
        self.assertNotIn("Mori:", casting.with_told(once, [casting.Member("b.png", "Jonas")]))

    def test_the_sheet_in_the_editor_runs_the_same_and_comes_back_with_the_names(self):
        self.keep("Mori", "Jonas")
        version = self.make("Jonas and Mori on a tram", card="same_person", settings={"seed": 5})
        document = on_the_canvas.lay_sheet(self.call, sheets.read(self.call).id).result["document"]
        words, settings = from_editor.read_back(CARD, self.graph(), document["extra"]["underlight"])
        self.assertEqual(settings["cast"], version.settings["cast"])
        self.assertIn("Image 2 shows Mori: ", words)


class Colours(Cast):
    def told(self, was, now):
        return [one.hex for one in colours.lost(np.asarray(was, np.float32) / 255, np.asarray(now, np.float32) / 255)]

    def test_nothing_is_missed_in_the_same_clothes_under_another_sky(self):
        self.assertEqual(self.told(somebody(), somebody(ground="#6f87a8")), [])

    def test_a_sock_that_is_gone_is_found_out(self):
        gone = self.told(somebody(), somebody(sock="#f4f4f4"))
        self.assertEqual(len(gone), 1)
        self.assertGreater(int(gone[0][3:5], 16), int(gone[0][1:3], 16))

    def test_a_picture_all_in_one_light_is_not_judged(self):
        self.assertEqual(self.told(somebody(), Image.new("RGB", (300, 200), "#b0561c")), [])

    def test_it_never_says_that_all_was_kept(self):
        picture = np.asarray(somebody(), np.float32) / 255
        self.assertEqual(colours.told([picture], ["Mori"], picture), {})

    def test_the_ground_behind_somebody_is_not_theirs(self):
        self.assertEqual(self.told(somebody(ground="#1565c0"), somebody(ground="#f0f0f0")), [])


class Figures(Cast):
    def test_somebody_on_an_even_ground_is_cut_out(self):
        key, cut = figure.standing(self.root / "user", self.root / "input" / "mori.png")
        self.assertTrue(cut)
        with Image.open(figure.path_of(self.root / "user", key)) as shown:
            self.assertEqual(shown.mode, "RGBA")
            self.assertLess(shown.width, 110)

    def test_elsewhere_they_stay_a_print_until_the_outline_is_known(self):
        noise = np.random.default_rng(1).integers(0, 255, (360, 240, 3), np.uint8)
        Image.fromarray(noise).save(self.root / "input" / "crowd.png")
        key, cut = figure.standing(self.root / "user", self.root / "input" / "crowd.png")
        self.assertFalse(cut)
        cover = np.zeros((360, 240), np.float32)
        cover[100:300, 80:160] = 1
        figure.keep_cut(self.root / "user", key, noise.astype(np.float32) / 255, cover)
        self.assertEqual(figure.standing(self.root / "user", self.root / "input" / "crowd.png"), (key, True))

    def test_a_small_figure_keeps_its_last_row_and_column(self):
        """In a sprite of 16 pixels two hundredths are no room at all."""
        for box in ((4, 0, 12, 16), (7, 2, 8, 14), (3, 15, 16, 16)):
            sprite = Image.new("RGBA", (16, 16))
            sprite.paste("#a33a2a", box)
            sprite.save(self.root / "input" / "sprite.png")
            key, cut = figure.standing(self.root / "user", self.root / "input" / "sprite.png")
            with Image.open(figure.path_of(self.root / "user", key)) as shown:
                self.assertEqual((cut, shown.size), (True, (box[2] - box[0], box[3] - box[1])))

    def test_sixteen_bits_of_grey_look_like_eight(self):
        grey = np.asarray(somebody().convert("L"))
        kept = []
        for name, values in (("eight.png", grey), ("sixteen.png", grey.astype(np.uint16) * 257), ("sixteen.tif", grey.astype(np.uint16) * 257)):
            Image.fromarray(values).save(self.root / "input" / name)
            key, cut = figure.standing(self.root / "user", self.root / "input" / name)
            self.assertTrue(cut, name)
            kept.append(figure.path_of(self.root / "user", key).read_bytes())
        self.assertEqual(kept, kept[:1] * 3)

    def test_a_key_that_is_none_writes_nowhere(self):
        """A workflow from elsewhere may hold any. A picture beside the figure would be written over, and all but the newest cleared away."""
        theirs = self.root / "holiday.webp"
        somebody().save(theirs)
        was = theirs.read_bytes()
        for key in ("../../holiday", str(self.root / "holiday"), ""):
            with self.assertRaises(ValueError):
                figure.keep_cut(self.root / "user", key, np.ones((8, 8, 3), np.float32), np.ones((8, 8), np.float32))
        self.assertEqual(theirs.read_bytes(), was)


if __name__ == "__main__":
    unittest.main()
