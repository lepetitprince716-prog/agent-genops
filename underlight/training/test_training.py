import contextlib
import hashlib
import io
import json
import os
import struct
import subprocess
import zipfile
import sys
import tarfile
import tempfile
import threading
import time
import unittest
from dataclasses import asdict, replace
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image, ImageCms, ImageDraw
from PIL.PngImagePlugin import PngInfo

from underlight.cards import shelf
from underlight.hub import nearest, operations, places, requests, settings, tasks, texts
from underlight.hub.call import Call
from underlight.hub.troubles import Trouble
from underlight.models import catalogue
from underlight.models.breaking_server import BreakingServer
from underlight.training import card, checking, choosing, comparing, describing, dressing, files, imaging, keeper, keeping, looking_over, recipes, running, standing, state, trainers, trying, tuning, ways, words
from underlight.training.files import Lock
from underlight.training.trainers import about, fetching, installing

HERE = Path(__file__).parent


def drawing(seed: int, size=(900, 900)) -> Image.Image:
    chance = np.random.default_rng(seed)
    image = Image.new("RGB", size, (238, 226, 200))
    draw = ImageDraw.Draw(image)
    for _ in range(5):
        x, y, r = chance.integers(100, size[0] - 100), chance.integers(100, size[1] - 100), chance.integers(40, 180)
        draw.ellipse((x - r, y - r, x + r, y + r), fill=tuple(int(v) for v in chance.integers(40, 230, 3)), outline=(30, 26, 40), width=6)
    return image


def changed_over() -> bytes:
    """A profile that is not sRGB: red and green stand in each other's place."""
    told = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    for one, other in (("sRGB".encode("utf-16-be"), "Mine".encode("utf-16-be")), (b"rXYZ", b"...."), (b"gXYZ", b"rXYZ"), (b"....", b"gXYZ")):
        told = told.replace(one, other)
    return told


def style_file(path: Path, notes: dict[str, str]) -> bytes:
    body = bytes(range(64))
    header = json.dumps({"__metadata__": notes, "lora_down": {"dtype": "F32", "shape": [4, 4], "data_offsets": [0, 64]}}).encode()
    path.write_bytes(struct.pack("<Q", len(header)) + header + body)
    return body


def header_of(path: Path) -> tuple[dict, bytes]:
    raw = path.read_bytes()
    length, = struct.unpack("<Q", raw[:8])
    return json.loads(raw[8:8 + length]), raw[8 + length:]


class Home(unittest.TestCase):
    def setUp(self):
        hold = places.ForNow()
        self.addCleanup(hold.cleanup)
        self.base = Path(hold.name) / "我的 base"
        self.base.mkdir()
        for name in ("user", "output", "comfy"):
            (self.base / name).mkdir()
        self.call = self.here({"loras": (self.base / "models" / "loras",)})

    def here(self, models):
        found = places.Places(HERE.parent, self.base / "comfy", self.base / "user", self.base / "input", self.base / "output", models)
        return Call("en", "shell", found, None)

    def job(self, pictures=3, **more) -> state.Training:
        recipe = asdict(recipes.recipes()["anima-style"])
        job = state.new(self.call, "Ink: dots?", "style", recipe, "@dots7")
        place = state.folder(self.call, job.id)
        (place / "pictures").mkdir()
        kept = []
        for number in range(1, pictures + 1):
            file = f"{number:04}.png"
            drawing(number).save(place / "pictures" / file)
            kept.append(state.Picture(number, file, f"C:/private/{number}.png", 900, 900, words=f"no humans, ball, ground, plate {number}, day", written_by="An AI"))
        return state.save(place, replace(job, pictures=tuple(kept), looked_over=True, may_be_seen=True, **more))

    def finished(self) -> state.Training:
        job = self.job()
        place = state.folder(self.call, job.id)
        (place / "run").mkdir()
        self.body = style_file(place / "run" / "v1.safetensors", {"ss_output_name": "private", "ss_training_started_at": "1797973426"})
        run = state.Run(100, 100, 16, state="done", step=100, versions=(state.Version("v1", 100, "run/v1.safetensors"),))
        return state.save(place, replace(job, run=run))


class Descriptions(unittest.TestCase):
    def test_what_teaches_nothing_or_names_the_style_is_sent_back(self):
        for text, code in (("beautiful, cat, sitting, sofa", "quality"), ("cat, flat color, sitting, sofa", "manner"), ("cat, sofa", "few"), ("猫, 沙发, 坐, 白天", "language"), ("dots7, cat, sofa, day", "trigger")):
            self.assertIn(code, [found for found, _ in words.faults(text, "tags", trigger="@dots7")], text)

    def test_plain_descriptions_pass(self):
        self.assertEqual(words.faults("1girl, red scarf, bench, park, day", "tags", trigger="@dots7"), [])
        self.assertEqual(words.faults('A sign that says "開店" hangs over the door of a small bakery on a quiet street.', "prose"), [])

    def test_what_the_person_reads_has_the_commas_of_their_language(self):
        for line, better in (("红色的船, 海,白天", "红色的船，海，白天"), ("赤い船, 海, 昼", "赤い船、海、昼"), ("빨간 배, 바다", "빨간 배, 바다"), ("1girl, red coat", "1girl, red coat"), ("红色的船, day", "红色的船，day")):
            self.assertEqual(words.in_their_language(line), better)

    def test_the_trigger_comes_first(self):
        self.assertEqual(words.finished(words.tidy("Red_Scarf, cat, cat.", "tags"), "tags", "@dots7"), "@dots7, red scarf, cat")


