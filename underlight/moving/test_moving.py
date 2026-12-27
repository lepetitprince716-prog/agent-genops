import io
import json
import struct
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path
from unittest import mock

from PIL import Image

from underlight.cards import drawing, pretend, shelf, timing
from underlight.hub import jobs, pictures, places, sheets, texts
from underlight.hub.call import Call
from underlight.hub.troubles import Trouble
from underlight.machine import Computer
from underlight.models import choosing
from underlight.moving import desk, film, guard, measures

try:
    import av
except ImportError:
    av = None


def clip(path, count=17, rate=16):
    """A light that walks from left to right, so that every picture is another one."""
    with av.open(str(path), "w") as written:
        stream = written.add_stream("libx264", rate=rate)
        stream.width, stream.height, stream.pix_fmt, stream.options = 160, 96, "yuv420p", {"crf": "4"}
        for number in range(count):
            image = Image.new("RGB", (160, 96), (20, 30, 60))
            image.paste((250, 220, 90), (number * 8, 30, number * 8 + 12, 60))
            written.mux(stream.encode(av.VideoFrame.from_image(image)))
        written.mux(stream.encode(None))


def turned(path, target):
    """The same clip as a telephone writes it that was held upright: the pictures lie on their side, and the file says how they are to be turned."""
    lies, stands = (struct.pack(">9i", *matrix) for matrix in ((1 << 16, 0, 0, 0, 1 << 16, 0, 0, 0, 1 << 30), (0, 1 << 16, 0, -1 << 16, 0, 0, 0, 0, 1 << 30)))
    before, track, after = path.read_bytes().partition(b"tkhd")
    target.write_bytes(before + track + after.replace(lies, stands, 1))


def light_at(image):
    row = [image.convert("RGB").getpixel((x, 45))[0] for x in range(0, image.width, 2)]
    return row.index(max(row)) * 2 * 160 / image.width


class Measures(unittest.TestCase):
    def test_film_is_one_picture_and_then_four_at_a_time(self):
        self.assertEqual([measures.frames(seconds, 16) for seconds in (0.1, 2, 3, 5)], [5, 33, 49, 81])
        self.assertEqual(measures.frames(5, 24), 121)

    def test_the_film_has_the_shape_of_the_picture(self):
        for picture in ((1216, 832), (832, 1216), (1000, 1000), (3000, 1000)):
            for pixels in measures.SIZES.values():
                width, height = measures.size(*picture, pixels, 16)
                self.assertEqual((width % 16, height % 16), (0, 0))
                self.assertAlmostEqual(width / height, picture[0] / picture[1], delta=0.09)
                self.assertAlmostEqual(width * height / pixels, 1, delta=0.08)

    def test_no_picture_is_there_twice_where_two_parts_meet(self):
        parts = [[*"abc"], [*"cde"], [*"efa"]]
        for loop, seen in ((False, "abcdefa"), (True, "abcdef")):
            stays = measures.kept([len(part) for part in parts], loop)
            self.assertEqual("".join("".join(part[its]) for part, its in zip(parts, stays)), seen)
        self.assertEqual([*range(5)][measures.kept([5], True)[0]], [0, 1, 2, 3])

    def test_the_second_model_goes_on_at_the_noise_the_first_one_stopped_at(self):
        slow = [1.0, 0.95, 0.9, 0.85, 0.6, 0.3, 0.0]
        self.assertEqual(measures.hand_over(slow, 0.9), 3)
        self.assertEqual(measures.rest([1.0, 0.94, 0.83, 0.62, 0.0], slow[3]), [0.85, 0.83, 0.62, 0.0])
        self.assertEqual(measures.rest(slow, slow[3]), slow[3:])
        self.assertEqual((measures.hand_over([1.0, 0.5, 0.0], 0.99), measures.hand_over([1.0, 0.99, 0.98, 0.0], 0.1)), (1, 2))

    def test_a_row_of_pictures_says_what_is_wrong_with_it(self):
        self.assertEqual(measures.poses('["a.png", {"picture": "b.png", "seconds": 9}]'), [measures.Pose("a.png", 2), measures.Pose("b.png", 5)])
        self.assertEqual(measures.pairs(measures.poses(["a", "b", "c"]), True), [(0, 1, 2), (1, 2, 2), (2, 0, 2)])
        for wrong in ("", "{}", "[]", '["a.png"]', '[{"seconds": 2}, "b"]', json.dumps(["a"] * 9)):
            with self.assertRaises(measures.NotPoses, msg=wrong):
                measures.poses(wrong)


