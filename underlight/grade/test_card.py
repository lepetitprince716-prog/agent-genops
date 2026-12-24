"""The card on a sheet: from the page, from an AI, back from the editor, and over a whole clip."""
from __future__ import annotations

import base64
import copy
import hashlib
import io
import sys
import unittest
from dataclasses import replace
from fractions import Fraction
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

try:
    import av
except ImportError:
    av = None

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from underlight.cards import drawing, from_editor, on_the_canvas, turning
from underlight.cards.test_cards import Desk
from underlight.circle import marks
from underlight.drawings import desk as drawings
from underlight.flats.colour import oklab
from underlight.grade import clip, cube, desk, match, numbers, place, pretend
from underlight.grade.work import Grade
from underlight.hub import places, sheets
from underlight.hub.troubles import Trouble
from underlight.moving import film

EVENING = {"warmth": 0.5, "exposure": -0.3, "shadows_hue": 280, "shadows_strength": 0.4}


def filmed(path: Path, frames: int = 12, size: tuple[int, int] = (96, 64), kind: str = "yuv420p") -> None:
    """A square that wanders over a ramp, at uneven moments, with a tone beside it. The sound begins before the picture does."""
    with av.open(str(path), "w") as written:
        sound = written.add_stream("aac", rate=48000)
        sound.layout = "mono"
        stream = written.add_stream("libx264", rate=24, options={"crf": "4", "bf": "0"})
        stream.width, stream.height, stream.pix_fmt = *size, kind
        stream.codec_context.colorspace, stream.codec_context.color_range = 1, 1
        stream.time_base = stream.codec_context.time_base = Fraction(1, 24000)
        moment = 0
        for number in range(frames):
            picture = np.zeros((size[1], size[0], 3), np.uint8)
            picture[..., :] = np.linspace(20, 235, size[0], dtype=np.uint8)[None, :, None]
            picture[8:40, number * 4 : number * 4 + 24] = (180, 60, 40)
            frame = av.VideoFrame.from_ndarray(picture, format="rgb24").reformat(format=kind, dst_colorspace=1)
            frame.pts, frame.time_base = moment, Fraction(1, 24000)
            moment += 1000 if number % 4 else 1700
            written.mux(stream.encode(frame))
        written.mux(stream.encode(None))
        for number in range(24):
            tone = (np.sin((np.arange(1024) + number * 1024) * 0.05) * 0.3).astype(np.float32)[None]
            heard = av.AudioFrame.from_ndarray(tone, format="fltp", layout="mono")
            heard.sample_rate, heard.pts = 48000, number * 1024
            written.mux(sound.encode(heard))
        written.mux(sound.encode(None))


def seen(path: Path) -> list[tuple[Fraction, np.ndarray]]:
    with av.open(str(path)) as opened:
        return [(frame.pts * frame.time_base, frame.to_ndarray(format="rgb24", src_colorspace=1).astype(np.float32) / 255) for frame in opened.decode(video=0)]


def heard(path: Path) -> list[tuple[int, str]]:
    with av.open(str(path)) as opened:
        return [(packet.pts, hashlib.sha256(bytes(packet)).hexdigest()) for packet in opened.demux(audio=0) if packet.dts is not None]