class LookingOver(unittest.TestCase):
    def found(self, images):
        with tempfile.TemporaryDirectory() as folder:
            traits = []
            for number, image in enumerate(images):
                image.save(Path(folder) / f"{number}.png")
                traits.append(imaging.traits(Path(folder) / f"{number}.png"))
        return {(f.number, f.code, f.like) for f in looking_over.look_over(range(1, len(images) + 1), [i.size for i in images], [()] * len(images), traits)}

    def test_copies_mirrors_small_ones_and_strips_are_found_and_nothing_else(self):
        first = drawing(1)
        images = [first, drawing(2), first.resize((700, 700)), drawing(2).transpose(Image.Transpose.FLIP_LEFT_RIGHT), drawing(3, (300, 300)), drawing(4, (1800, 500))]
        found = self.found(images)
        self.assertIn((3, 1), {(number, like) for number, code, like in found if code in ("copy", "near_copy")})
        self.assertIn((4, "mirror", 2), found)
        self.assertIn((5, "small", 0), found)
        self.assertIn((6, "strip", 0), found)
        self.assertEqual({number for number, _, _ in found}, {3, 4, 5, 6})

    def test_a_thin_line_in_the_folder_hides_no_odd_picture(self):
        usual = [drawing(seed, (600, 600)) for seed in range(12)]
        odd = Image.effect_noise((600, 600), 120).convert("RGB")
        self.assertIn((13, "more_detail", 0), self.found([*usual, odd, Image.new("RGB", (1500, 4), (90, 90, 90))]))

    def test_every_kind_of_file_becomes_a_plain_picture(self):
        with tempfile.TemporaryDirectory() as folder:
            place = Path(folder)
            see_through = drawing(1).convert("RGBA")
            see_through.putalpha(Image.new("L", see_through.size, 0))
            see_through.save(place / "a.png")
            drawing(2).convert("CMYK").save(place / "b.jpg")
            drawing(3).save(place / "c.gif", save_all=True, append_images=[drawing(4)])
            for name, change in (("a.png", "see_through"), ("b.jpg", ""), ("c.gif", "first_frame")):
                made = imaging.prepare(place / name, place / "out", 1 << 20)
                file = next(place.glob("out*"))
                with Image.open(file) as opened:
                    self.assertEqual(opened.mode, "RGB", name)
                    if name == "a.png":
                        self.assertEqual(opened.getpixel((450, 450)), (255, 255, 255))
                if change:
                    self.assertIn(change, made.changes)
                file.replace(place / f"done-{name}")

    def test_a_photograph_gives_its_pixels_and_not_where_and_by_whom_it_was_taken(self):
        exif = Image.Exif()
        exif[0x013B] = "Mariette Duval"
        exif[0x010E] = "Mariette's garden"
        note = PngInfo()
        note.add_text("parameters", "Mariette in the garden")
        xmp = b"<x:xmpmeta>Mariette</x:xmpmeta>"
        kinds = {"a.jpg": {"xmp": xmp, "comment": b"Mariette", "progressive": True}, "a.png": {"pnginfo": note}, "a.webp": {"xmp": xmp}, "b.webp": {"xmp": xmp, "lossless": True}}
        with tempfile.TemporaryDirectory() as folder:
            place = Path(folder)
            (place / "made").mkdir()
            for name, more in kinds.items():
                drawing(1, (300, 300)).save(place / name, exif=exif, icc_profile=ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes(), **more)
                with (place / name).open("ab") as file:
                    file.write(b"Mariette behind the end")
                made = place / "made" / imaging.prepare(place / name, place / "made" / name.replace(".", "_"), 1 << 20).file
                self.assertNotIn(b"Mariette", made.read_bytes(), name)
                self.assertEqual(made.suffix, (place / name).suffix)
                with Image.open(place / name) as before, Image.open(made) as after:
                    self.assertEqual((before.convert("RGB").tobytes(), before.info["icc_profile"]), (after.convert("RGB").tobytes(), after.info["icc_profile"]), name)
                    self.assertFalse(after.getexif())

    def prepared(self, image: Image.Image, kind="png", **more) -> tuple[Image.Image, tuple[str, ...]]:
        with tempfile.TemporaryDirectory() as folder:
            image.save(Path(folder) / f"a.{kind}", **more)
            made = imaging.prepare(Path(folder) / f"a.{kind}", Path(folder) / "out", 1 << 20)
            with Image.open(Path(folder) / made.file) as opened:
                return opened.convert("RGB"), made.changes

    def test_what_is_see_through_lies_on_white_whatever_its_colours_are_written_in(self):
        cut = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        cut.paste((200, 60, 60, 255), (16, 16, 48, 48))
        for mode in ("RGBA", "LA"):
            made, changes = self.prepared(cut.convert(mode), icc_profile=changed_over())
            self.assertEqual((made.getpixel((2, 2)), made.getpixel((32, 32)) != (255, 255, 255)), ((255, 255, 255), True), mode)
            self.assertIn("see_through", changes)

    def test_a_palette_has_the_colours_of_its_profile_too(self):
        made, _ = self.prepared(Image.new("RGB", (64, 64), (200, 60, 60)).quantize(4), icc_profile=changed_over())
        self.assertLess(np.abs(np.subtract(made.getpixel((9, 9)), (60, 200, 60))).max(), 3)

    def test_sixteen_bits_of_grey_keep_their_light(self):
        for order, kind, more in (("<u2", "png", {}), ("<u2", "png", {"icc_profile": changed_over()}), ("<u2", "tif", {}), (">u2", "tif", {})):
            made, _ = self.prepared(Image.fromarray(np.repeat(np.array([0, 10000, 30000], order), 64).reshape(3, 64)), kind, **more)
            self.assertEqual([made.getpixel((9, row)) for row in range(3)], [(value,) * 3 for value in (0, 39, 117)], (order, kind, *more))

    def test_something_that_is_no_picture_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "a.png").write_bytes(b"not a picture")
            with self.assertRaises(imaging.Unreadable):
                imaging.prepare(Path(folder) / "a.png", Path(folder) / "out", 1 << 20)


class Recipes(unittest.TestCase):
    def test_every_recipe_names_models_and_ways_to_draw_that_exist(self):
        known = catalogue()
        for name, recipe in recipes.recipes().items():
            if recipe.bundle:
                self.assertIn(recipe.bundle, known["bundles"], name)
                self.assertEqual(set(recipe.files.values()), set(known["bundles"][recipe.bundle]["files"]), name)
                self.assertEqual(recipe.smallest_card, known["bundles"][recipe.bundle]["needs"]["card_gb"], name)
            if "card" in recipe.draws_with:
                shelf.card(recipe.draws_with["card"]).choice(recipe.draws_with["choice"])
            else:
                self.assertTrue((HERE / "graphs" / recipe.draws_with["graph"]).is_file(), name)
            self.assertTrue(recipe.licence and recipe.source, name)
            # Somebody has to have trained it for real; where nothing can be fetched yet, the answer names the trainer's home.
            self.assertTrue([told for told in about.everyone().values() if recipe.base in told.bases and (told.fetch or any(one.base == recipe.base for one in told.tried))], name)


class Ordered(unittest.TestCase):
    def test_of_two_trainers_tried_alike_the_one_that_leaves_out_less_comes_first(self):
        told = about.everyone()
        whole, small = ways.Way(told["sd-scripts"], None, mib=9966, tested="short"), ways.Way(told["Fizgig"], None, mib=8666, tested="short", left_out=("conv_rank", "conv_alpha"))
        self.assertLess(whole.place, small.place)
        self.assertLess(replace(small, left_out=()).place, whole.place, "with nothing left out the smaller one is first again")
        self.assertLess(replace(small, tested="whole").place, whole.place, "a whole training still counts before everything else")


class Folders(unittest.TestCase):
    def test_a_folder_is_made_anew_while_a_program_is_still_leaving_it(self):
        with tempfile.TemporaryDirectory() as home:
            folder = Path(home) / "try"
            folder.mkdir()
            (folder / "log.txt").write_text("the last run", encoding="utf-8")
            with subprocess.Popen([sys.executable, "-c", "import time; log = open('log.txt'); print('inside', flush=True); time.sleep(0.5)"], cwd=folder, stdout=subprocess.PIPE) as leaving:
                leaving.stdout.readline()
                files.anew(folder)
            self.assertEqual(list(folder.iterdir()), [])