class Pairs(unittest.TestCase):
    HIGH, LOW = "wan2.2_i2v_high_noise_14B_fp8_scaled.safetensors", "wan2.2_i2v_low_noise_14B_fp8_scaled.safetensors"

    def test_two_that_belong_together_are_taken(self):
        for first, second in ((self.HIGH, self.LOW), ("a/AnimeGen-I2V_high_noise_INT8.safetensors", "b/AnimeGen-I2V_low_noise_INT8.safetensors"), ("Wan2.2-I2V-A14B-HighNoise-Q4.gguf", "Wan2.2-I2V-A14B-LowNoise-Q4.gguf"), ("none", "none"), ("mine-1.safetensors", "mine-2.safetensors"), ("none", self.LOW)):
            self.assertEqual(guard.wrong_pair(first, second), "", first)

    def test_a_swapped_or_mixed_pair_is_refused(self):
        self.assertIn("swapped", guard.wrong_pair(self.LOW, self.HIGH))
        self.assertIn("high half", guard.wrong_pair(self.HIGH, self.HIGH))
        self.assertIn("not made for each other", guard.wrong_pair(self.HIGH, "AnimeGen-I2V_low_noise_INT8.safetensors"))

    def test_the_two_may_be_made_small_in_different_ways_and_come_from_different_days(self):
        for first, second in (
            ("wan2.2_i2v_high_noise_14B_fp16.safetensors", self.LOW),
            ("Wan2.2-I2V-A14B-HighNoise-Q4_K_M.gguf", "Wan2.2-I2V-A14B-LowNoise-Q8_0.gguf"),
            ("Wan2_2-I2V-A14B-HIGH_fp8_e4m3fn_scaled_KJ.safetensors", "Wan2_2-I2V-A14B-LOW_bf16.safetensors"),
            ("wan2.2_i2v_A14b_high_noise_scaled_fp8_e4m3_lightx2v_4step_comfyui_1030.safetensors", "wan2.2_i2v_A14b_low_noise_scaled_fp8_e4m3_lightx2v_4step_comfyui.safetensors"),
            ("Wan22_A14B_T2V_HIGH_Lightning_4steps_lora_250928_rank128_fp16.safetensors", "Wan22_A14B_T2V_LOW_Lightning_4steps_lora_250928_rank64_fp16.safetensors"),
            ("Wan_2_2_I2V_A14B_HIGH_lightx2v_4step_lora_v1030_rank_64_bf16.safetensors", "Wan_2_2_I2V_A14B_LOW_lightx2v_4step_lora_260412_rank_64_fp16.safetensors"),
        ):
            self.assertEqual(guard.wrong_pair(first, second), "", first)
            self.assertIn("swapped", guard.wrong_pair(second, first), first)
        for second in ("wan2.2_t2v_low_noise_14B_fp8_scaled.safetensors", "wan2.2_fun_inpaint_low_noise_14B_fp8_scaled.safetensors"):
            self.assertIn("not made for each other", guard.wrong_pair(self.HIGH, second))

    def test_a_clip_from_words_moves_alike_whichever_moss_draws_its_first_picture(self):
        card = shelf.card(desk.WORDS)
        fast, plain = ({name: node for name, node in card.graph(card.choice(id), {}).items() if not name.startswith("first_")} for id in ("draft", "draft-base"))
        self.assertEqual(fast, plain)
        first = {name.removeprefix("first_"): node for name, node in card.graph(card.choice("draft-base"), {}).items() if name.startswith("first_")}
        drawn = shelf.card("text_to_picture")
        for name, node in drawn.graph(drawn.choice("moss"), {}).items():
            if name in ("model", "taught", "shift", "structure", "early", "nothing", "guide", "steps", "stepper"):
                same = {port: value for port, value in node["inputs"].items() if not isinstance(value, list)}
                self.assertEqual((first[name]["class_type"], {port: first[name]["inputs"][port] for port in same}), (node["class_type"], same), name)

    def test_the_cards_load_pairs_that_belong_together(self):
        for name in (desk.MOVE, desk.BETWEEN, desk.WORDS):
            card = shelf.card(name)
            for choice in card.choices:
                for node in card.graph(choice, {}).values():
                    if node["class_type"] == "UnderlightMovingPair":
                        given = node["inputs"]
                        self.assertEqual(guard.wrong_pair(given["first"], given["second"]) + guard.wrong_pair(given["quick_first"], given["quick_second"]), "")