class OnASheet(Desk):
    def setUp(self) -> None:
        super().setUp()
        (self.root / "input").mkdir()
        Image.fromarray(np.rint(pretend.PICTURES["night"]() * 255).astype(np.uint8)).save(self.root / "input" / "night.png")
        self.sheet = drawings.bring_drawing(self.call("page"), "night.png", whole=True).result["sheet"]

    def graph(self) -> dict:
        return self.started.call_args.args[1]

    def grade(self) -> dict:
        return next(node["inputs"] for node in self.graph().values() if node["class_type"] in ("UnderlightGrade", "UnderlightGradeClip"))

    def paper(self) -> sheets.Sheet:
        return sheets.read(self.call("page"), self.sheet)

    def draw(self, door: str = "page", idea: str = "x", **settings: object) -> sheets.Version:
        drawing.make(self.call(door), idea, card="grade", sheet=self.sheet, settings=settings)
        paper = self.paper()
        # nobody draws here, so the version takes the picture it came from
        first = paper.version("v1")
        return sheets.change(self.call(door), self.sheet, paper.now, state="done", picture=first.picture, pieces=first.pieces, width=first.width, height=first.height) or self.paper().version(paper.now)

    def test_every_number_reaches_the_picture(self) -> None:
        self.draw(**EVENING)
        self.assertEqual({name: self.grade()[name] for name in EVENING}, EVENING)

    def test_a_version_is_called_by_what_was_done(self) -> None:
        self.draw(look="lamplight")
        self.draw(warmth=0.5, exposure=-1, **{name: 0 for name in numbers.NAMES if name not in ("warmth", "exposure")})
        self.assertEqual([version.idea for version in self.paper().versions[1:]], ["Lamplight", "darker, warmer"])

    def test_what_an_ai_turned_stands_on_the_page_and_is_not_the_persons(self) -> None:
        self.draw("chat", look="lamplight")
        turning.turn_values(replace(self.call("chat"), ai="Claude"), {"warmth": 0.5}, why="like dusk", sheet=self.sheet)
        shown = desk.take_colours(self.call("page"), self.sheet).result
        self.assertEqual((shown["said"]["warmth"], shown["by"], shown["why"]), (0.5, "Claude", "like dusk"))
        drawn = self.draw(tint=0.3)
        self.assertEqual((drawn.settings["warmth"], drawn.settings["tint"], drawn.settings["exposure"]), (0.5, 0.3, shown["said"]["exposure"]))
        self.assertIn("tint", drawn.touched)
        self.assertNotIn("warmth", drawn.touched)
        self.assertEqual((drawn.by[""], drawn.by["warmth"]), ("the person", "Claude"))

    def test_colour_never_piles_up(self) -> None:
        self.draw(warmth=0.5)
        self.draw(tint=0.3)
        last = self.paper().versions[-1]
        self.assertEqual((last.source, last.settings["picture"], last.settings["warmth"], last.settings["tint"]), ("v1", "v1", 0.5, 0.3))

    def test_an_ai_that_names_no_number_gets_an_even_light(self) -> None:
        self.draw("chat", "make it nicer")
        tidy = desk.take_colours(self.call("page"), self.sheet, "v1").result["tidy"]
        self.assertEqual({name: self.grade()[name] for name in numbers.NAMES}, {name: tidy.get(name, 0) for name in numbers.NAMES})
        self.assertFalse(numbers.rests(self.grade()))
        self.assertEqual(self.paper().versions[-1].idea, "make it nicer")

    def test_another_picture_lends_its_colours(self) -> None:
        Image.fromarray(np.rint(pretend.PICTURES["skin"]() * 255).astype(np.uint8)).save(self.root / "input" / "lamp.png")
        self.draw("chat", "like the lamp", like={"file": "lamp.png"})
        self.assertGreater(self.grade()["warmth"], 0.1)
        page = desk.colours_like(self.call("page"), self.sheet, "v1", {"file": "lamp.png"}).result["said"]
        self.assertEqual({name: page.get(name, 0) for name in numbers.NAMES}, {name: self.grade()[name] for name in numbers.NAMES})

    def test_a_place_stays_or_changes_alone(self) -> None:
        paper = self.paper()
        with Image.open(desk.path_of(self.call("page"), self.sheet, "v1")) as picture:
            marked = np.zeros((picture.height, picture.width), np.uint8)
            marked[: picture.height // 2, : picture.width // 2] = 255
            mark = marks.keep(self.call("page"), paper.id, "v1", picture, marked)
        for only in (False, True):
            share = desk.share_of_place(self.call("page"), self.sheet, "v1", mark, only).result["share"]
            grey = np.asarray(Image.open(io.BytesIO(base64.b64decode(share.partition(",")[2]))))
            inside, outside = grey[grey.shape[0] // 4, grey.shape[1] // 4], grey[-2, -2]
            self.assertEqual((inside, outside), (255, 0) if only else (0, 255))
        self.draw(place=mark, only_there=True, warmth=0.3)
        self.assertEqual((self.grade()["place"], self.grade()["only_there"]), (mark, True))
        self.draw(place="", warmth=0.3)
        self.assertEqual(self.grade()["place"], "")

    def test_a_cube_goes_in_and_out(self) -> None:
        text = cube.written(cube.of(Grade(numbers.read(EVENING)).of), "evening")
        for door in ("page", "chat"):
            kept = desk.bring_cube(self.call("page"), "Evening.cube", text).result["cube"]
            self.draw(door, "x", cube=kept, cube_amount=0.5)
            self.assertEqual((self.grade()["cube"], self.grade()["cube_amount"]), (kept, 0.5))
        saved = Path(desk.save_cube(self.call("page"), self.sheet, said={"cube": kept}, folder=str(self.root)).result["file"])
        self.assertLess(np.abs(cube.read(saved.read_text(encoding="utf-8")).table - cube.read(text).table).max(), 1e-5)
        with self.assertRaises(Trouble) as caught:
            desk.save_cube(self.call("chat"), self.sheet, "v1")
        self.assertEqual(caught.exception.code, "nothing_graded")

    def test_a_cube_that_is_too_fine_is_told_with_the_size_to_export(self) -> None:
        with self.assertRaises(Trouble) as caught:
            desk.bring_cube(self.call("page"), "a.cube", "LUT_3D_SIZE 256\n0 0 0\n")
        self.assertEqual(caught.exception.code, "cube_too_fine")

    def test_a_brought_cube_is_kept_whole_or_not_at_all(self) -> None:
        text = cube.written(cube.of(Grade(numbers.read(EVENING)).of, 2), "evening")
        with mock.patch.object(places.os, "replace", side_effect=OSError(28, "No space left on device")), self.assertRaises(OSError):
            desk.bring_cube(self.call("page"), "Evening.cube", text)
        self.assertEqual([*(self.root / "input").rglob("*.cube")], [])
        kept = desk.bring_cube(self.call("page"), "\U0001f305" * 80 + ".cube", text).result["cube"]
        self.assertEqual((self.root / "input" / kept).read_text(encoding="utf-8"), text)

    def test_what_is_no_cube_and_what_is_not_there_is_said(self) -> None:
        for given, code in ((lambda: desk.bring_cube(self.call("page"), "a.cube", "hello"), "not_a_cube"), (lambda: self.draw("chat", cube="C:/nowhere/a.cube"), "no_such_file"), (lambda: self.draw("page", like={"file": "../../outside.png"}), "no_such_file")):
            with self.assertRaises(Trouble) as caught:
                given()
            self.assertEqual(caught.exception.code, code)

    def test_what_the_page_opens_with(self) -> None:
        fresh = desk.take_colours(self.call("page"), self.sheet).result
        self.assertEqual((fresh["version"], fresh["graded"]), ("v1", False))
        self.draw(**EVENING)
        again = desk.take_colours(self.call("page"), self.sheet).result
        self.assertEqual((again["version"], again["graded"], {name: again["said"][name] for name in EVENING}), ("v1", True, EVENING))

    def test_what_is_turned_in_the_editor_comes_back(self) -> None:
        self.draw(**EVENING)
        graph, mark = copy.deepcopy(self.graph()), on_the_canvas.lay_sheet(self.call("page"), self.sheet).result["document"]["extra"]["underlight"]
        for node in graph.values():
            if "warmth" in node["inputs"]:
                node["inputs"]["warmth"] = -0.25
        version, _ = from_editor.keep(self.call("page"), graph, mark)
        self.assertEqual((version.settings["warmth"], version.settings["exposure"], version.settings["picture"]), (-0.25, EVENING["exposure"], "v1"))


@unittest.skipUnless(av, "needs PyAV, which comes with ComfyUI")
class OverAClip(OnASheet):
    def setUp(self) -> None:
        super().setUp()
        filmed(self.root / "input" / "square.mp4")
        self.sheet = drawings.bring_drawing(self.call("page"), "square.mp4", "square").result["sheet"]

    def test_a_clip_from_outside_is_graded_as_one(self) -> None:
        version = self.paper().version("v1")
        self.assertEqual((version.width, version.height, [piece.kind for piece in version.pieces], version.pieces[1].facts["frames"]), (96, 64, ["picture", "clip"], 12))
        for door in ("page", "chat"):
            self.draw(door, "x", warmth=0.4)
            self.assertIn("UnderlightGradeClip", {node["class_type"] for node in self.graph().values()})
        with self.assertRaises(Trouble) as caught:
            self.draw(place="underlight/x.png")
        self.assertEqual(caught.exception.code, "clip_has_no_place")

    test_a_place_stays_or_changes_alone = None


@unittest.skipUnless(av, "needs PyAV, which comes with ComfyUI")
class Frames(unittest.TestCase):
    def setUp(self) -> None:
        folder = places.ForNow()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def test_every_frame_is_graded_like_a_picture_and_keeps_its_moment(self) -> None:
        for size, kind in (((96, 64), "yuv420p"), ((90, 66), "yuv444p10le")):
            source, target = self.root / f"{kind}.mp4", self.root / f"{kind}-graded.mp4"
            filmed(source, size=size, kind=kind)
            grade = Grade(numbers.read(EVENING))
            done = clip.graded(source, target, grade)
            before, after = seen(source), seen(target)
            self.assertEqual((done.frames, len(after)), (12, 12))
            self.assertEqual([moment for moment, _ in before], [moment for moment, _ in after])
            self.assertEqual(heard(source), heard(target))
            for (_, old), (_, new) in zip(before, after):
                self.assertLess(np.abs(grade.on(old) - new).mean() * 255, 2.5)
            with av.open(str(target)) as opened:
                its = opened.streams.video[0].codec_context
                self.assertEqual((its.pix_fmt, its.colorspace), (kind, 1))

    def test_a_clip_at_rest_shifts_no_colour(self) -> None:
        filmed(self.root / "still.mp4")
        clip.graded(self.root / "still.mp4", self.root / "same.mp4", Grade())
        for (_, old), (_, new) in zip(seen(self.root / "still.mp4"), seen(self.root / "same.mp4")):
            self.assertLess(abs(float((old - new).mean())) * 255, 0.4)

    def test_a_copy_to_give_away_keeps_the_sound(self) -> None:
        filmed(self.root / "still.mp4")
        (self.root / "given.mp4").write_bytes(film.without_words(self.root / "still.mp4"))
        self.assertEqual(heard(self.root / "still.mp4"), heard(self.root / "given.mp4"))


class Matching(unittest.TestCase):
    def test_night_stays_night_and_every_picture_keeps_its_character(self) -> None:
        for name, made in pretend.PICTURES.items():
            picture = made()
            tidied = Grade(numbers.read(match.tidied(picture))).on(picture)
            self.assertLess(abs(float(oklab(tidied)[..., 0].mean() - oklab(picture)[..., 0].mean())), 0.09, name)

    def test_a_warm_picture_lends_its_warmth(self) -> None:
        cold, warm = pretend.PICTURES["snow"](), pretend.PICTURES["skin"]()
        made = Grade(numbers.read(match.like(cold, warm))).on(cold)
        way = lambda picture: oklab(picture)[..., 2].mean()  # noqa: E731
        self.assertGreater(way(made), way(cold) + 0.3 * (way(warm) - way(cold)))


class Places(unittest.TestCase):
    def test_the_edge_of_a_place_follows_what_is_drawn(self) -> None:
        picture = np.full((200, 300, 3), 0.9, np.float32)
        picture[50:150, 100:200] = (0.2, 0.1, 0.4)
        marked = np.zeros((200, 300), np.float32)
        marked[46:154, 96:204] = 1
        only, other = place.share(marked, picture, True), place.share(marked, picture, False)
        self.assertEqual((only[100, 150], only[10, 10], other[100, 150], other[10, 10]), (1, 0, 0, 1))
        self.assertGreater(only[100, 104], 0.9)


if __name__ == "__main__":
    unittest.main()