class LaidOut(Home):
    """What the trainer finds in its folder."""

    def prepared(self, job):
        place = state.folder(self.call, job.id)
        with mock.patch.object(card, "memory", lambda: card.Memory(16384, 15000)):
            running._prepare(state.read(self.call, job.id), recipes.Recipe(**job.recipe), "sd-scripts", place)
        return {path.name for path in (place / "run" / "pictures").iterdir()}

    def test_a_picture_left_out_after_a_try_is_not_learnt_from(self):
        job = self.job(4)
        place = state.folder(self.call, job.id)
        running.lay_out(job, place)
        checking.train_check(self.call, job.id, leave_out=[2])
        self.assertEqual(self.prepared(job), {f"000{number}.{kind}" for number in (1, 3, 4) for kind in ("png", "txt")})

    def test_what_was_prepared_with_other_values_is_not_taken_for_the_new_ones(self):
        job = self.job(2)
        made = state.folder(self.call, job.id) / "run" / "prepared" / "0001_1024x1024.safetensors"
        made.parent.mkdir(parents=True)
        made.write_bytes(b"of another size")
        self.prepared(job)
        self.assertFalse(made.exists())


class Paced(unittest.TestCase):
    def test_a_trainer_that_does_not_tell_its_speed_is_timed_from_outside(self):
        pace = keeper.Pace()
        self.assertEqual([pace.at(step, now) for step, now in ((0, 100), (1, 130), (9, 141))], [0, 0, 0])
        self.assertAlmostEqual(pace.at(31, 172), 1.4)
        self.assertAlmostEqual(pace.at(101, 280), 1.5)


LISTED = "torch==2.0 \\\n    --hash=sha256:a\n"


class Fetched(Home):
    """A trainer of two small files, its program text as a zip and one wheel, from servers that misbehave."""

    def setUp(self):
        super().setUp()
        for patch in (mock.patch.dict(nearest._known, clear=True), mock.patch.dict(nearest.NUMBERS, pauses=[0.01], tries=2)):
            patch.start()
            self.addCleanup(patch.stop)
        packed = io.BytesIO()
        with zipfile.ZipFile(packed, "w") as box:
            box.writestr("sd-88ff/train.py", "print()")
        self.packed = packed.getvalue()
        self.pin = {"packages": str(self.base / "packages.txt"), "version": "1", "licence": "x", "files": [self.file("words.txt", b"words" * 9000)],
                    "source": {"url": self.serve(self.packed), "bytes": len(self.packed), "digest": hashlib.sha256(b"train.py\0" + hashlib.sha256(b"print()").digest()).hexdigest()}}
        self.trainers = {"small": self.pin}
        self.pins = {"describer": {}, "uv": self.file("uv.whl", self.uv(), inside="uv.exe", program=hashlib.sha256(b"uv").hexdigest()), "python": {version: self.file("20251007/p%2B1.tar.gz", b"python" * 10, version=version) for version in ("3.12", "3.13")}}
        self.wheel = self.file("torch-2.0-py3-none-any.whl", bytes(7000))
        self.wheels = {self.pin["packages"]: {self.wheel["to"]: self.wheel}}
        (self.base / "packages.txt").write_text(LISTED, encoding="utf-8")
        self.ran = []
        for patch in (mock.patch.object(trainers, "pins", lambda: self.pins), mock.patch.object(installing, "pins", lambda: self.pins), mock.patch.object(trainers, "fetched", lambda: self.trainers | {"describer": {}}), *(mock.patch.object(part, "wheels", lambda pin: self.wheels[pin["packages"]]) for part in (trainers, installing)), mock.patch.object(installing, "_run", self.run_)):
            patch.start()
            self.addCleanup(patch.stop)

    def uv(self) -> bytes:
        packed = io.BytesIO()
        with zipfile.ZipFile(packed, "w") as box:
            box.writestr("uv.exe", "uv")
        return packed.getvalue()

    def serve(self, body: bytes, way: str = "good") -> str:
        server = BreakingServer(body)
        self.addCleanup(server.close)
        return server.link(way)

    def file(self, to: str, body: bytes, **more) -> dict:
        return {"url": self.serve(body, "good") + "/" + to if "/" in to else self.serve(body), "to": to, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest(), **more}

    def run_(self, folder, words, tick):
        self.ran.append(words)
        if "install" in words:
            for wheel in Path(words[words.index("--find-links") + 1]).iterdir():
                name, version = wheel.name.split("-")[:2]
                there = trainers.site(folder)
                (there / f"{name}-{version}.dist-info").mkdir(parents=True, exist_ok=True)
                (there / f"{name}.py").write_text(name)
                (there / f"{name}-{version}.dist-info" / "RECORD").write_text(f"{name}.py,,\n{name}-{version}.dist-info/RECORD,,\n../../Scripts/{name}.exe,,\n")
            self.asked = Path(words[-1]).read_text(encoding="utf-8")

    def get(self, name="small") -> tasks.Task:
        return tasks.wait(installing.get_trainer(self.call, name).result["task"], 60)

    def test_all_of_it_arrives_through_one_loader_and_uv_asks_nobody(self):
        seen = []
        with mock.patch.object(tasks.events, "tell", lambda kind, task=None, **more: seen.append(task["done"])):
            task = self.get()
        self.assertEqual((task.state, task.trouble), ("done", None))
        self.assertEqual(seen, sorted(seen))
        self.assertTrue(set(seen) >= {len(self.packed)}, "the zip of the trainer is counted too")
        self.assertTrue((trainers.home(self.call) / "small" / "source" / "train.py").is_file())
        install, = [words for words in self.ran if "install" in words]
        self.assertTrue({"--offline", "--no-index", "--require-hashes"} <= set(install))
        self.assertFalse((trainers.home(self.call) / "arriving").exists())

    def test_the_second_trainer_borrows_what_both_need_and_fetches_the_rest(self):
        self.get()
        own = self.file("tiny_tool-1.0-py3-none-any.whl", bytes(300))
        self.wheels[str(self.base / "both")] = {self.wheel["to"]: self.wheel, own["to"]: own}
        (self.base / "both").write_text(LISTED + "tiny.tool==1.0 \\\n    --hash=sha256:b\n", encoding="utf-8")
        other = self.trainers["other"] = {**self.pin, "packages": str(self.base / "both")}
        elsewhere = {**other, "python": "3.13"}
        self.assertEqual(trainers.download_bytes(self.call, elsewhere) - trainers.download_bytes(self.call, other), self.wheel["bytes"], "another Python cannot use them")
        self.wheel["url"] = "https://example.invalid/"
        self.assertEqual(self.get("other").state, "done")
        self.assertEqual(self.asked, f"tiny_tool==1.0 --hash=sha256:{own['sha256']}\n")
        there = trainers.site(trainers.home(self.call) / "other")
        self.assertEqual({path.name for path in there.iterdir()}, {"torch.py", "torch-2.0.dist-info", "tiny_tool.py", "tiny_tool-1.0.dist-info"})
        self.assertFalse((there.parents[1] / "Scripts" / "torch.exe").exists())

    def test_packages_that_nobody_made_a_wheel_of_are_led_to(self):
        packed = io.BytesIO()
        with tarfile.open(fileobj=packed, mode="w:gz") as box:
            for name in ("lib-1/src/lib/__init__.py", "lib-1/src/library.py", "lib-1/tests/big.py"):
                entry = tarfile.TarInfo(name)
                entry.size = 4
                box.addfile(entry, io.BytesIO(b"a=1\n"))
        content, total = hashlib.sha256(b"a=1\n").digest(), hashlib.sha256()
        for name in ("src/lib/__init__.py", "src/library.py", "tests/big.py"):
            total.update(name.encode() + b"\0" + content)
        self.pin |= {"paths": ["src"], "beside": [{"name": "my-lib", "version": "1.2.dev0", "inside": "src/lib", "url": self.serve(packed.getvalue()), "bytes": len(packed.getvalue()), "digest": total.hexdigest()}]}
        self.assertEqual(self.get().state, "done")
        folder = trainers.home(self.call) / "small"
        self.assertEqual([path.relative_to(folder).as_posix() for path in (folder / "beside").rglob("*.py")], ["beside/my-lib/src/lib/__init__.py"])
        ways = [(trainers.site(folder) / line).resolve() for line in (trainers.site(folder) / "trainer.pth").read_text(encoding="utf-8").splitlines()]
        self.assertEqual(ways, [(folder / "source" / "src").resolve(), (folder / "beside" / "my-lib" / "src").resolve()])
        import importlib.metadata
        self.assertEqual([one.version for one in importlib.metadata.distributions(path=[str(trainers.site(folder))]) if one.metadata.get("Name") == "my-lib"], ["1.2.dev0"])

    def test_what_did_not_arrive_is_named_with_its_address_and_a_folder(self):
        for way, code in (("always_breaks", "training_download_failed"), ("last_byte", "training_download_changed")):
            self.wheel["url"] = self.serve(bytes(7000), way)
            task = self.get()
            self.assertEqual((task.trouble["code"], task.trouble["repairs"][0]["do"]), (code, "get_trainer"))
            for part in (self.wheel["to"], self.wheel["url"], str(trainers.home(self.call) / "arriving" / "wheels")):
                self.assertIn(part, task.trouble["say"])
        folder = trainers.home(self.call) / "arriving" / "wheels"
        (folder / "torch-2.0-py3-none-any (1).whl").write_bytes(bytes(7000))
        with mock.patch.object(installing, "_run"):
            self.assertEqual(self.get().state, "done", "the file from the browser is taken")

    def test_a_uv_that_lies_there_is_only_run_when_it_is_the_right_one(self):
        chosen = self.base / "chosen"
        uv = chosen / "underlight-trainers" / "uv" / "uv.exe"
        uv.parent.mkdir(parents=True)
        uv.write_bytes(b"of somebody else")
        tasks.wait(installing.get_trainer(self.call, "small", str(chosen)).result["task"], 60)
        self.assertEqual(uv.read_bytes(), b"uv")

    def test_the_question_tells_of_a_python_that_lies_there_already(self):
        chosen = self.base / "chosen"
        asked = lambda: installing._asks(self.call, "small", str(chosen))["what"]["text"]
        self.assertEqual(asked(), "training.fetch.program")
        (chosen / "underlight-trainers" / "small" / "env").mkdir(parents=True)
        self.assertEqual(asked(), "training.fetch.there")
        settings.change(self.call, "training", trainers_folder=str(chosen / "underlight-trainers"))
        self.assertEqual(asked(), "training.fetch.program", "the one we use is ours")

    def test_what_the_person_has_in_the_chosen_folder_stays(self):
        chosen = self.base / "chosen"
        for name in ("cache", "python", "uv", "arriving", "small"):
            (chosen / name).mkdir(parents=True)
            (chosen / name / "mine.txt").write_text("mine")
        self.assertEqual(installing._asks(self.call, "small", str(chosen))["folder"], str(chosen / "underlight-trainers"))
        self.assertEqual(tasks.wait(installing.get_trainer(self.call, "small", str(chosen)).result["task"], 60).state, "done")
        self.assertEqual(installing._root(self.call, str(chosen)), trainers.home(self.call), "named again it is the same place")
        thrown = []
        with mock.patch.object(installing, "_to_bin", thrown.append):
            installing.remove_trainer(self.call, "small")
        self.assertIn(trainers.home(self.call) / "small", thrown)
        self.assertTrue(all(chosen / "underlight-trainers" in path.parents for path in thrown), thrown)
        self.assertEqual(len(list(chosen.glob("*/mine.txt"))), 5)

    def test_a_folder_chosen_for_an_earlier_version_loses_nothing_of_the_persons(self):
        chosen = self.base / "chosen"
        for name in ("cache", "python", "uv", "arriving", "small"):
            (chosen / name).mkdir(parents=True)
            (chosen / name / "mine.txt").write_text("mine")
        settings.change(self.call, "training", trainers_folder=str(chosen))
        thrown = []
        with mock.patch.object(installing, "_to_bin", thrown.append):
            installing.remove_trainer(self.call, "small")
        self.assertEqual(thrown, [])
        self.assertEqual(tasks.wait(installing.get_trainer(self.call, "small").result["task"], 60).state, "done")
        self.assertEqual(len(list(chosen.glob("*/mine.txt"))), 5)


