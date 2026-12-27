from __future__ import annotations

import random
import re
import tempfile
import typing
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

from underlight.cards import pretend
from underlight.desk import colour, looks, opening, palette, themes, wallpaper
from underlight.hub import Trouble, operations, places, requests, settings, sheets, texts
from underlight.hub.call import Call

PAGE = Path(__file__).with_name("page")
HOURS = ("night", "day")


class Colours(unittest.TestCase):
    def every(self):
        for name in (*themes.presets(), themes.OWN):
            for hour in HOURS:
                yield name, hour, themes.tokens(replace(themes.Look(chosen=True), theme=name), hour)

    def test_every_word_can_be_read_and_every_control_be_seen_in_every_theme(self):
        for name, hour, known in self.every():
            missing = {one for pair in (*palette.WORDS, *palette.SIGNS) for one in pair} - known.keys() if name != themes.FIRST else set()
            self.assertEqual((missing, palette.faint_ones(known)), (set(), []), f"{name} by {hour}")

    def test_whatever_somebody_picks_stays_readable(self):
        chance = random.Random(7)
        picks = [dict(zip(palette.PICKED, (one, two, three, four))) for one in ("#000000", "#FFFFFF", "#FF0000", "#808080") for two in ("#000000", "#0000FF") for three in ("#000000", "#FFFF00") for four in ("#000000", "#FFFFFF", "#7F7F7F", "#00FF00", "#C8D7D7")]
        picks += [{name: f"#{chance.randrange(1 << 24):06X}" for name in palette.PICKED} for _ in range(300)]
        for picked in picks:
            for hour in HOURS:
                known = palette.follow(picked, hour)
                self.assertEqual(palette.faint_ones(known), [], f"{picked} by {hour}")
                for paper in ("lit", "slip-empty"):
                    self.assertGreater(colour.far_from(known["you"], known[paper]), 0.1, f"what was touched looks like empty paper: {picked}")
                self.assertGreater(colour.far_from(known["you"], known["wrong"]), 0.05, f"what was touched looks like trouble: {picked}")

    def test_round_the_picture_nothing_is_strongly_coloured(self):
        chance = random.Random(3)
        own = [palette.follow({name: f"#{chance.randrange(1 << 24):06X}" for name in palette.PICKED}, hour) for _ in range(100) for hour in HOURS]
        for known in [*(known for _, _, known in self.every()), *own]:
            for name, most in (("lit", 0.02), ("glow", 0.035), ("mat", 0.015)):
                if name in known:
                    self.assertLess(colour.seen(known[name])[1], most, f"{name} {known[name]}")

    def test_a_room_in_the_hue_of_the_pictures_stays_readable_and_calm(self):
        most = float(re.search(r"MOST = (\.\d+)", (PAGE / "skins" / "seen.js").read_text("utf-8"))[1])
        for name, hour, known in self.every():
            much = {one: float(re.search(r"--seen-a\) \* ([\d.]+)", said)[1]) for one, said in palette.by_the_pictures(known).items()}
            for hue in range(0, 360, 30):
                room = {one: colour.made(colour.seen(known[one])[0], most * share, hue) for one, share in much.items()}
                self.assertEqual(palette.faint_ones({**known, **room}), [], f"{name} by {hour}, pictures of hue {hue}")
                self.assertLess(colour.seen(room["glow"])[1], 0.036, f"{name} by {hour}, pictures of hue {hue}")

    def test_the_colour_of_the_person_is_that_of_no_other_thing(self):
        for name, hour, known in self.every():
            for other in ("sheet", "lit", "bag", "key-ink", "key-off", "pencil", "wrong", "ground"):
                self.assertGreater(colour.far_from(known["you"], known[other]), 0.1, f"{name} by {hour}: {other}")

    def test_words_can_be_read_over_the_whitest_and_the_blackest_wallpaper(self):
        for name, hour, known in self.every():
            for dim in (0, themes.RESTS["dim"], 45, 100):
                over, table = wallpaper.laid_over(known, dim), wallpaper._table(known)
                for spot in ("#FFFFFF", "#000000"):
                    under = colour.mixed(table, spot, dim / 100)
                    for ground, share, words in ((known["sheet"], over["sheet"], ("text", "soft")), (table, over["room"], ("bar", "name", "soft-out"))):
                        for word in words:
                            self.assertGreaterEqual(colour.contrast(known[word], colour.mixed(ground, under, share)), 4.5, f"{name} by {hour}, {word} over {spot} at {dim}")

    def test_every_colour_the_page_asks_for_by_these_names_is_there(self):
        asked = set(re.findall(r"var\(--([\w-]+)\)", (PAGE / "themes" / "themes.css").read_text("utf-8")))
        known = palette.follow(themes.theme(themes.FIRST)["colours"], "night").keys()
        others = {"air", "its-paper", "shine", "type-line", "type-small", "type-number", "menu-ink", "menu-quiet", "menu-mark", "menu-focus"}
        self.assertEqual(asked - known - others, set())


