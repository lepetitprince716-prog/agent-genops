import hashlib
import json
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile
from dataclasses import replace
from pathlib import Path
from unittest import mock

from underlight.hub.troubles import Trouble
from underlight.training import bringing_back, card, choosing, comparing, keeping, layers, recipes, running, state, taking_out, tuning
from underlight.training.test_training import Home, drawing, header_of
from underlight.training.trainers import about, old_settings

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
        hold = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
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
        told = replace(told, installs=["-r requirements.txt"], fetch={"version": "1", "source": {"url": f"file://{shop / 't.zip'}".replace("我的 base", "%E6%88%91%E7%9A%84%20base"), "bytes": 1}, "files": []})
        object.__setattr__(told, "place", about.everyone()["sd-scripts"].place)
        job = self.job()
        with mock.patch.object(taking_out, "catalogue", lambda: {"files": files}), mock.patch.object(taking_out, "_trainer", lambda *_: told):
            out = Path(self.out(job)["folder"])
        run = lambda *words, **more: subprocess.run(["bash", str(out / "start.sh"), *words], capture_output=True, text=True, timeout=120, **more)
        no = run(input="n\n")
        self.assertEqual((no.returncode, (out / "trainer").exists()), (1, False), no.stdout + no.stderr)
        yes = run("yes")
        self.assertEqual(yes.returncode, 0, yes.stdout + yes.stderr)
        self.assertIn("trained trainer", yes.stdout)
        self.assertIn("Copy the folder result back", yes.stdout)
        made = (out / "result" / "style-step00000004.safetensors").stat().st_mtime_ns
        self.assertEqual((run().returncode, (out / "result" / "style-step00000004.safetensors").stat().st_mtime_ns), (0, made), "what is done is not done again")
        again = run("again", stdin=subprocess.DEVNULL)
        self.assertEqual(again.returncode, 0, "nothing is fetched twice, so nothing is asked: " + again.stdout + again.stderr)
        (out / "trainer" / "library.py").write_text("raise SystemExit('no memory')")
        self.assertEqual(run("again").returncode, 1)
        back = bringing_back.train_bring_back(self.call, [str(out / "result")]).result
        self.assertEqual((back["training"], back["versions"][0]["step"]), (job.id, 4))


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


if __name__ == "__main__":
    unittest.main()