class Kept(Home):
    def keep(self, job, **more):
        return keeping.train_keep(self.call, job.id, version="v1", **more).result

    def test_the_file_holds_the_same_weights_and_nothing_private(self):
        job = self.finished()
        told = self.keep(job)
        file = self.base / "models" / "loras" / told["file"]
        header, body = header_of(file)
        self.assertEqual(body, self.body)
        notes = header["__metadata__"]
        self.assertEqual((notes["modelspec.trigger_phrase"], notes["ss_base_model_version"], notes["modelspec.title"]), ("@dots7", "anima", "Ink: dots?"))
        written = json.dumps(header) + file.with_suffix(".json").read_text(encoding="utf-8")
        for private in ("private", "1797973426", "plate 1", str(self.base.name), job.id):
            self.assertNotIn(private, written)

    def test_it_goes_where_this_comfyui_keeps_styles_even_before_that_folder_exists(self):
        elsewhere = self.base.parent / "shared loras"
        elsewhere.mkdir()
        self.call = self.here({"loras": (elsewhere, self.base / "models" / "loras", self.base / "output" / "loras")})
        (self.base / "comfy" / "models" / "loras").mkdir(parents=True)
        self.keep(self.finished())
        self.assertEqual(list(elsewhere.iterdir()) + list((self.base / "comfy" / "models" / "loras").iterdir()), [])
        self.assertEqual(len(list((self.base / "models" / "loras" / "underlight").glob("*.safetensors"))), 1)

    def test_keeping_again_replaces_and_another_style_of_that_name_stays(self):
        job = self.finished()
        self.assertEqual(self.keep(job)["file"], self.keep(job)["file"])
        self.assertNotEqual(self.keep(self.finished())["file"], self.keep(job)["file"])

    def test_nothing_is_kept_before_somebody_looked(self):
        with self.assertRaises(Trouble) as raised:
            keeping.train_keep(self.call, self.finished().id)
        self.assertEqual(raised.exception.code, "training_not_compared")


