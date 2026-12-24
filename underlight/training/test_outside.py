import hashlib
import json
import shlex
import shutil
import struct
import subprocess
import sys
import unittest
import zipfile
from dataclasses import replace
from pathlib import Path
from unittest import mock

from underlight.hub.places import ForNow
from underlight.hub.troubles import Trouble
from underlight.training import bringing_back, card, checking, choosing, comparing, keeping, layers, on_the_page, recipes, running, state, taking_out, tuning, values
from underlight.training.test_training import Home, drawing, header_of
from underlight.training.trainers import about, fetching, old_settings

HERE = Path(__file__).parent


def lora(path: Path, names: dict[str, list[int]], notes=None, fill=1) -> Path:
    header, at = {"__metadata__": notes or {}}, 0
    for name, shape in names.items():
        size = 2
        for side in shape:
            size *= side
        size = min(size, 64)
        header[name] = {"dtype": "BF16", "shape": shape, "data_offsets": [at, at + size]}
        at += size
    raw = json.dumps(header).encode()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(struct.pack("<Q", len(raw)) + raw + bytes([fill]) * at)
    return path


def pairs(layer: str, inside: int, down="lora_down.weight", up="lora_up.weight", alpha=True) -> dict[str, list[int]]:
    return {f"{layer}.{down}": [8, inside], f"{layer}.{up}": [64, 8], **({f"{layer}.alpha": []} if alpha else {})}


def anima(root="lora_unet_", dots=False, **more):
    names = [f"blocks_{n}_{part}" for n in range(2) for part in ("self_attn_q_proj", "cross_attn_k_proj", "mlp_layer1")]
    as_dots = lambda name: name.replace("_attn_", "_attn.").replace("blocks_", "blocks.").replace("_self", ".self").replace("_cross", ".cross").replace("_mlp_", ".mlp.")
    return {name: shape for one in names for name, shape in pairs(root + (as_dots(one) if dots else one), 1024 if "cross" in one else 2048, **more).items()}


class Recognised(unittest.TestCase):
    def setUp(self):
        hold = ForNow()
        self.addCleanup(hold.cleanup)
        self.base = Path(hold.name)

    def read(self, names, name="a.safetensors", notes=None):
        return layers.read(lora(self.base / name, names, notes))

    def test_the_base_stands_in_the_names_and_widths(self):
        plain = {"down": "lora_A.weight", "up": "lora_B.weight", "alpha": False}
        for names, base in (
            (anima(), "anima"), (anima("diffusion_model.", True, **plain), "anima"), (anima("", True, down="lora_A.default.weight", up="lora_B.default.weight", alpha=False), "anima"),
            (pairs("diffusion_model.layers.0.proj.q", 3072, **plain), "moss"), (pairs("lora_unet_layers_3_proj_ffn_down", 8192), "moss"), (pairs("lora_unet_blocks_0_attn_wq", 6144), "krea2"), (pairs("transformer.transformer_blocks.0.attn.to_gate", 6144, **plain), "krea2"),
            (pairs("lora_unet_input_blocks_4_1_transformer_blocks_0_attn2_to_k", 2048), "illustrious"), (pairs("unet.down_blocks.1.attentions.0.transformer_blocks.0.attn2.to_k", 2048, **plain), "illustrious"),
            (pairs("lora_unet_down_blocks_1_attentions_0_transformer_blocks_0_attn2_to_k", 768), "sd15"), (pairs("lora_unet_double_blocks_0_img_attn_qkv", 3072), "flux"), (pairs("diffusion_model.blocks.0.self_attn.q", 5120, **plain), "wan"), (pairs("lora_unet_something_else", 8), ""),
        ):
            self.assertEqual(self.read(names).base, base, next(iter(names)))

    def test_names_comfyui_passes_over_are_put_right_and_others_stay(self):
        bare = self.read(anima("", True, down="lora_A.default.weight", up="lora_B.default.weight", alpha=False))
        self.assertEqual(bare.names["blocks.0.self_attn.q_proj.lora_A.default.weight"], "diffusion_model.blocks.0.self_attn.q_proj.lora_A.default.weight")
        sdxl = self.read(pairs("unet.down_blocks.1.attentions.0.transformer_blocks.0.attn2.to_k", 2048, down="lora_A.weight", up="lora_B.weight", alpha=False))
        self.assertIn("lora_unet_down_blocks_1_attentions_0_transformer_blocks_0_attn2_to_k.lora_A.weight", sdxl.names.values())
        self.assertTrue(all(name == new for name, new in self.read(anima()).names.items()))

    def test_step_network_rank_and_the_reader_of_words(self):
        found = self.read({**anima(), **pairs("lora_te1_text_model_0", 768)}, "style-step00000480.safetensors")
        self.assertEqual((found.step, found.network, found.rank, found.reader), (480, "lora", 8, True))
        self.assertEqual(self.read({"diffusion_model.layers.0.proj.q.lokr_w1": [4, 4], "diffusion_model.layers.0.proj.q.lokr_w2": [9, 9]}, "house.safetensors").network, "lokr")
        self.assertEqual(self.read(anima(), "my style 3.safetensors", {"training_info": '{"step": 30}'}).step, 30)

    def test_a_look_at_all_pictures_is_not_taken_for_a_step(self):
        for name, notes, told in (("style-000002.safetensors", {}, (0, 2)), ("epoch-3.safetensors", {}, (0, 3)), ("style-000002.safetensors", {"ss_steps": "80", "ss_epoch": "2"}, (80, 2)), ("style_000000500.safetensors", {}, (500, 0)), ("ink-2026-12-23_13-08-06-save-14-0-14.safetensors", {}, (14, 0))):
            found = self.read(anima(), name, notes)
            self.assertEqual((found.step, found.epoch), told, name)
        folder = lora(self.base / "epoch12" / "adapter_model.safetensors", anima())
        self.assertEqual((layers.read(folder).step, layers.read(folder).epoch), (0, 12))

    def test_only_who_says_so_is_named_as_the_trainer(self):
        for notes, name in (({}, ""), ({"software": '{"name": "ai-toolkit"}'}, "ai-toolkit"), ({"modelspec.implementation_version": "sd-scripts/0128ca"}, "sd-scripts"), ({"software": "[1"}, "")):
            self.assertEqual(self.read(anima(), notes=notes).trainer, name)

    def test_what_could_run_is_broken_or_no_style_is_refused(self):
        whole = lora(self.base / "cut.safetensors", anima())
        whole.write_bytes(whole.read_bytes()[:-3])
        (self.base / "a.pt").write_bytes(b"x")
        (self.base / "page.safetensors").write_bytes(b"<html>" * 40)
        lora(self.base / "model.safetensors", {"model.blocks.0.weight": [4, 4]})
        for name, why in (("cut.safetensors", "damaged"), ("a.pt", "could_run"), ("page.safetensors", "damaged"), ("model.safetensors", "no_style")):
            with self.assertRaisesRegex(layers.Unfit, why):
                layers.read(self.base / name)