class Desk(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        for name in ("input", "output"):
            (self.root / name).mkdir()
        self.comfy = pretend.comfy()
        started = mock.patch.object(jobs, "start")
        self.started = started.start()
        self.addCleanup(started.stop)
        there = mock.patch.object(drawing, "missing", return_value=[])
        there.start()
        self.addCleanup(there.stop)
        large = mock.patch.object(choosing, "computer", lambda: Computer("a card", 16, 64))
        large.start()
        self.addCleanup(large.stop)
        self.sheet = sheets.new(self.call(), "the cat").id
        self.drawn("v1", 1216, 832)

    def call(self, door="page"):
        root = self.root
        return Call("en", door, places.Places(places.PACK, root, root / "user", root / "input", root / "output", {}), self.comfy)

    def drawn(self, name, width=1216, height=832, card="", source=""):
        Image.new("RGB", (width, height), (40, 90, 120)).save(self.root / "output" / f"{name}.png")
        return sheets.add(self.call(), self.sheet, card=card, choice="", state="done", picture=f"{name}.png", pieces=(sheets.Piece(f"{name}.png"),), width=width, height=height, source=source)

    def moved(self, **given):
        given = {"idea": "snow falls", "card": desk.MOVE, "sheet": self.sheet, **given}
        answer = drawing.make(self.call(), **given)
        return sheets.read(self.call(), self.sheet).version(answer.result["version"])

    def film(self, version):
        clip(self.root / "output" / "film.mp4")
        Image.new("RGB", (160, 96)).save(self.root / "output" / "film.png")
        return sheets.change(self.call(), self.sheet, version, state="done", picture="film.png", width=160, height=96, pieces=(sheets.Piece("film.png"), sheets.Piece("film.mp4", "clip", {"rate": 16})))

    def said(self):
        return [value for node in self.started.call_args.args[1].values() for value in node["inputs"].values() if not isinstance(value, list)]


class Moving(Desk):
    def test_what_was_asked_for_reaches_the_graph(self):
        self.moved(settings={"seconds": 4.5, "size": "720p", "loop": True, "seed": 7})
        for value in (4.5, "720p", True, 7, "snow falls", "v1.png [output]"):
            self.assertIn(value, self.said())

    def test_too_long_a_clip_comes_to_what_the_model_can_do_and_says_so(self):
        answer = drawing.make(self.call(), "snow falls", card=desk.MOVE, sheet=self.sheet, settings={"seconds": 12})
        self.assertEqual(answer.result["brought_to"], {"seconds": 5})

    def test_another_try_starts_from_the_same_picture(self):
        first = self.moved()
        self.film(first.id) if av else sheets.change(self.call(), self.sheet, first.id, state="done", picture="v1.png")
        second = self.moved(idea="the ear twitches")
        self.assertEqual((first.source, second.source), ("v1", "v1"))
        self.assertIn("v1.png [output]", self.said())

    def test_a_longer_or_larger_clip_is_told_to_take_longer(self):
        card = shelf.card(desk.MOVE)
        choice = card.choice("careful")
        plain, longer, larger = (timing.work(card, choice, [card.settings(given, choice)]) for given in ({}, {"seconds": 5}, {"size": "720p"}))
        self.assertAlmostEqual(plain, 1, delta=0.01)
        self.assertGreater(longer, 1.5)
        self.assertGreater(larger, 1.9)

    def test_a_way_never_taken_here_is_told_by_the_draft(self):
        first = self.moved()
        sheets.change(self.call(), self.sheet, first.id, state="done", seconds=50, picture="v1.png")
        said = lambda model, card=desk.MOVE, **settings: desk.time_to_move(self.call(), card, model, settings).result["seconds"]
        self.assertAlmostEqual(said("draft"), 50, delta=1)
        self.assertTrue(50 < said("lively") < said("careful"))
        self.assertGreater(said("careful", seconds=5), said("careful"))
        self.assertGreater(said("draft", desk.BETWEEN, poses=[{"seconds": 5}, {}]), said("draft", desk.BETWEEN, poses=[{"seconds": 1}, {}]))
        self.assertEqual(said("small"), 0)

    def test_the_small_model_offers_no_loop(self):
        with self.assertRaises(Trouble) as caught:
            self.moved(model="small", settings={"loop": True})
        self.assertEqual(caught.exception.code, "dial_not_here")

    def test_an_ai_is_told_how_to_write_for_it(self):
        answer = drawing.make(self.call("chat"), "snow falls", card=desk.MOVE, sheet=self.sheet)
        self.assertIn("One subject, one action", answer.result["writing"])
        self.started.assert_not_called()


class Rows(Desk):
    def between(self, poses):
        return self.moved(card=desk.BETWEEN, settings={"poses": poses})

    def test_versions_and_files_stand_in_one_row(self):
        self.drawn("v2")
        Image.new("RGB", (400, 300)).save(self.root / "input" / "mine.png")
        version = self.between(["v1", {"version": "v2", "seconds": 3}, {"file": "mine.png"}])
        self.assertEqual(version.settings["poses"], [{"version": "v1", "seconds": 2}, {"version": "v2", "seconds": 3}, {"file": "mine.png", "seconds": 2}])
        given = next(json.loads(value) for value in self.said() if isinstance(value, str) and value.startswith("["))
        self.assertEqual([pose["picture"] for pose in given], ["v1.png [output]", "v2.png [output]", "mine.png"])

    def test_no_row_and_too_short_a_row_say_what_is_missing(self):
        for poses, code in (([], "poses_missing"), (["v1"], "wrong_poses"), ([{"file": "../secret.png"}, "v1"], "no_such_picture")):
            with self.assertRaises(Trouble) as caught:
                self.between(poses)
            self.assertEqual(caught.exception.code, code)
        self.started.assert_not_called()


@unittest.skipUnless(av, "needs PyAV, which comes with ComfyUI")
class Film(Desk):
    def test_a_picture_is_taken_out_where_one_stopped(self):
        version = self.film(self.moved().id)
        path = self.root / "output" / "film.mp4"
        self.assertEqual(film.facts(path), film.Facts(17, 16.0, 160, 96))
        for number, x in ((0, 0), (5, 40), (-1, 128), (99, 128)):
            self.assertAlmostEqual(light_at(film.picture(path, number)), x, delta=3, msg=number)
        kept = desk.keep_frame(self.call(), "0.5", self.sheet, version.id).result
        self.assertEqual(kept["second"], 0.5)
        top = sheets.read(self.call(), self.sheet).version()
        self.assertEqual((top.id, top.source, top.card, top.state, top.width), (kept["version"], version.id, "", "done", 160))
        self.assertAlmostEqual(light_at(Image.open(self.root / "output" / top.picture)), 64, delta=3)

    def test_a_kept_picture_moves_on_from_itself(self):
        self.film(self.moved().id)
        kept = desk.keep_frame(self.call(), sheet=self.sheet).result["version"]
        self.assertEqual(self.moved(idea="and on").source, kept)

    def test_no_clip_no_picture_of_it(self):
        with self.assertRaises(Trouble) as caught:
            desk.keep_frame(self.call(), sheet=self.sheet)
        self.assertEqual((caught.exception.code, caught.exception.repairs[0].do), ("no_clip_here", "make"))

    def test_an_ai_sees_moments_of_it(self):
        version = self.film(self.moved().id)
        with mock.patch.object(pictures, "_wall", wraps=pictures._wall) as wall:
            pictures.for_ai(self.call(), self.sheet, version.id)
        images, names = wall.call_args.args
        self.assertEqual((len(images), names[0], names[-1]), (6, "0.0 s", "1.0 s"))

    def test_what_one_posts_moves_and_keeps_its_speed(self):
        version = self.film(self.moved().id)
        path = self.root / "output" / film.__name__.rsplit(".")[-1]
        for body, kind in ((film.as_gif(path.with_suffix(".mp4")), "GIF"), (film.as_webp(path.with_suffix(".mp4")), "WEBP")):
            target = self.root / f"posted.{kind}"
            target.write_bytes(body)
            with Image.open(target) as image:
                self.assertEqual((image.format, image.n_frames, image.info.get("loop")), (kind, 17, 0))
                long = 0
                for number in range(image.n_frames):
                    image.seek(number)
                    image.load()
                    long += image.info["duration"]
                self.assertAlmostEqual(long, 17 * 62.5, delta=40, msg=kind)
                self.assertAlmostEqual(light_at(image), 128, delta=4, msg=kind)
        self.assertEqual(version.pieces[1].kind, "clip")

    def test_a_clip_of_any_speed_becomes_a_gif(self):
        for rate in (12.5, 13.83, 14.4, 23.976):
            path = self.root / f"{rate}.mp4"
            clip(path, 41, Fraction(str(rate)))
            with self.subTest(rate), Image.open(io.BytesIO(film.as_gif(path))) as image:
                long = sum(image.seek(number) or image.info["duration"] for number in range(image.n_frames))
                self.assertEqual(image.n_frames, 41)
                self.assertAlmostEqual(long, 41_000 / rate, delta=40)

    def test_a_clip_filmed_upright_stands_upright_in_all_that_is_taken_from_it(self):
        flat, path = self.root / "flat.mp4", self.root / "upright.mp4"
        clip(flat)
        turned(flat, path)
        taken = {"cover": film.upright(path, 0), "picture": film.picture(path, 0), "strip": film.strip(path)[0][0]}
        taken |= {kind: Image.open(io.BytesIO(made(path))) for kind, made in (("gif", film.as_gif), ("webp", film.as_webp))}
        for name, image in taken.items():
            with self.subTest(name):
                self.assertEqual(image.size, (96, 160))
                above, below = (image.convert("RGB").getpixel((50, y))[0] for y in (6, 153))
                self.assertGreater(above, below + 150)

    def test_what_is_given_away_has_no_words_in_it(self):
        path = self.root / "with-words.mp4"
        clip(path)
        told = self.root / "told.mp4"
        with av.open(str(path)) as opened, av.open(str(told), "w", options={"movflags": "use_metadata_tags"}) as written:
            written.metadata["prompt"] = "the secret garden"
            stream = written.add_stream_from_template(opened.streams.video[0])
            for packet in opened.demux(video=0):
                if packet.dts is not None:
                    packet.stream = stream
                    written.mux(packet)
        self.assertIn(b"secret garden", told.read_bytes())
        clean = self.root / "clean.mp4"
        clean.write_bytes(film.without_words(told))
        self.assertNotIn(b"secret garden", clean.read_bytes())
        self.assertEqual(film.facts(clean).frames, 17)


class Failing(unittest.TestCase):
    def failure(self, kind, message="", **begin):
        return jobs.Failure(kind, message, graph={"1": {"class_type": "UnderlightMovingStart", "inputs": {"size": "720p", "seconds": 5, **begin}}})

    def test_too_large_a_clip_offers_a_smaller_one_until_there_is_none(self):
        for kind, code in (("torch.OutOfMemoryError", "clip_card_full"), ("underlight.moving.guard.MemoryRanOut", "clip_memory_full")):
            trouble = desk._explain(None, self.failure(kind))
            self.assertEqual((trouble.code, trouble.repairs[0].given["settings"]), (code, {"size": "480p", "seconds": 2}))
            self.assertEqual(desk._explain(None, self.failure(kind, size="480p", seconds=2)).repairs, ())

    def test_other_cards_are_left_to_others(self):
        self.assertIsNone(desk._explain(None, jobs.Failure("torch.OutOfMemoryError", "", graph={"1": {"class_type": "KSampler", "inputs": {}}})))

    def test_memory_is_only_called_full_when_nothing_can_be_moved_to_the_disk(self):
        import importlib.util

        if not importlib.util.find_spec("psutil"):
            self.skipTest("needs psutil, which comes with ComfyUI")
        for free, moved, stops in ((8, 95, False), (0.3, 40, False), (0.3, 97, True)):
            with mock.patch("psutil.virtual_memory", return_value=mock.Mock(available=free * 2**30, total=32 * 2**30)), mock.patch("psutil.swap_memory", return_value=mock.Mock(percent=moved)):
                if stops:
                    self.assertRaises(guard.MemoryRanOut, guard.watch_memory)
                else:
                    guard.watch_memory()


class Words(unittest.TestCase):
    def test_every_label_of_the_sheets_is_there(self):
        for name in (desk.MOVE, desk.BETWEEN, desk.WORDS):
            known = texts.load("en")
            for choice in shelf.card(name).choices:
                recipe = shelf.card(name).recipe(choice)
                for part in recipe["steps"].values():
                    self.assertIn(f"card.{name}.{part}", known)


if __name__ == "__main__":
    unittest.main()