class Compared(unittest.TestCase):
    def sheet(self, answers):
        columns = ({"id": "without", "version": "", "strength": 0}, *({"id": v, "version": v, "strength": 1} for v in ("v1", "v2", "v3")))
        return state.Comparison(columns, tuple({"id": row} for row in "abcdef"), {}, answers)

    def test_a_style_that_was_not_learnt_is_called_so(self):
        for answers, expected in (({row: ["v2", "v3"] for row in "abcde"} | {"f": []}, ("v2", 5, "learnt")), ({"a": ["v3"], "b": ["v3"], "c": ["v3"], "d": [], "e": [], "f": []}, ("v3", 3, "usable")), ({row: [] for row in "abcdef"}, ("v1", 0, "not_learnt"))):
            self.assertEqual(comparing.verdict(self.sheet(answers)), expected)

    def test_an_answer_for_a_picture_that_is_not_there_is_refused(self):
        for given in ({"a": ["v9"]}, {"z": ["v1"]}, {"a": ["without"]}):
            with self.assertRaises(Trouble):
                comparing._answered(self.sheet({}), given)

    def test_the_style_sits_between_the_model_and_all_that_used_it(self):
        chosen = shelf.card("text_to_picture")
        for name in ("anima", "moss"):
            graph = chosen.graph(chosen.choice(name), {"prompt": "x", "seed": 1, "shape": "square"})
            users = {n for n, node in graph.items() if ["model", 0] in node["inputs"].values()}
            dressed = dressing.put_on(graph, {"class_type": "UnderlightTrainedStyle", "inputs": {"strength": 0.8}})
            self.assertTrue(users, name)
            self.assertEqual({n for n, node in dressed.items() if ["model", 0] in node["inputs"].values()}, {"style"}, name)
            self.assertEqual({n for n, node in dressed.items() if ["style", 0] in node["inputs"].values()}, users, name)


class Drawn(Home):
    """The comparison while ComfyUI draws it: every picture is one colour, made from the words, the version and the strength it was asked for."""

    def setUp(self):
        super().setUp()
        self.training = self.finished()
        self.place = state.folder(self.call, self.training.id)
        self.page = replace(self.call, door="page")
        self.begun, self.go_on = threading.Event(), threading.Event()
        for name, stand_in in (("_can_draw", lambda *_: None), ("graph", lambda job, row, column: (row, column)), ("as_comfy_names", lambda call, model, drawn: drawn), ("_one", self.one)):
            hold = mock.patch.object(comparing, name, stand_in)
            hold.start()
            self.addCleanup(hold.stop)
        self.addCleanup(self.over)

    def one(self, call, drawn, progress, done):
        self.begun.set()
        self.go_on.wait(20)
        return Image.new("RGB", (8, 8), self.colour(*drawn))

    def colour(self, row, column):
        return tuple(hashlib.sha256(f"{row['words']} {column['version']} {column['strength']}".encode()).digest()[:3])

    def over(self):
        self.go_on.set()
        while task := comparing.drawing(self.training.id):
            tasks.wait(task.id, 20)

    def drawn(self, which) -> list[tuple]:
        """What does not show what its row and its column say, once all is drawn."""
        self.over()
        sheet = getattr(state.load(self.place), which)
        wrong = [(row["id"], column["id"]) for row, column in sheet.missing]
        for row, column in ((row, column) for row in sheet.rows for column in sheet.columns if (row["id"], column["id"]) not in wrong):
            with Image.open(self.place / "sheet" / sheet.cells[f"{row['id']}/{column['id']}"]) as opened:
                if opened.getpixel((0, 0)) != self.colour(row, column):
                    wrong.append((row["id"], column["id"]))
        return wrong

    def test_other_ideas_get_pictures_of_their_own_although_the_first_ones_are_being_drawn(self):
        comparing.train_compare(self.page, self.training.id, ideas=["cat, roof, night, moon"])
        self.assertTrue(self.begun.wait(20))
        comparing.train_compare(self.page, self.training.id, ideas=["ship, sea, day, wind"])
        self.assertEqual(self.drawn("comparison"), [])

    def test_the_strengths_are_drawn_although_the_versions_still_are(self):
        comparing.train_compare(self.page, self.training.id, ideas=["cat, roof, night, moon"])
        self.assertTrue(self.begun.wait(20))
        comparing.train_compare(self.page, self.training.id, strength_of="v1")
        self.assertEqual((self.drawn("strengths"), self.drawn("comparison")), ([], []))


class Theirs(Home):
    """A trainer the person has already is asked for before anything is copied, and is the one that trains."""

    def setUp(self):
        super().setUp()
        self.call = replace(self.call, agreed=True)
        self.pictures = self.base / "mine"
        self.pictures.mkdir()
        drawing(1).save(self.pictures / "1.png")
        for patch in (mock.patch.object(card, "memory", lambda: card.Memory(16000, 15000)),):
            patch.start()
            self.addCleanup(patch.stop)

    def test_it_is_taken_from_the_folder_that_was_named(self):
        house = self.base / "kohya"
        for mark in about.everyone()["sd-scripts"].houses[0].marks:
            (house / mark).parent.mkdir(parents=True, exist_ok=True)
            (house / mark).touch()
        told = choosing.train_pictures(self.call, str(self.pictures), "Ink", trainer_folder=str(house)).result
        self.assertEqual(state.read(self.call, told["training"]).hands, {"trainer": "sd-scripts", "folder": str(house), "by": "ai"})

    def test_a_folder_without_one_is_said_before_a_training_is_begun(self):
        with self.assertRaises(Trouble) as raised:
            choosing.train_pictures(self.call, str(self.pictures), "Ink", trainer_folder=str(self.pictures))
        self.assertEqual((raised.exception.code, state.recent(self.call)), ("training_no_trainer_there", []))