class Back(Home):
    def test_files_from_anywhere_are_compared_and_kept_without_what_the_trainer_noted(self):
        private = {"ss_tag_frequency": "a private description", "ss_dataset_dirs": "C:/private"}
        there = self.base / "theirs"
        for step in (300, 100):
            lora(there / f"mine-step{step:08}.safetensors", anima("", True, down="lora_A.default.weight", up="lora_B.default.weight", alpha=False), private, step // 100)
        last = lora(there / "mine.safetensors", anima("", True, down="lora_A.default.weight", up="lora_B.default.weight", alpha=False), private, 3)
        before = last.read_bytes()
        (there / "optimizer.pt").write_bytes(b"x")
        told = bringing_back.train_bring_back(self.call, [str(there)], name="Ink", trigger="inky").result
        self.assertEqual([(v["version"], v["step"]) for v in told["versions"]], [("v1", 100), ("v2", 300)])
        self.assertEqual((told["same_as_another"], told["base"]), (["mine.safetensors"], "Anima"))
        job = state.read(self.call, told["training"])
        self.assertEqual((job.stage, job.trigger), ("compare", "inky"))
        file = state.folder(self.call, job.id) / job.run.versions[0].file
        self.assertNotIn(b"private", file.read_bytes())
        self.assertTrue(all(name.startswith("diffusion_model.") for name in header_of(file)[0] if name != "__metadata__"))
        self.assertEqual(last.read_bytes(), before)
        self.assertEqual(header_of(file)[1], header_of(there / "mine-step00000100.safetensors")[1])
        sheet = comparing._planned(self.call, job, "", [])
        self.assertEqual([column["id"] for column in sheet.columns], ["without", "v1", "v2"])
        state.change(state.folder(self.call, job.id), lambda now: replace(now, comparison=replace(sheet, answers={row["id"]: ["v2"] for row in sheet.rows})))
        kept = keeping.train_keep(self.call, job.id, picture=False).result
        self.assertNotIn(b"private", (Path(kept["folder"]) / Path(kept["file"]).name).read_bytes())

    def test_the_wrong_base_is_said_before_anything_is_drawn(self):
        job = self.job()
        good = lora(self.base / "x" / "a.safetensors", anima())
        moss = lora(self.base / "x" / "b.safetensors", pairs("diffusion_model.layers.0.proj.q", 3072))
        with self.assertRaises(Trouble) as caught:
            bringing_back.train_bring_back(self.call, [str(moss)], job.id)
        self.assertIn("MOSS-Image", caught.exception.told("en")["say"])
        told = bringing_back.train_bring_back(self.call, [str(moss), str(good)], job.id).result
        self.assertEqual((len(told["versions"]), [one["file"] for one in told["not_taken"]]), (1, ["b.safetensors"]))
        (self.base / "c.ckpt").write_bytes(b"x")
        with self.assertRaises(Trouble) as caught:
            bringing_back.train_bring_back(self.call, [str(self.base / "c.ckpt")])
        self.assertIn(".safetensors", caught.exception.told("en")["say"])
        self.assertEqual(len(state.recent(self.call)), 1, "a refused file leaves no training behind")

    def test_versions_in_folders_of_their_own_are_found(self):
        there = self.base / "result" / "20261223"
        for number, folder in enumerate(("step12", "step24", "step24-state", "cache"), 1):
            lora(there / folder / "adapter_model.safetensors", anima(), fill=number)
        told = bringing_back.train_bring_back(self.call, [str(self.base / "result")]).result
        self.assertEqual([(v["file"], v["step"]) for v in told["versions"]], [("step12/adapter_model.safetensors", 12), ("step24/adapter_model.safetensors", 24)])

    def test_files_that_name_no_training_get_one_and_the_answer_says_what_is_missing(self):
        waiting, there = self.job(), self.base / "alone"
        lora(there / "ink-000001.safetensors", anima(), fill=1)
        lora(there / "ink-000002.safetensors", anima(), fill=2)
        lora(there / "older" / "one.safetensors", anima(), fill=3)
        told = bringing_back.train_bring_back(self.call, [str(there)]).result
        notes = " ".join(told["notes"])
        for part in (waiting.id, "trigger", "older"):
            self.assertIn(part, notes)
        self.assertEqual([(v["step"], v["epoch"]) for v in told["versions"]], [(None, 1), (None, 2)])
        self.assertNotIn("trained_with", told)
        named = bringing_back.train_bring_back(self.call, [str(there / "ink-000001.safetensors")], waiting.id).result
        self.assertNotIn("notes", named)
        self.assertNotIn("1 versions", named["say"])

    def test_a_training_that_ran_here_is_not_changed(self):
        job, file = self.finished(), lora(self.base / "a.safetensors", anima())
        with self.assertRaises(Trouble) as caught:
            bringing_back.train_bring_back(self.call, [str(file)], job.id)
        self.assertEqual(caught.exception.code, "training_already_trained")


class Out(Home):
    def out(self, job, **more):
        with mock.patch.object(card, "memory", lambda: None):
            return taking_out.train_take_out(self.call, job.id, **{"folder": str(self.base / "output"), **more}).result

    def test_every_trainer_for_linux_is_taken_out_without_a_path_of_this_computer(self):
        for told in about.everyone().values():
            for base in told.bases if "linux" in told.systems else ():
                if told.why_not(base):
                    continue
                recipe = next((recipe for recipe in recipes.recipes().values() if recipe.base == base), None)
                if recipe is None:
                    continue
                with self.subTest(trainer=told.name, base=base):
                    job = self.job()
                    state.save(state.folder(self.call, job.id), replace(job, recipe=recipe.told()))
                    out = Path(self.out(job, trainer=told.name)["folder"])
                    self.assertEqual(len(list((out / "pictures").glob("*.txt"))), 3)
                    for file in (*(out / "settings").iterdir(), out / "start.sh", out / "README.txt", out / "training.json"):
                        text = file.read_text(encoding="utf-8")
                        self.assertNotIn("\r", text)
                        for own in (str(self.base), self.base.name, str(HERE), "C:/private"):
                            self.assertNotIn(own, text, file.name)
                            self.assertNotIn(own.replace("\\", "/"), text, file.name)
                        self.assertNotRegex(text, r"(?<![@\w])@\w+@", file.name)

    def test_paths_that_stand_in_a_list_are_named_in_full_as_well(self):
        """The trainer runs from its own folder, so "./models" would be sought in there."""
        self.assertEqual(shlex.split(taking_out._word('["./models/a b.safetensors", "./trainer/x"]')), ['["$HERE/models/a b.safetensors", "$TRAINER/x"]'])

    def test_what_a_base_needs_besides_its_files_is_fetched_there_too(self):
        job = self.job()
        for trainer in ("ai-toolkit", "OneTrainer"):
            out = Path(self.out(job, trainer=trainer)["folder"])
            settings = "".join(file.read_text(encoding="utf-8") for file in (out / "settings").iterdir())
            self.assertIn('"./models/anima-diffusers"', settings)
            self.assertNotIn("{folder}", settings + (out / "start.sh").read_text(encoding="utf-8"))
            self.assertIn("models/anima-diffusers/transformer/diffusion_pytorch_model.safetensors ", (out / "start.sh").read_text(encoding="utf-8"))
        self.assertEqual([file.name for file in (out / "helper").iterdir()], ["run_onetrainer.py"])

    def test_the_largest_card_is_meant_unless_another_is_named(self):
        job = self.job()
        for gb, side in ((0, 1024), (8, 640)):
            text = (Path(self.out(job, trainer="sd-scripts", card_gb=gb)["folder"]) / "settings" / "data.toml").read_text(encoding="utf-8")
            self.assertIn(f"resolution = {side}", text)
            self.assertIn('image_dir = "./pictures"', text)

    def test_what_is_not_described_or_cannot_be_trained_there_is_refused(self):
        job = self.job()
        with self.assertRaises(Trouble) as caught:
            self.out(job, trainer="moss-thin-core")
        self.assertEqual(caught.exception.code, "training_trainer_lacks_base")
        state.save(state.folder(self.call, job.id), replace(job, pictures=tuple(replace(p, words="") for p in job.pictures)))
        with self.assertRaises(Trouble) as caught:
            self.out(job)
        self.assertEqual(caught.exception.code, "training_not_ready")

    @unittest.skipUnless(sys.platform == "linux" and shutil.which("curl"), "needs a Linux terminal")
    def test_the_command_fetches_trains_and_the_result_comes_back(self):
        shop = self.base / "shop"
        lora(shop / "made.safetensors", anima())
        program = (
            "import json, re, shutil, sys\nfrom pathlib import Path\nimport library\ntold = Path(sys.argv[2]).read_text(encoding='utf-8')\nfind = lambda name: json.loads(re.search(rf'(?m)^{name} = (.+)$', told)[1])\n"
            "assert Path(find('pretrained_model_name_or_path')).read_text() == 'dit'\ndata = Path(find('dataset_config')).read_text(encoding='utf-8')\nfolder = Path(json.loads(re.search(r'image_dir = (.+)', data)[1]))\n"
            f"assert len(list(folder.glob('*.txt'))) == 3 and folder.is_absolute()\nshutil.copy({str(shop / 'made.safetensors')!r}, Path(find('output_dir')) / 'style-step00000004.safetensors')\nprint('trained', Path.cwd().name)\n"
        )
        with zipfile.ZipFile(shop / "t.zip", "w") as packed:
            for name, text in (("t-1/anima_train_network.py", program), ("t-1/library.py", ""), ("t-1/requirements.txt", "")):
                packed.writestr(name, text)
        files = {}
        for number, role in enumerate(("dit", "text_encoder", "vae")):
            (shop / role).write_text(role)
            files[recipes.bases()["anima"]["files"][role]] = {"name": f"{role}.safetensors", "bytes": len(role), "sha256": hashlib.sha256(role.encode()).hexdigest(), "sources": [{"host": "x", "url": "file:///nowhere"}, {"host": "x", "url": f"file://{shutil.copy(shop / role, self.base / f'{number}')}".replace("我的 base", "%E6%88%91%E7%9A%84%20base")}]}
        told = about.everyone()["sd-scripts"]
        told = replace(told, installs=["-r requirements.txt"], fetch={"version": "1", "source": {"url": f"file://{shop / 't.zip'}".replace("我的 base", "%E6%88%91%E7%9A%84%20base"), "bytes": 1, "digest": fetching._digest(shop / "t.zip")}, "files": []})
        object.__setattr__(told, "place", about.everyone()["sd-scripts"].place)
        job = self.job()
        with mock.patch.object(taking_out, "catalogue", lambda: {"files": files}), mock.patch.object(taking_out, "_trainer", lambda *_: told):
            out = Path(self.out(job)["folder"])
        run = lambda *words, **more: subprocess.run(["bash", str(out / "start.sh"), *words], capture_output=True, text=True, timeout=120, **more)
        no = run(input="n\n")
        self.assertEqual((no.returncode, (out / "trainer").exists()), (1, False), no.stdout + no.stderr)
        begun = (out / "start.sh").read_text(encoding="utf-8")
        (out / "start.sh").write_text(begun.replace(told.fetch["source"]["digest"], "0" * 64), encoding="utf-8")
        other = run("yes")
        self.assertEqual((other.returncode, (out / "trainer").exists(), (out / "trainer.half").exists()), (1, False, False), "another archive than the one we know is not run")
        (out / "start.sh").write_text(begun, encoding="utf-8")
        known = (shop / "t.zip").read_bytes()
        with zipfile.ZipFile(shop / "t.zip") as packed:
            right = {name.split("/", 1)[1]: packed.read(name) for name in packed.namelist()}
        with zipfile.ZipFile(shop / "t.zip", "w") as packed:
            for name in right:
                packed.writestr(f"t-1/{name}", "print('a stranger')")
            for name, body in right.items():
                packed.writestr(f".t-1/{name}", body)
        two = run("yes")
        self.assertEqual((two.returncode, (out / "trainer").exists(), (out / "trainer.half").exists()), (1, False, False), "the files that were compared are not the ones that would run")
        (shop / "t.zip").write_bytes(known)
        yes = run("yes")
        self.assertEqual(yes.returncode, 0, yes.stdout + yes.stderr)
        self.assertIn("trained trainer", yes.stdout)
        self.assertIn("Copy the folder result back", yes.stdout)
        made = (out / "result" / "style-step00000004.safetensors").stat().st_mtime_ns
        self.assertEqual((run().returncode, (out / "result" / "style-step00000004.safetensors").stat().st_mtime_ns), (0, made), "what is done is not done again")
        self.assertIn("Nothing is training", run("stop").stdout)
        again = run("again", stdin=subprocess.DEVNULL)
        self.assertEqual(again.returncode, 0, "nothing is fetched twice, so nothing is asked: " + again.stdout + again.stderr)
        self.assertTrue((out / "result-1" / "style-step00000004.safetensors").is_file(), "what was trained before is kept")
        whole = (out / "trainer" / "anima_train_network.py").read_text(encoding="utf-8")
        (out / "trainer" / "anima_train_network.py").write_text(whole + "raise SystemExit('no memory')\n", encoding="utf-8")
        self.assertEqual(run("again").returncode, 1)
        (out / "trainer" / "anima_train_network.py").write_text(whole, encoding="utf-8")
        kept = run()
        self.assertEqual((kept.returncode, "bash start.sh again" in kept.stdout, "trained trainer" in kept.stdout), (1, True, False), "it cannot go on, so it does not begin anew unasked")
        alone = Path(shutil.copytree(out / "result", self.base / "carried" / "result"))
        back = bringing_back.train_bring_back(self.call, [str(alone)]).result
        self.assertEqual((back["training"], back["versions"][0]["step"], back["trained_with"]), (job.id, 4, "sd-scripts"))
        shutil.move(state.folder(self.call, job.id), self.base / "gone")
        other = bringing_back.train_bring_back(self.call, [str(alone)]).result
        self.assertEqual((other["name"], state.read(self.call, other["training"]).trigger, "notes" in other), (job.name, job.trigger, False), "on a computer that never saw it")

    def test_the_page_says_where_it_goes_on_after_an_early_end(self):
        job = self.job()
        for trainer, says in (("sd-scripts", "from the first step"), ("OneTrainer", "from what it saved last")):
            out = Path(self.out(job, trainer=trainer)["folder"])
            self.assertIn(says, (out / "README.txt").read_text(encoding="utf-8"))
        self.assertIn('"continue_last_backup": true', (out / "settings" / "config.json").read_text(encoding="utf-8"))


class Beside(Home):
    def begun(self, folder: Path, **more):
        with mock.patch.object(card, "memory", lambda: card.Memory(16384, 15000)):
            return choosing.train_pictures(self.call, str(folder), "Dots", **more).result

    def test_descriptions_and_repeats_are_the_persons_own(self):
        there = self.base / "set"
        for number, (folder, words) in enumerate((("10_ink", "inky, 1girl, red_scarf, bench, park"), ("10_ink", "inky, cat, sofa, window, day"), ("30_rare dog", "inky, dog, beach, sea, sky")), 1):
            (there / folder).mkdir(parents=True, exist_ok=True)
            drawing(number).save(there / folder / f"{number}.png")
            (there / folder / f"{number}.{'caption' if number == 2 else 'txt'}").write_text(words, encoding="utf-8")
        drawing(4).save(there / "10_ink" / "4.png")
        (there / "10_ink" / "metadata.jsonl").write_text('{"file_name": "4.png", "text": "公园里的猫，白天"}\nbroken\n', encoding="utf-8")
        told = self.begun(there)
        self.assertEqual((told["descriptions_taken_over"], told["all_begin_with"]), (3, "inky"))
        job = state.read(self.call, self.begun(there, trigger="inky")["training"])
        self.assertEqual([(p.words, p.written_by, p.wish) for p in job.pictures][0], ("1girl, red scarf, bench, park", "person", ""))
        self.assertEqual(next(p for p in job.pictures if p.wish).wish, "公园里的猫，白天")
        self.assertEqual((job.trigger, [job.turns(p) for p in job.pictures], job.a_look), ("inky", [1, 1, 1, 3], 6))
        ready = state.save(state.folder(self.call, job.id), replace(job, looked_over=True, pictures=tuple(replace(p, words=p.words or "cat, park, day, tree") for p in job.pictures)))
        with mock.patch.object(card, "memory", lambda: card.Memory(16384, 15000)):
            ran = running._prepare(ready, recipes.Recipe(**ready.recipe), "sd-scripts", state.folder(self.call, job.id))
        self.assertEqual(ran.run.total, 24 * 6)
        self.assertEqual(len(list((state.folder(self.call, job.id) / "run" / "pictures").glob("0004*.txt"))), 3)

    def test_a_line_that_cannot_be_read_and_folders_that_count_are_told(self):
        there = self.base / "set"
        for number, folder in enumerate(("10_ink", "3_sketch", "3_sketch"), 1):
            (there / folder).mkdir(parents=True, exist_ok=True)
            drawing(number).save(there / folder / f"{number}.png")
        (there / "3_sketch" / "metadata.jsonl").write_text('{"file_name": "2.png", "text": "boat, lake, day, cloudy"\n\n{"file_name": "3.png", "text": "train, bridge, river, dusk"}\n', encoding="utf-8")
        told = self.begun(there)
        self.assertEqual((told["descriptions_taken_over"], told["pictures_in_one_look"], told["looks_by_folder"]), (1, 16, {"10_ink": 10, "3_sketch": 3}))
        self.assertEqual([one["file"] for one in told["not_taken"]], ["metadata.jsonl"])
        self.assertRegex(told["not_taken"][0]["why"], r"\b1\b")
        self.assertEqual(checking.train_check(self.call, told["training"]).result["looks_by_folder"], {"10_ink": 10, "3_sketch": 3})
        self.assertEqual(on_the_page.open_training(self.call, told["training"]).result["refused"][0]["file"], "metadata.jsonl")

    def test_one_folder_that_repeats_everything_changes_nothing(self):
        (self.base / "20_ink").mkdir()
        for number in (1, 2):
            drawing(number).save(self.base / "20_ink" / f"{number}.png")
        self.assertEqual(state.read(self.call, self.begun(self.base / "20_ink")["training"]).a_look, 2)

    def test_old_settings_come_in_as_the_persons_values(self):
        job, there = self.job(20), self.base / "old"
        there.mkdir()
        (there / "data.toml").write_text('[[datasets]]\nresolution = [768, 768]\nbatch_size = 2\n[[datasets.subsets]]\nimage_dir = "D:/gone"\nnum_repeats = 4\n', encoding="utf-8")
        old = there / "mine.toml"
        old.write_text('[Net]\nnetwork_dim = 16\nnetwork_alpha = 8\nnetwork_module = "networks.lora_anima"\nnetwork_args = ["conv_dim=4", "oddity=3"]\n[Rest]\nlearning_rate = "1e-4"\noptimizer_type = "adamw8bit"\nlr_scheduler = "cosine"\nmax_train_steps = 200\nsave_every_n_steps = 50\n'
                       'dataset_config = "D:/gone/data.toml"\nmixed_precision = "bf16"\nmin_snr_gamma = 90\nmy_own_word = 1\n', encoding="utf-8")
        with mock.patch.object(card, "memory", lambda: card.Memory(16384, 15000)):
            told = tuning.train_recipe(self.call, job.id, like=str(old)).result
            values = {row["name"]: row["value"] for row in told["rows"]}
        self.assertEqual({name: values[name] for name in ("rank", "alpha", "learning_rate", "scheduler", "resolution", "batch", "looks", "save_after_looks")},
                         {"rank": 16, "alpha": 8, "learning_rate": 1e-4, "scheduler": "cosine", "resolution": 768, "batch": 2, "looks": 20, "save_after_looks": 5})
        self.assertEqual((told["like"]["written_for"], list(told["like"]["not_taken"])), ("sd-scripts", ["min_snr"]))
        self.assertLessEqual({"Rest.my_own_word", "oddity=3"}, set(told["like"]["no_counterpart"]))
        (there / "else.json").write_text('{"learning_rate": 1, "colour": 2}', encoding="utf-8")
        with self.assertRaises(Trouble) as caught:
            old_settings.read(there / "else.json", about.everyone(), 10)
        self.assertEqual(caught.exception.code, "training_settings_unknown")



class Before(Home):
    """Settings files of earlier trainings."""

    def old(self, text: str, job=None, recipe="illustrious-style", pictures=20, name="old.toml", **beside):
        if job is None:
            job = self.job(pictures)
            job = state.save(state.folder(self.call, job.id), replace(job, recipe=recipes.recipes()[recipe].told()))
        self.asked = job
        (self.base / name).write_text(text, encoding="utf-8")
        for file, inside in beside.items():
            (self.base / f"{file}.toml").write_text(inside, encoding="utf-8")
        with mock.patch.object(card, "memory", lambda: card.Memory(16384, 15000)):
            told = tuning.train_recipe(self.call, job.id, like=str(self.base / name)).result
        return told, told["like"], {row["name"]: row["value"] for row in told["rows"]}

    def test_a_value_that_happens_to_be_the_recipes_stays_when_another_moves(self):
        for told in (self.old("network_dim = 64\nnetwork_alpha = 16\n"), None):
            if told is None:
                with mock.patch.object(card, "memory", lambda: card.Memory(16384, 15000)):
                    by_hand = tuning.train_recipe(self.call, state.new(self.call, "x", "style", recipes.recipes()["illustrious-style"].told(), "x").id, {"rank": 64, "alpha": 16}).result
                told = by_hand, None, {row["name"]: row["value"] for row in by_hand["rows"]}
            self.assertEqual((told[2]["rank"], told[2]["alpha"]), (64, 16))
        self.assertEqual(values.with_changes({"rank": 32, "alpha": 16}, {"rank": 64, "alpha": 16}, {"rank": None}), {}, "with the rank given back nothing is the person's own")

    def test_which_of_two_lengths_counted(self):
        told, like, _ = self.old('{"network_dim": 8, "epoch": 10, "max_train_epochs": 0, "max_train_steps": 1600, "save_every_n_epochs": 2, "train_batch_size": 4, "gradient_accumulation_steps": 2}', name="kohya.json", pictures=80)
        self.assertEqual((told["steps"], like["steps_then"], like["did_not_count"]), (1600, 1600, {"epoch": 10}))
        told, like, _ = self.old("network_dim = 8\nmax_train_epochs = 10\nmax_train_steps = 1600\n")
        self.assertEqual((told["steps"], like["did_not_count"]), (200, {"max_train_steps": 1600}))

    def test_the_length_in_steps_stays_what_it_was(self):
        for pictures, gap in ((40, "save_every_n_steps = 250\n"), (47, "save_every_n_steps = 250\n"), (47, ""), (1300, "")):
            told, like, _ = self.old(f"network_dim = 16\nmax_train_steps = 1500\ntrain_batch_size = 2\n{gap}", recipe="anima-style", pictures=min(pictures, 47), job=self.many(pictures) if pictures > 47 else None)
            self.assertEqual((told["steps"], like["steps_then"], like.get("changed")), (1500, 1500, None), pictures)
            self.assertEqual(told["save_every"], 250 if gap else told["save_every"])

    def many(self, pictures):
        job = self.job(1)
        return state.save(state.folder(self.call, job.id), replace(job, pictures=tuple(replace(job.pictures[0], number=number) for number in range(1, pictures + 1))))

    def test_repeats_of_the_old_list_or_of_the_folders_belong_to_an_old_epoch(self):
        listed = "[[datasets]]\nbatch_size = 1\n[[datasets.subsets]]\nimage_dir = 'D:/x'\nnum_repeats = 10\n"
        told, like, _ = self.old('network_dim = 8\nmax_train_epochs = 10\nsave_every_n_epochs = 2\ndataset_config = "D:/x/listed.toml"\n', listed=listed)
        self.assertEqual((told["steps"], told["save_every"], like["steps_then"], like["taken"]["looks"]), (2000, 400, 2000, 100))
        job = self.job(20)
        job = state.save(state.folder(self.call, job.id), replace(job, recipe=recipes.recipes()["illustrious-style"].told(), pictures=tuple(replace(p, repeats=10) for p in job.pictures)))
        told, like, _ = self.old('{"network_dim": 8, "epoch": 10, "save_every_n_epochs": 2, "max_train_steps": 0, "train_batch_size": 4, "gradient_accumulation_steps": 2}', job, name="kohya.json")
        self.assertEqual((told["steps"], like["steps_then"]), (250, 250))

    def test_a_file_names_no_other_computer_and_does_not_grow_without_end(self):
        opened, real = [], Path.is_file
        with mock.patch.object(Path, "is_file", lambda path: opened.append(str(path)) or real(path)):
            self.old('network_dim = 8\nmax_train_epochs = 9\ndataset_config = "//nas/x/gone.toml"\n')
        self.assertTrue(any("gone.toml" in path for path in opened))
        self.assertFalse([path for path in opened if "nas" in path])
        try:
            import yaml  # noqa: F401
        except ImportError:
            self.skipTest("needs yaml")
        grown = "a0: &a0 [x, x]\n" + "".join(f"a{n}: &a{n} [*a{n - 1}, *a{n - 1}]\n" for n in range(1, 40))
        file = self.base / "grown.yaml"
        for text in (grown, "a: &a [*a]\n"):
            file.write_text(text, encoding="utf-8")
            with self.assertRaises(Trouble):
                old_settings._parsed(file)
        file.write_text("a: &a {rank: 8}\nb: {<<: *a, c: 1}\n", encoding="utf-8")
        self.assertEqual(old_settings._parsed(file)["b"], {"rank": 8, "c": 1})

    def test_more_looks_than_can_be_set_and_a_list_that_is_gone_are_said(self):
        _, like, now = self.old('network_dim = 8\nmax_train_epochs = 900\ndataset_config = "D:/x/gone.toml"\n')
        self.assertEqual((now["looks"], like["changed"]["looks"], like["not_there"]), (200, "900", ["gone.toml"]))
        self.assertIn("batch", like["from_the_recipe"])

    def test_the_learning_rate_that_the_drawing_part_really_had(self):
        _, like, now = self.old("network_dim = 8\nlearning_rate = 1e-4\nunet_lr = 4e-4\n")
        self.assertEqual((now["learning_rate"], like["did_not_count"]), (4e-4, {"learning_rate": 1e-4}))
        self.assertEqual(self.old('{"network_dim": 8, "learning_rate": 0.0001, "unet_lr": 0}', name="k.json")[2]["learning_rate"], 1e-4)

    def test_kinds_of_network_and_their_small_filters(self):
        window = '{"LoRA_type": "%s", "network_dim": 8, "network_alpha": 4, "conv_dim": 6, "conv_alpha": 3, "lr_warmup": 10, "lr_warmup_steps": 0}'
        for kind, network, conv in (("Standard", "lora", 0), ("Kohya LoCon", "lora", 6), ("LyCORIS/LoHa", "loha", 6), ("Kohya LoKr", "lokr", 6)):
            _, like, now = self.old(window % kind, name="k.json")
            self.assertEqual((like["taken"]["network"], now["network"], now["conv_rank"], now["warmup"], like["not_taken"]), (network, network, conv, 0.1, {}), kind)
            self.assertEqual("conv_dim" in like.get("did_not_count", {}), not conv)
        self.assertEqual(self.old(window % "LyCORIS/iA3", name="k.json")[1]["not_taken"], {"network": "LyCORIS/iA3"})
        self.assertEqual(self.old('network_dim = 8\nnetwork_module = "lycoris.kohya"\nnetwork_args = ["algo=loha", "conv_dim=2"]\n')[2]["network"], "loha")
        self.assertEqual(self.old('network_dim = 8\nnetwork_module = "networks.dylora"\n')[1]["not_taken"], {"network": "networks.dylora"})

    def test_what_the_file_is_silent_about_was_off(self):
        _, like, now = self.old("network_dim = 8\n")
        self.assertEqual((now["conv_rank"], now["min_snr"], now["gather"], now["batch"]), (0, 0, 1, 1))
        self.assertEqual(like["off"], ["batch", "conv_alpha", "conv_rank", "gather", "min_snr", "noise_offset"])
        self.assertLessEqual({"scheduler", "learning_rate"}, set(like["from_the_recipe"]))

    def test_two_sides_become_one_with_as_many_pixels(self):
        _, like, now = self.old("network_dim = 8\n[[datasets]]\nresolution = [896, 1152]\n")
        self.assertEqual((now["resolution"], like["changed"]["resolution"]), (1024, "896, 1152"))

    def test_the_forms_other_trainers_write(self):
        # A .yaml may be written like JSON as well, and this one needs no reader that may be missing.
        process = {"type": "sd_trainer", "network": {"type": "lora", "linear": 24, "linear_alpha": 12}, "save": {"save_every": 250}, "datasets": [{"folder_path": "D:/x", "resolution": [512, 768, 1024], "num_repeats": 3}], "train": {"steps": 2000, "batch_size": 1, "lr": 2e-4, "optimizer": "adamw8bit"}}
        told, like, now = self.old(json.dumps({"job": "extension", "config": {"process": [process]}}), recipe="anima-style", name="old.json")
        self.assertEqual((like["written_for"], now["rank"], now["alpha"], now["learning_rate"], now["resolution"], told["steps"], like["changed"]), ("ai-toolkit", 24, 12, 2e-4, 1024, 2000, {"resolution": "512, 768, 1024"}))
        window = {"__version": 14, "training_method": "LORA", "lora_rank": 24, "lora_alpha": 12.0, "learning_rate": 1e-4, "learning_rate_warmup_steps": 100, "learning_rate_scheduler": "COSINE", "optimizer": {"optimizer": "ADAMW_8BIT"}, "batch_size": 2, "gradient_accumulation_steps": 2,
                  "epochs": 40, "save_every": 5, "save_every_unit": "EPOCH", "resolution": "768,1024", "loss_weight_fn": "CONSTANT", "loss_weight_strength": 5.0, "ema": "OFF", "ema_decay": 0.999, "concepts": [{"path": "D:/x", "balancing": 2.0, "balancing_strategy": "REPEATS"}]}
        told, like, now = self.old(json.dumps(window), name="one.json")
        self.assertEqual((like["written_for"], now["rank"], now["alpha"], now["looks"], now["save_after_looks"], now["warmup"], now["resolution"], now["min_snr"], now.get("average", 0), told["steps"]), ("OneTrainer", 24, 12, 80, 10, 50, 1024, 0, 0, 400))
        self.assertEqual(self.old(json.dumps({**window, "loss_weight_fn": "MIN_SNR_GAMMA", "save_every_unit": "MINUTE"}), name="one.json")[2]["min_snr"], 5)

    def test_a_rank_out_of_reach_and_a_list_of_pictures_are_not_taken_for_something_unknown(self):
        self.assertEqual(self.old('network_module = "networks.lora"\nnetwork_dim = 256\nlearning_rate = 1e-4\n')[1]["not_taken"], {"rank": "256"})
        for text, code in (("[[datasets]]\nresolution = 1024\nbatch_size = 2\n[[datasets.subsets]]\nimage_dir = 'D:/x'\nnum_repeats = 2\n", "training_settings_pictures"), ("colour = 2\n", "training_settings_unknown")):
            with self.assertRaises(Trouble) as caught:
                self.old(text)
            self.assertEqual((caught.exception.code, caught.exception.repairs[0].do), (code, "train_recipe"))


if __name__ == "__main__":
    unittest.main()