class Sheet(unittest.TestCase):
    def test_who_chose_nothing_gets_the_page_as_it_is_written(self):
        said = themes.sheet(themes.Look())
        self.assertEqual(re.findall(r"^\S+", said, re.M), [":root.lit", ":root.lit[data-page=training]", ":root.lit"], "only a browser that was in daylight before gets anything")
        self.assertEqual(themes.sheet(replace(themes.Look(), chosen=True)), "")
        self.assertNotIn("wallpaper", said)

    def test_a_skin_is_one_file_that_comes_last_and_every_theme_can_wear_it(self):
        for skin in themes.SKINS:
            for theme in themes.presets():
                said = themes.sheet(themes.Look(skin=skin, theme=theme, chosen=True))
                self.assertEqual("--print-edge" in said, skin != themes.HANDMADE, (skin, theme))
                if skin != themes.HANDMADE:
                    self.assertTrue(said.endswith((PAGE / "skins" / f"{skin}.css").read_text("utf-8")), (skin, theme))
        self.assertNotIn("--print-edge", themes.sheet(themes.Look(skin="glass", chosen=True), pieces=True), "the small pieces of the themes stand on a page that wears the skin already")
        self.assertEqual(themes.sheet(themes.Look(skin=themes.HANDMADE, chosen=True)), "", "made by hand is how the page is written")

    def test_only_the_first_theme_goes_by_the_pictures(self):
        """In glass every theme once looked like the others: the room took the hue of the pictures whichever was chosen."""
        goes = lambda said: "var(--seen-a) *" in said
        for theme in themes.presets():
            self.assertEqual(goes(themes.sheet(themes.Look(skin="glass", theme=theme, chosen=True))), theme == themes.FIRST, theme)
        said = [line for line in themes.sheet(themes.Look(skin="glass", theme="darkroom", chosen=True), pieces=True).splitlines() if goes(line)]
        self.assertEqual({re.match(r'\[data-theme="(\w+)"\]', line)[1] for line in said}, {themes.FIRST})
        self.assertFalse(goes(themes.sheet(themes.Look(chosen=True), pieces=True)), "by hand nothing goes by the pictures")

    def test_every_skin_can_be_asked_for_and_gives_the_measures_the_feed_reads(self):
        self.assertEqual([*typing.get_args(typing.get_type_hints(opening.choose, include_extras=False)["skin"])], ["", *themes.SKINS])
        for said in ((PAGE / "feed" / "feed.css").read_text("utf-8"), *((PAGE / "skins" / f"{skin}.css").read_text("utf-8") for skin in themes.SKINS[1:])):
            self.assertEqual([re.search(rf"--print-{name}: (\d+)px", said) is None for name in ("edge", "foot", "inside", "between")], [False] * 4)

    def test_the_system_is_followed_by_the_browser_itself(self):
        said = themes.sheet(themes.Look(theme="darkroom", when="system", chosen=True))
        before, _, day = said.partition("@media (prefers-color-scheme: light)")
        self.assertIn("color-scheme: dark", before)
        self.assertIn("color-scheme: light", day)

    def test_the_small_piece_of_an_own_theme_has_the_light_that_was_picked(self):
        own = themes.Own(began="darkroom", light="#FFE08A")
        now = themes.Look(theme=themes.OWN, own=own, chosen=True)
        piece = next(line for line in themes.sheet(now, pieces=True).splitlines() if line.startswith('[data-theme="own"]'))
        for said in (themes.sheet(now), piece):
            self.assertIn("rgb(255 224 138 /", said)
            self.assertNotIn("rgb(255 58 34 /", said)

    def test_every_page_waits_for_the_same_sheet_before_it_shows_anything(self):
        for page in (PAGE / "index.html", PAGE / "training" / "index.html"):
            head = page.read_text("utf-8").partition("</head>")[0]
            links = re.findall(r'<link rel="stylesheet" href="([^"]+)"', head)
            self.assertEqual(links[-1], "/underlight/theme.css", "it comes last and may change all before it")
            self.assertLess(head.index("theme.css"), head.index('type="module"'))

    def test_what_was_kept_is_read_whatever_became_of_it(self):
        for kept in (None, 7, [], {"theme": 3, "skin": "velvet", "when": [], "own": "x", "dim": "a", "blur": True, "wallpaper": "../../x.webp", "by_hand": None}, {"own": {"room": "red", "began": "gone", "name": 5}}, {"dim": 1e9, "blur": -4}, {"theme": {}}):
            now = themes.parsed(kept)
            self.assertEqual((now.skin, now.theme, now.when, now.wallpaper), (themes.HANDMADE, themes.FIRST, "night", ""), kept)
            self.assertTrue(0 <= now.dim <= 100 and 0 <= now.blur <= 100)
            themes.sheet(now)