class Allowed(Home):
    """A program from a folder of the person's runs only after they said yes to exactly this one."""

    def setUp(self):
        super().setUp()
        self.chat, self.page = replace(self.call, door="chat", can_ask=True), replace(self.call, door="page", can_ask=True)
        self.training = self.job(30)
        self.copy = self.house("given")
        self.started, real = [], subprocess.Popen
        plan = trainers.Plan("", "", "", "", "anima", "", "", {}, "", {}, 1, 1, 1, "")
        for patch in (mock.patch.object(card, "memory", lambda: card.Memory(16000, 15000)), mock.patch.object(running, "ready", lambda *_: ways.Way(self.copy.about, self.copy)), mock.patch.object(ways, "plan", lambda *_, **__: plan),
                      mock.patch.object(running.subprocess, "Popen", lambda words, **more: self.started.append(words) if "keeper.py" in str(words) else real(words, **more)), mock.patch.object(running, "until", lambda place, *_: state.load(place)), mock.patch.dict(requests._asked, clear=True)):
            patch.start()
            self.addCleanup(patch.stop)

    def house(self, name):
        folder = self.base / name
        python = trainers.python_of(folder)
        python.parent.mkdir(parents=True)
        python.touch()
        return trainers.copies.Copy(about.everyone()["sd-scripts"], "sd-scripts", folder, folder, python, "1")

    def answered(self, asked, yes=True):
        return operations.run("answer_request", {"id": asked["result"]["asked"], "yes": yes}, self.page)["result"]["request"]["answer"]

    def test_the_question_shows_folder_python_and_program_and_a_yes_is_remembered(self):
        for name in ("train_try", "train_run"):
            for call in (self.chat, self.page):
                asked = operations.run(name, {"training": self.training.id}, call)
                self.assertEqual(self.started, [])
                for part in (str(self.copy.folder), str(self.copy.python), "anima_train_network.py"):
                    self.assertIn(part, requests.read(asked["result"]["asked"]).told(self.chat)["question"])
        self.assertTrue(self.answered(asked)["ok"])
        self.assertEqual(len(self.started), 1)
        self.assertNotIn("asked", operations.run("train_try", {"training": self.training.id}, self.chat).get("result", {}))

    def test_a_yes_to_one_does_not_start_another(self):
        asked = operations.run("train_run", {"training": self.training.id}, self.chat)
        self.copy = self.house("another")
        self.assertEqual((self.answered(asked)["trouble"]["code"], self.started), ("training_other_trainer", []))

    def test_what_the_person_takes_on_the_page_is_their_yes(self):
        with mock.patch.object(ways, "name_folder", lambda *_: [self.copy]), mock.patch.object(ways, "chosen", lambda *_: ways.Way(self.copy.about, self.copy)), mock.patch.object(ways, "first", lambda *_: ways.Way(self.copy.about, self.copy)):
            for call, asked in ((self.chat, True), (self.page, False)):
                tuning.train_recipe(call, self.training.id, folder=str(self.copy.folder))
                self.assertEqual(running._asks(self.chat, self.training.id) is not None, asked)


class Standing(Home):
    def test_what_the_describer_wrote_is_what_is_read_to_the_person(self):
        job = self.job(pictures=5)
        place = state.folder(self.call, job.id)
        state.change(place, lambda now: replace(now, pictures=tuple(p if p.number < 4 else replace(p, words="") for p in now.pictures)))
        with mock.patch.object(card, "practising", lambda: True):
            answer = describing.train_words(self.call, job.id, describer=True)
        self.assertEqual(answer.next.given["show"], [4, 5])

    def test_without_a_number_it_still_knows_that_the_describer_is_at_work(self):
        job = self.job()
        state.save(state.folder(self.call, job.id), replace(job, pictures=tuple(replace(p, words="") for p in job.pictures)))
        go_on = threading.Event()
        self.addCleanup(go_on.set)
        tasks.start(self.call, "training_words", lambda progress: go_on.wait() and {}, total=3, unit="steps", training=job.id)
        self.assertEqual(standing.train_status(self.call).next.do, "train_status")

    def test_a_person_reads_titles_and_an_ai_reads_the_number_beside_them(self):
        job = self.job()
        for door, known in (("page", job.name), ("chat", f"{job.id} ({job.name})")):
            with self.assertRaises(Trouble) as caught:
                state.read(replace(self.call, door=door), "zzzz")
            self.assertEqual(caught.exception.facts["known"], known)
            for language in texts.LANGUAGES:
                self.assertNotIn("zzzz", caught.exception.told(language)["say"])


