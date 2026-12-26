import json
from unittest import mock

from underlight.cards import sets, wearing
from underlight.cards.test_batch import CARD, Desk
from underlight.hub import operations


class Sets(Desk):
    def do(self, what, door="page", /, **given):
        answer = operations.run(what, given, self.call(door))
        self.assertTrue(answer["ok"], answer)
        return answer["result"]

    def trouble(self, what, door="page", /, **given):
        return operations.run(what, given, self.call(door))["trouble"]

    def names(self):
        return [one["name"] for one in self.do("list_sets")["sets"]]

    def setUp(self):
        super().setUp()
        here = mock.patch.object(sets, "missing", return_value=[])
        here.start()
        self.addCleanup(here.stop)

    def test_three_are_there_from_the_start_and_nothing_is_written_for_them(self):
        ideas, poster, wallpaper = self.do("list_sets")["sets"]
        self.assertEqual((ideas["name"], ideas["holds"], poster["name"], poster["holds"]), ("Ideas", ["Draft", "20 images", "Variety 80"], "Poster", ["HD", "2:3"]))
        self.assertEqual((wallpaper["name"], wallpaper["holds"], [one["name"] for one in wallpaper["shapes"]]), ("Wallpaper", ["HD", "9:16 / 16:9 / 21:9"], ["Phone", "Computer", "Ultrawide"]))
        self.assertFalse((self.call().places.data / "sets.json").exists())
        self.do("forget_set", id=ideas["id"])
        self.assertEqual(self.names(), ["Poster", "Wallpaper"])

    def test_one_that_was_renamed_and_put_away_comes_back_whole(self):
        wallpaper = self.do("list_sets")["sets"][2]
        self.do("change_set", id=wallpaper["id"], name="Desk walls")
        back = self.do("keep_set", **self.do("forget_set", id=wallpaper["id"])["again"])["set"]
        self.assertEqual((back["name"], back["shapes"]), ("Desk walls", wallpaper["shapes"]))

    def test_somebodys_own_set_keeps_its_name_when_one_of_that_name_is_added(self):
        own = {"id": "s-abc", "name": "壁纸", "model": "", "settings": {"shape": "square"}}
        folder = self.call().places.data
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "sets.json").write_text(json.dumps({"sets": [own]}), encoding="utf-8")
        self.assertEqual([one["id"] for one in self.do("list_sets")["sets"]], ["s-abc"])

    def test_the_settings_of_the_page_are_kept_whole_and_without_words_and_seed(self):
        kept = self.do("keep_set", name=" 海报  夜 ", model="moss-turbo", settings={"cfg": 2.2, "shape": "wide", "quality": "hd", "count": 2, "seed": 5, "negative": "text"})["set"]
        self.assertEqual(kept["name"], "海报 夜")
        self.assertEqual(kept["settings"], {**CARD.tested(CARD.choice("moss-turbo")), "cfg": 2.2, "width": 1440, "height": 960, "quality": "hd", "count": 2})
        self.assertEqual(kept["holds"], ["HD", "2 images", "3:2", "CFG 2.2"])

    def test_one_of_the_same_name_is_replaced_where_it_lies(self):
        first = self.do("keep_set", name="Daily", model="anima", settings={"count": 1})["set"]
        self.do("keep_set", name="Night", model="anima", settings={"count": 1})
        second = self.do("keep_set", name="daily", model="krea2", settings={"count": 2})["set"]
        self.assertEqual((first["id"], self.names()), (second["id"], ["Ideas", "Poster", "Wallpaper", "daily", "Night"]))

    def test_without_a_name_it_is_called_after_what_it_holds(self):
        for _ in range(2):
            self.do("keep_set", model="anima", settings={"quality": "hd", "shape": "square"})
        self.assertEqual(self.names()[3:], ["HD 1:1", "HD 1:1 2"])

    def test_a_sheet_gives_what_its_picture_was_drawn_with(self):
        sheet = self.make(model="moss-turbo", settings={"count": 2, "variety": 70, "cfg": 2.2, "seed": 9})["sheet"]
        self.drawn(sheet)
        self.do("turn_by_hand", sheet=sheet, settings={"cfg": 1.5})
        kept = self.do("keep_set", "chat", name="this", sheet=sheet)["set"]
        self.assertEqual((kept["model"], {name: kept["settings"].get(name) for name in ("cfg", "count", "variety", "quality", "seed", "varied")}), ("moss-turbo", {"cfg": 2.2, "count": 2, "variety": 70, "quality": "standard", "seed": None, "varied": None}))

    def test_a_wall_gives_drafts_in_its_shape(self):
        sheet = self.do("draw", idea="a kite", model="krea2", settings={"quality": "draft", "shape": "wide", "count": 12})["sheet"]
        self.drawn(sheet, arrived=12)
        its = self.do("keep_set", name="wall", sheet=sheet)["set"]["settings"]
        self.assertEqual((its["quality"], its["count"], its["width"], its["height"], its["steps"]), ("draft", 12, 1216, 832, CARD.tested(CARD.choice("krea2"))["steps"]))

    def test_it_is_laid_down_by_name_and_counts_as_the_persons_own(self):
        self.do("keep_set", name="Night", model="moss-turbo", settings={"cfg": 2.2, "count": 2, "variety": 10})
        sheet = self.make(settings={"set": "night"})["sheet"]
        top = self.top(sheet)
        self.assertEqual((top.choice, top.settings["cfg"], top.batch), ("moss-turbo", 2.2, {"count": 2, "variety": 10, "quality": "standard"}))
        self.assertTrue({"cfg", "model"} <= {*top.touched})
        self.assertEqual(self.trouble("make", "chat", sheet=sheet, settings={"cfg": 1})["code"], "person_holds")

    def test_what_stands_beside_it_goes_on_top(self):
        self.do("keep_set", name="Night", model="moss-turbo", settings={"cfg": 2.2, "shape": "wide", "count": 2})
        top = self.top(self.make(settings={"set": "Night", "shape": "square", "count": 1, "cfg": 1.5})["sheet"])
        self.assertEqual((top.settings["width"], top.settings["height"], top.settings["cfg"], top.batch["count"]), (1152, 1152, 1.5, 1))
        top = self.top(self.make(model="krea2", settings={"set": "Night"})["sheet"])
        self.assertEqual((top.choice, top.settings["width"], top.settings["height"], top.batch["count"]), ("krea2", 1216, 832, 2))

    def test_it_takes_the_place_of_all_that_lay_on_the_sheet(self):
        sheet = self.make(model="moss-turbo", settings={"cfg": 2.2, "steps": 18, "count": 1})["sheet"]
        self.drawn(sheet, arrived=1)
        self.do("keep_set", name="Plain", model="moss-turbo", settings={"count": 4})
        self.do("draw", idea="a cat", sheet=sheet, settings={"set": "Plain"})
        its, tested = self.top(sheet).settings, CARD.tested(CARD.choice("moss-turbo"))
        self.assertEqual((its["cfg"], its["steps"]), (tested["cfg"], tested["steps"]))

    def test_ideas_and_poster_draw_from_either_door(self):
        self.do("draw", idea="a kite", model="anima", settings={"set": "找灵感"})
        self.assertEqual(len(self.sent[1]), 20)
        sheet = self.make(model="moss-turbo", settings={"set": "s-poster"})["sheet"]
        self.assertEqual((self.top(sheet).batch["quality"], self.top(sheet).settings["height"]), ("hd", 1440))

    def test_a_wall_goes_on_as_single_pictures(self):
        sheet = self.do("draw", idea="a kite", model="moss-turbo", settings={"quality": "draft"})["sheet"]
        self.drawn(sheet, arrived=20)
        self.do("keep_set", name="Plain", model="moss-turbo", settings={"quality": "standard", "count": 2})
        self.assertIn("writing", self.do("make", "chat", sheet=sheet, settings={"set": "Plain"}))
        self.do("draw", idea="a kite", sheet=sheet, settings={"set": "Plain"})
        self.assertEqual((self.top(sheet).card, len(self.sent[1])), ("text_to_picture", 2))

    def test_one_nobody_kept_and_a_card_it_is_not_for(self):
        told = self.trouble("make", "chat", idea="x", prompt="x", settings={"set": "Postr"})
        self.assertEqual((told["code"], told["facts"]["nearest"]), ("unknown_set", "Poster"))
        self.assertEqual(self.trouble("make", "chat", idea="x", card="enlarge", settings={"set": "Poster"})["code"], "not_a_choice")
        self.assertEqual(self.trouble("keep_set", settings={"cfg": 2})["code"], "argument_missing")

    def test_a_name_and_a_place_are_changed_and_one_put_away_comes_back(self):
        self.do("change_set", id="s-poster", name="Print", before="s-ideas")
        self.assertEqual(self.names(), ["Print", "Ideas", "Wallpaper"])
        self.assertEqual(self.trouble("change_set", id="s-ideas", name="print")["code"], "set_name_taken")
        again = self.do("forget_set", id="s-poster")["again"]
        self.do("keep_set", **again)
        self.assertEqual(self.names(), ["Print", "Ideas", "Wallpaper"])
        self.do("change_set", id="s-ideas", before="last")
        self.assertEqual(self.names(), ["Print", "Wallpaper", "Ideas"])

    def test_a_wallpaper_is_drawn_in_the_shape_of_the_screen_and_comes_back_whole(self):
        for shape, size in (("9:16", (864, 1536)), ("16:9", (1536, 864)), ("21:9", (1536, 640))):
            top = self.top(self.make(model="moss-turbo", settings={"set": "壁纸", "shape": shape})["sheet"])
            self.assertEqual((top.settings["width"], top.settings["height"], top.batch["quality"]), (*size, "hd"))
        again = self.do("forget_set", id="s-wallpaper")["again"]
        self.assertEqual(self.names(), ["Ideas", "Poster"])
        self.assertEqual(len(self.do("keep_set", **again)["set"]["shapes"]), 3)

    def test_who_kept_sets_before_there_were_wallpapers_gets_them_once(self):
        self.do("change_set", id="s-poster", before="s-ideas")
        file = self.call().places.data / "sets.json"
        kept = json.loads(file.read_text("utf-8"))
        file.write_text(json.dumps({"sets": [one for one in kept["sets"] if one["id"] != "s-wallpaper"]}), "utf-8")
        self.assertEqual(self.names(), ["Poster", "Wallpaper", "Ideas"])
        self.do("forget_set", id="s-wallpaper")
        self.assertEqual(self.names(), ["Poster", "Ideas"])

    def test_what_is_not_here_any_more_is_named(self):
        with mock.patch.object(sets, "missing", return_value=[{"id": "x"}]), mock.patch.object(wearing, "is_here", return_value=False), mock.patch.object(wearing, "known", return_value=("ink", None)):
            self.do("keep_set", name="Ink", model="anima", settings={"styles": [{"name": "ink.safetensors", "strength": 0.9}]})
            told = self.do("list_sets")["sets"][3]
        self.assertEqual(told["lacks"], [CARD.choice("anima").model, "ink.safetensors"])
        self.assertIn("ink 0.9", told["holds"])

    def test_an_ai_hears_of_them_while_there_are_any(self):
        self.assertIn("Poster (HD, 2:3)", self.do("list_cards", "chat", card="text_to_picture")["their_sets"])
        for id in ("s-ideas", "s-poster", "s-wallpaper"):
            self.do("forget_set", id=id)
        self.assertNotIn("their_sets", self.do("list_cards", "chat", card="text_to_picture"))