class Choosing(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = root = Path(folder.name)
        self.page = Call("en", "page", places.Places(places.PACK, root, root / "user", root / "input", root / "output", {}), pretend.comfy())
        self.chat = replace(self.page, door="chat", ai="Claude")
        self.addCleanup(mock.patch.dict(requests._asked, clear=True).stop)
        mock.patch.dict(requests._asked, clear=True).start()

    def do(self, call, **given):
        answer = operations.run("choose", given, call)
        self.assertTrue(answer["ok"], answer)
        return answer["result"]

    def picture(self, name="cat.png", size=(40, 30), mode="RGB", **more):
        from PIL import Image

        path = self.root / name
        Image.new(mode, size, "#406080" if mode == "RGB" else (200, 10, 10, 0)).save(path, **more)
        return path

    def test_an_ai_dresses_the_desk_in_one_call(self):
        now = self.do(self.chat, skin="glass", theme="darkroom", when="night", wallpaper=str(self.picture()), dim=60)["look"]
        self.assertEqual((now["skin"], now["theme"], now["dim"], now["by_hand"]), ("glass", "darkroom", 60, ()))
        self.assertTrue(wallpaper.path_of(self.page, now["wallpaper"]))

    def test_what_the_person_chose_is_changed_only_with_their_word(self):
        self.do(self.page, theme="graphite")
        asked = self.do(self.chat, theme="darkroom")
        self.assertEqual(asked["question"], "You set this look yourself. Your AI would like to change it: another theme. Go ahead?")
        self.assertEqual(themes.look(self.page).theme, "graphite")
        self.assertEqual(self.do(self.chat, when="day")["look"]["when"], "day", "they never touched this")
        self.assertIn("asked", self.do(self.chat, theme="darkroom", when="night", wallpaper=str(self.picture())))
        self.do(replace(self.chat, agreed=True), theme="darkroom")
        self.assertEqual(themes.look(self.page).theme, "darkroom")
        self.do(self.page, skin="glass")
        self.assertIn("another skin", self.do(self.chat, skin="handmade")["question"])
        self.assertEqual(themes.look(self.page).skin, "glass")

    def test_their_own_theme_begins_as_the_one_that_lies_there_and_goes_back_to_it(self):
        self.do(self.page, theme="cyanotype")
        self.do(self.page, theme="own")
        own = self.do(self.page, colours={"room": "#123"}, theme_name="  Pine\n wood ")["look"]["own"]
        self.assertEqual((own["began"], own["room"], own["touch"], own["name"]), ("cyanotype", "#112233", themes.theme("cyanotype")["colours"]["touch"], "Pine wood"))
        self.do(self.page, theme="underlight")
        self.assertEqual(self.do(self.page, theme="own")["look"]["own"]["room"], "#112233", "it is still there after another one")
        back = self.do(self.page, colours=dict.fromkeys(palette.PICKED, ""))["look"]["own"]
        self.assertEqual((back["room"], back["name"]), (themes.theme("cyanotype")["colours"]["room"], "Pine wood"))

    def test_a_colour_that_is_none_is_said_so(self):
        for given, code in (({"room": "dark"}, "wrong_argument"), ({"sky": "#123456"}, "not_a_choice")):
            self.assertEqual(operations.run("choose", {"colours": given}, self.chat)["trouble"]["code"], code)

    def test_the_wallpaper_is_a_small_copy_without_notes_and_there_is_one(self):
        from PIL import Image

        exif = Image.Exif()
        exif[0x010E] = "at my home"
        first = self.do(self.chat, wallpaper=str(self.picture("holiday at home.jpg", (8000, 2000), exif=exif)))["look"]["wallpaper"]
        kept = wallpaper.path_of(self.page, first)
        with Image.open(kept) as opened:
            self.assertEqual((opened.size, opened.format, dict(opened.getexif())), ((3840, 960), "WEBP", {}))
        self.assertNotIn(b"home", kept.read_bytes())
        self.assertNotIn("holiday", (self.page.places.data / "settings.json").read_text("utf-8"))
        second = looks.lay(self.page, self.picture("other.png", mode="RGBA").read_bytes(), "other.png")["wallpaper"]
        self.assertEqual([path.name for path in wallpaper.folder(self.page).iterdir()], [second])
        self.assertEqual(self.do(self.page, wallpaper="none")["look"]["wallpaper"], "")
        self.assertEqual([*wallpaper.folder(self.page).iterdir()], [])

    def test_a_picture_from_their_sheets_lies_behind_the_desk_and_the_sheet_stays_as_it_was(self):
        target = self.page.places.output / "underlight" / "fox.png"
        target.parent.mkdir(parents=True)
        self.picture().replace(target)
        paper = sheets.new(self.page, "a fox")
        version = sheets.add(self.page, paper.id, card="", choice="", state="done", picture="underlight/fox.png", pieces=(sheets.Piece("underlight/fox.png"),), width=40, height=30)
        before = sheets.read(self.page, paper.id).told()
        for named in (paper.id, f"{paper.id}/{version.id}"):
            self.assertTrue(self.do(self.page, wallpaper=named)["look"]["wallpaper"])
        self.assertEqual(sheets.read(self.page, paper.id).told(), before)

    def test_a_file_that_is_no_picture_or_far_too_large_ends_in_a_sentence_and_the_old_one_stays(self):
        kept = looks.lay(self.page, self.picture().read_bytes(), "cat.png")["wallpaper"]
        whole = self.picture("whole.png", (300, 300)).read_bytes()
        for body in (b"", b"no picture", whole[: len(whole) // 2]):
            with self.assertRaises(Trouble) as raised:
                looks.lay(self.page, body, "broken.png")
            self.assertEqual(raised.exception.told("en")["say"], "broken.png cannot be opened as a picture. PNG, JPEG, WebP and TIFF work.")
        with mock.patch.object(wallpaper, "LARGEST", 100), self.assertRaises(Trouble) as raised:
            looks.lay(self.page, whole, "huge.png")
        self.assertEqual(raised.exception.code, "wallpaper_too_large")
        self.assertEqual(themes.look(self.page).wallpaper, kept)

    def test_a_page_cannot_name_a_file_of_the_disk(self):
        answer = operations.run("choose", {"wallpaper": str(self.picture())}, self.page)
        self.assertEqual(answer["trouble"]["code"], "wallpaper_not_read")

    def test_the_language_stays_what_it_was_when_an_ai_changes_the_look(self):
        self.do(self.page, language="ja")
        self.do(self.chat, theme="vermilion")
        self.assertEqual(settings.read(self.page)["desk"]["language"], "ja")
        self.assertIn("asked", self.do(self.chat, language="ko"))


class Texts(unittest.TestCase):
    def test_every_theme_and_every_question_has_its_words(self):
        fields = [f"themes.{name}" for name in (*themes.presets(), themes.OWN, *palette.PICKED)] + [f"themes.ask.{name}" for name in ("theme", "when", "colours", "wallpaper", "dim", "blur", "language", "depth", "several")]
        for language in texts.LANGUAGES:
            self.assertEqual([key for key in fields if key not in texts.load(language)], [], language)


if __name__ == "__main__":
    unittest.main()