class Trained(Home):
    """The whole way of a run with the stand-in for the trainer, in processes of its own."""

    def setUp(self):
        super().setUp()
        hold = mock.patch.dict(os.environ, {"UNDERLIGHT_PRACTICE": "1", "UNDERLIGHT_PRACTICE_PACE": "0.01"})
        hold.start()
        self.addCleanup(hold.stop)
        self.training = self.job(30)
        self.place = state.folder(self.call, self.training.id)
        self.addCleanup(self.leave)

    def leave(self):
        if (run := state.load(self.place).run) and run.state in running.ACTIVE:
            running.train_run(self.call, self.training.id, do="pause")
            self.until("paused", "done", "failed")

    def until(self, *wanted, step=0, why=None):
        end = time.monotonic() + 180
        while time.monotonic() < end:
            run = state.load(self.place).run
            if run.state in wanted and run.step >= step and why in (None, run.why):
                return run
            time.sleep(0.1)
        self.fail(f"{run.state} at step {run.step}, wanted {wanted}: {(self.place / 'run' / 'keeper.txt').read_text(encoding='utf-8')[-500:]}")

    def fails(self, code):
        """The trouble a training ends with. A trainer that ends at once may have failed before the start can answer, and then the start tells the same trouble."""
        try:
            running.train_run(self.call, self.training.id)
        except Trouble as at_once:
            self.assertEqual(at_once.code, code)
        run = self.until("failed", "done")
        self.assertEqual((run.trouble or {}).get("code"), code)
        return run

    def test_pause_saves_and_going_on_begins_there(self):
        os.environ["UNDERLIGHT_PRACTICE_HOLD"] = "20"
        running.train_run(self.call, self.training.id)
        self.until("training", step=20)
        running.train_run(self.call, self.training.id, do="pause")
        paused = self.until("paused")
        self.assertGreater(paused.step, 0)
        self.assertEqual(paused.step, paused.resume_step)
        self.assertFalse(card.is_taken(self.place.parent))
        running.train_run(self.call, self.training.id)
        done = self.until("done")
        self.assertEqual((done.step, done.part), (done.total, 2))
        self.assertEqual([v.id for v in done.versions], [f"v{place}" for place in range(1, 7)])
        self.assertEqual(done.versions[-1].step, done.total)
        self.assertEqual(sorted(v.step for v in done.versions), [v.step for v in done.versions])
        self.assertEqual(standing.train_status(self.call, self.training.id).next.do, "train_compare")

    def test_a_drawing_gets_the_card_and_the_training_goes_on_by_itself(self):
        os.environ["UNDERLIGHT_PRACTICE_HOLD"] = "20"
        running.train_run(self.call, self.training.id)
        self.until("training", step=20)
        running.make_room(self.call)
        aside = self.until("waiting")
        self.assertEqual((aside.why, aside.resume_step > 0), ("drawing", True))
        self.assertFalse(card.is_taken(self.place.parent))
        self.assertEqual(self.until("done").part, 2)

    def test_whoever_gets_the_card_from_a_trainer_that_cannot_save_hears_what_is_done_again(self):
        os.environ.update(UNDERLIGHT_PRACTICE_OLD="1", UNDERLIGHT_PRACTICE_HOLD="135")
        running.train_run(self.call, self.training.id)
        self.until("training", step=135)
        running.make_room(self.call)
        aside = self.until("waiting")
        self.assertEqual((aside.why, aside.step, aside.step % aside.save_every), ("drawing", aside.resume_step, 0))
        self.assertGreater(min(aside.resume_step, aside.lost), 0)
        for who, why in (("", "drawing"), ("Blender", "game")):
            said = running.sentence(self.call, replace(aside, why=why, who=who))
            self.assertIn(f"step {aside.resume_step}, and {aside.lost} steps are done again", said)
            self.assertNotIn("Saved", said)

    def test_being_content_before_anything_was_kept_stops_nothing(self):
        os.environ["UNDERLIGHT_PRACTICE_HOLD"] = "3"
        running.train_run(self.call, self.training.id)
        self.until("training", step=3)
        with self.assertRaises(Trouble) as raised:
            running.train_run(self.call, self.training.id, do="finish")
        self.assertEqual((raised.exception.code, state.load(self.place).run.state), ("training_nothing_learnt_yet", "training"))
        self.assertEqual(trying.train_try(self.call, self.training.id).result["state"], "training", "a try beside it tells how it stands")

    def tried(self, **more):
        end = time.monotonic() + 120
        while (told := trying.train_try(self.call, self.training.id, **more)).next.do == "train_try" and time.monotonic() < end:
            more = {}
        return told

    def test_a_try_measures_keeps_nothing_and_the_training_begins_with_what_it_found(self):
        os.environ["UNDERLIGHT_PRACTICE_FULL"] = "1"
        told = self.tried()
        self.assertEqual((told.next.do, told.result["eased"], told.result["pairs"], told.result["empty"], told.result["good"]), ("train_run", [{"blocks_out": 10}], 1, 0, True))
        self.assertGreater(told.result["minutes"], 0)
        self.assertEqual(list((self.place / "run").glob("**/*.safetensors")), [])
        self.assertIsNone(state.load(self.place).run)
        self.assertEqual(trying.train_try(self.call, self.training.id).result, told.result, "asked again it only tells")
        os.environ["UNDERLIGHT_PRACTICE_FULL"] = "0"
        running.train_run(self.call, self.training.id)
        done = self.until("done", "failed")
        self.assertEqual((done.state, done.part, done.eased), ("done", 1, ({"blocks_out": 10},)))

    def test_a_trainer_that_ends_without_a_word_is_tried_once_more_and_then_another_one_helps(self):
        os.environ["UNDERLIGHT_PRACTICE_SILENT"] = "1"
        for code, ways_out in (("training_silent", ["train_run", "train_ways"]), ("training_silent_again", ["train_ways", "train_run"])):
            trouble = self.fails(code).trouble
            self.assertEqual([repair["do"] for repair in trouble["repairs"]], ways_out)
            self.assertNotIn(str(self.place), trouble["say"])
            self.assertIn("log.txt", trouble["details"])
        from underlight.training import on_the_page

        self.assertTrue(on_the_page.open_training(self.call, self.training.id).result["run"]["afresh"], "the other trainers stay in reach")
        tuning.train_recipe(self.call, self.training.id, {"rank": 8})
        with self.assertRaises(Trouble):
            self.tried()
        with self.assertRaises(Trouble) as raised:
            self.tried()
        self.assertEqual((raised.exception.code, [repair.do for repair in raised.exception.repairs]), ("training_silent_again", ["train_ways", "train_try"]))

    def test_a_whole_training_is_told_with_the_card_it_ran_on(self):
        ways, job = running.ways, state.load(self.place)
        with mock.patch.object(ways.card, "practising", lambda: False):
            way = ways.Way(about.everyone()["sd-scripts"], None, tested="whole", ran_on=ways._ran_on([{"whole": False, "gb": 8}, {"whole": True, "gb": 24}, {"whole": True, "gb": 16}]))
            for language in texts.LANGUAGES:
                self.assertIn("16 GB", ways.told(replace(self.call, language=language), job, way)["tested_says"])

    def test_a_rehearsal_starts_nobodys_own_program(self):
        from underlight.training import on_the_page

        folder = self.base / "mine"
        (folder / "library").mkdir(parents=True)
        for name in ("sdxl_train_network.py", "anima_train_network.py", "train_network.py"):
            (folder / name).write_text("import pathlib; pathlib.Path(__file__).with_name('started').touch()\n", encoding="utf-8")
        mine = replace(running.ways.copies.stand_in(running.ways.about.everyone()), folder=folder, source=folder, house="mine", version="1", practice=False)
        with mock.patch.object(running.ways.copies, "known", lambda *_: [mine]):
            state.change(self.place, lambda now: replace(now, hands={"trainer": "sd-scripts", "folder": str(folder), "by": "person"}))
            way = running.ways.chosen(self.call, state.load(self.place))
            told = running.ways.told(self.call, state.load(self.place), way)
            self.assertEqual((way.folder, told["minutes"], told["tested_says"]), (str(folder), None, self.call.say("training.way.rehearsal")))
            self.assertIn("mine 1", on_the_page._before(self.call, state.load(self.place))["say"])
            running.train_run(self.call, self.training.id)
            self.until("done")
        self.assertTrue(json.loads((self.place / "run" / "plan.json").read_text(encoding="utf-8"))["practice"])
        self.assertFalse((folder / "started").exists())

    def test_whoever_has_the_card_is_named_and_led_to(self):
        os.environ["UNDERLIGHT_PRACTICE_HOLD"] = "2"
        other = self.job(3, name="Second")
        running.train_run(self.call, self.training.id)
        self.until("training", step=2)
        with self.assertRaises(Trouble) as raised:
            running.train_run(self.call, other.id)
        self.assertEqual((raised.exception.code, raised.exception.facts["name"]), ("training_card_taken", self.training.name))
        self.assertEqual([(repair.do, repair.given) for repair in raised.exception.repairs], [("train_status", {"training": self.training.id})])
        self.assertIn("min left", raised.exception.told("en")["say"])
        with mock.patch.object(state, "recent", lambda call: []), self.assertRaises(Trouble) as raised:
            running.train_run(self.call, other.id)
        self.assertEqual(raised.exception.code, "training_card_taken_elsewhere")

    def test_what_was_paused_before_anything_was_kept_begins_from_the_start(self):
        for run, words in ((state.Run(100, 50, 16, state="paused", why="person", part=1), "from the start"), (state.Run(100, 50, 16, state="waiting", why="game", who="Blender", lost=3, part=1), "from the start"),
                           (state.Run(100, 50, 16, state="paused", why="cut_off", part=1), "from the start"), (state.Run(100, 50, 16, state="paused", why="person", step=50, resume_step=50, resume="x", part=1), "step 50")):
            said = running.sentence(self.call, run)
            self.assertIn(words, said)
            self.assertNotIn("step 0", said)

    def test_a_try_that_fails_says_why_and_the_next_one_begins_anew(self):
        os.environ["UNDERLIGHT_PRACTICE_FULL"] = "99"
        with self.assertRaises(Trouble) as raised:
            self.tried()
        self.assertEqual((raised.exception.code, [repair.do for repair in raised.exception.repairs]), ("training_out_of_memory_anyway", ["train_ways", "train_try"]))
        self.assertTrue(all(repair.given == {"training": self.training.id} for repair in raised.exception.repairs))
        first = running.ways.train_ways(self.call, self.training.id).result["ways"]
        self.assertEqual([way["failed"] for way in first], sorted(way["failed"] for way in first), "whoever has just failed comes last")
        self.assertTrue(first[-1]["failed"])
        os.environ["UNDERLIGHT_PRACTICE_FULL"] = "0"
        self.assertEqual(self.tried().result["eased"], [])

    def test_the_page_follows_a_try_collects_what_it_found_and_can_end_it(self):
        from underlight.training import on_the_page, tuning

        page = replace(self.call, door="page")
        shown = lambda: on_the_page.open_training(page, self.training.id).result["tried"]
        self.assertIsNone(shown())
        os.environ["UNDERLIGHT_PRACTICE_HOLD"] = "2"
        trying.train_try(page, self.training.id)
        self.assertEqual(shown()["state"], "running")
        on_the_page.stop_trying(page, self.training.id)
        self.assertIsNone(shown())
        os.environ.update(UNDERLIGHT_PRACTICE_HOLD="0", UNDERLIGHT_PRACTICE_FULL="99")
        for ends in ("failed", "done"):
            trying.train_try(page, self.training.id)
            end = time.monotonic() + 120
            while shown()["state"] == "running" and time.monotonic() < end:
                time.sleep(0.2)
            self.assertEqual(shown()["state"], "ended")
            with contextlib.suppress(Trouble):
                trying.train_try(page, self.training.id)
            self.assertEqual(shown()["state"], ends)
            tuning.train_recipe(page, self.training.id, trainer="sd-scripts")
            self.assertIsNone(shown(), "what a try told counts for the old choice only")
            os.environ["UNDERLIGHT_PRACTICE_FULL"] = "0"

    def test_a_full_card_goes_down_the_ladder_and_says_so(self):
        os.environ["UNDERLIGHT_PRACTICE_FULL"] = "2"
        state.save(self.place, replace(self.training, values={"batch": 2}))
        running.train_run(self.call, self.training.id)
        done = self.until("done", "failed")
        self.assertEqual((done.state, done.part, done.step), ("done", 3, done.total))
        self.assertEqual(done.eased, ({"batch": 1, "gather": 2}, {"blocks_out": 10}))
        said = running.standing(self.call, state.load(self.place)).result["say"]
        self.assertIn("10 parts of the model wait in main memory", said)
        self.assertNotIn("gather", said)

    def test_a_ladder_that_ends_is_a_trouble_with_a_way_out(self):
        os.environ["UNDERLIGHT_PRACTICE_FULL"] = "99"
        failed = self.fails("training_out_of_memory_anyway")
        self.assertEqual([repair["do"] for repair in failed.trouble["repairs"]], ["train_ways", "train_run"])
        self.assertIn("20 parts of the model wait in main memory, and it learns at 512 pixels", failed.trouble["say"])
        self.assertIn("512", Trouble.again(failed.trouble).told("ja")["say"])
        self.assertIn("out of memory", failed.trouble["details"])
        self.assertEqual([list(change)[0] for change in failed.eased], ["blocks_out", "blocks_out", "resolution", "resolution", "resolution"])

    def test_a_card_somebody_else_holds_is_not_the_ladders_business(self):
        os.environ.update(UNDERLIGHT_PRACTICE_FULL="99", UNDERLIGHT_PRACTICE_GUEST="SomeGame")
        failed = self.fails("training_card_held")
        self.assertEqual(failed.eased, ())
        self.assertIn("SomeGame", failed.trouble["say"])

    def test_a_trainer_that_cannot_save_when_asked_goes_on_from_its_last_state_and_says_what_is_lost(self):
        os.environ.update(UNDERLIGHT_PRACTICE_OLD="1", UNDERLIGHT_PRACTICE_HOLD="135")
        running.train_run(self.call, self.training.id)
        self.until("training", step=135)
        running.train_run(self.call, self.training.id, do="pause")
        paused = self.until("paused")
        self.assertEqual((paused.resume_step, paused.resume_step % paused.save_every), (paused.step, 0))
        self.assertGreater(min(paused.resume_step, paused.lost), 0)
        self.assertIn(f"{paused.lost} steps are done again", running.sentence(self.call, paused))
        running.train_run(self.call, self.training.id)
        done = self.until("done", "failed")
        self.assertEqual((done.state, [v.step for v in done.versions]), ("done", list(range(done.save_every, done.total + 1, done.save_every))))

    def test_pictures_are_prepared_before_the_training_begins(self):
        told = about.everyone()["sd-scripts"]
        go_on = self.base / "go on"
        self.addCleanup(go_on.touch)
        runs = [{"does": "prepare", "words": ["{python}", "-c", "print('prepared', flush=True); import pathlib, sys, time\nwhile not pathlib.Path(sys.argv[1]).exists(): time.sleep(0.1)", str(go_on)]}, *told.runs]
        folder = self.base / "with preparation"
        folder.mkdir()
        (folder / "about.json").write_text(json.dumps({**json.loads((Path(told.place) / "about.json").read_text(encoding="utf-8")), "runs": runs}), encoding="utf-8")
        plan = running.ways.plan
        with mock.patch.object(running.ways, "plan", lambda *given, **more: replace(plan(*given, **more), about=str(folder))):
            running.train_run(self.call, self.training.id)
        self.assertEqual(running.sentence(self.call, self.until("starting", why="preparing")), self.call.say("training.run.preparing"))
        go_on.touch()
        self.assertEqual(self.until("done", "failed").state, "done")
        self.assertIn("prepared", (self.place / "run" / "part1" / "log.txt").read_text(encoding="utf-8"))

    @unittest.skipIf(os.name == "nt", "Windows says so in words")
    def test_a_trainer_that_linux_ended_for_want_of_main_memory_is_told_as_that(self):
        folder, told = self.base / "large", json.loads((Path(about.everyone()["sd-scripts"].place) / "about.json").read_text(encoding="utf-8"))
        folder.mkdir()
        (folder / "about.json").write_text(json.dumps({**told, "runs": [{"does": "train", "words": ["{python}", "-c", "import os; print('loading the model', flush=True); os.kill(os.getpid(), 9)"]}]}), encoding="utf-8")
        plan = running.ways.plan
        with mock.patch.object(running.ways, "plan", lambda *given, **more: replace(plan(*given, **more), about=str(folder))):
            failed = self.fails("training_main_memory_full")
        self.assertIn("loading the model", failed.trouble["say"])

    def test_the_card_is_free_before_the_end_of_a_training_is_told(self):
        taken, change = {}, state.change_run

        def look(place, **new):
            taken.setdefault(new.get("state"), card.is_taken(self.call.places.data))
            return change(place, **new)

        for silent, ended in (("1", "failed"), ("", "done")):
            os.environ["UNDERLIGHT_PRACTICE_SILENT"] = silent
            with mock.patch.object(running.subprocess, "Popen"), mock.patch.object(running, "until", lambda place, *_: state.load(place)):
                running.train_run(self.call, self.training.id)
            with mock.patch.object(state, "change_run", look):
                keeper.Keeper(self.place, "", self.call.places.data).stay()
            self.assertEqual((taken["starting"], taken[ended]), (True, False))

    def test_a_keeper_that_vanished_is_told_as_cut_off(self):
        run = state.Run(100, 50, 16, state="training", step=40, resume_step=0)
        state.save(self.place, replace(self.training, run=run))
        lost = state.load(self.place).run
        self.assertEqual((lost.state, lost.why), ("paused", "cut_off"))
        lock = Lock(self.place / "keeper.lock")
        self.assertTrue(lock.take())
        self.addCleanup(lock.leave)
        self.assertEqual(state.load(self.place).run.state, "training")
        lock.leave()


if __name__ == "__main__":
    unittest.main()
