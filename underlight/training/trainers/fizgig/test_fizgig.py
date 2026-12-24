import json
import os
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from underlight.training import recipes, trainers
from underlight.training.trainers import about, copies, handing, knowing, old_settings
from underlight.training.trainers import test_trainers as common
from underlight.training.trainers.fizgig import connect

CAPTURED = Path(__file__).parent / "captured"
PARSER = '''
def setup_parser():
    p = argparse.ArgumentParser()
{words}
    for k in ("title", "thumbnail"):
        p.add_argument(f"--metadata_{{k}}", default=None)
    return p
'''
KNOWN = """family dit vae text_encoder dataset_config output_dir output_name max_train_epochs save_every_n_epochs save_state keep_last_n_states precision network_dim network_alpha learning_rate seed
 optimizer_type optimizer_args lr_scheduler lr_warmup_steps gradient_accumulation_steps gradient_checkpointing resume family_option blocks_to_swap""".split()


class Here(common.Place):
    def copy(self, *without: str) -> Path:
        self.text("AI/Fizgig/fizgig.py", "")
        self.text("AI/Fizgig/README.md", "# Fizgig\n> - **Fizgig 9.9.8 - today.**\n> - **Fizgig 9.9.7 - before.**\n")
        for family in ("anima", "sdxl", "krea2"):
            self.text(f"AI/Fizgig/src/fizgig/families/{family}.py", "")
        self.text("AI/Fizgig/src/fizgig/families/train.py", PARSER.format(words="\n".join(f'    p.add_argument("--{word}", default=None)' for word in KNOWN if word not in without)))
        self.text("AI/Fizgig/venv/Scripts/python.exe" if os.name == "nt" else "AI/Fizgig/venv/bin/python", "")
        return self.base / "AI" / "Fizgig"

    def plan(self, recipe: str = "anima-style", pictures: int = 40, values=None, **more):
        plan = common.plan_of(self.place, recipes.recipes()[recipe], "Fizgig", 16, pictures, str(self.copy()), ours=False, **more)
        return replace(plan, values={**plan.values, **(values or {})})

    def told(self, plan, part=1, *more):
        runs = trainers.commands(plan, self.place, part, *more)
        return runs, {flag: connect._said(runs[-1].words, flag) for flag in runs[-1].words if flag.startswith("--")}


class Handed(Here):
    def test_pictures_and_words_are_prepared_first_and_everything_lies_with_the_training(self):
        plan = self.plan(shows=[])
        runs, told = self.told(plan)
        self.assertEqual([run.does for run in runs], ["prepare", "prepare", "train"])
        self.assertEqual([run.words[run.words.index("--model") + 1] for run in runs[:2]], ["/models/qwen-image-vae", "/models/qwen3-06b"])
        self.assertEqual({run.words[run.words.index("--family") + 1] for run in runs}, {"anima"})
        self.assertFalse([word for run in runs for word in run.words if "{" in word])
        here = handing.slashed(self.place / "run" / "part1")
        self.assertEqual((told["--output_dir"], told["--max_train_epochs"], told["--save_every_n_epochs"]), ([here], ["24"], ["4"]))
        self.assertEqual((told["--dit"], told["--network_dim"], told["--optimizer_type"], told["--precision"]), (["/models/anima-base"], ["32"], ["adamw8bit"], ["auto"]))
        self.assertEqual((told["--metadata_thumbnail"], told["--save_state"]), (["off"], []))
        self.assertNotIn("--resume", told)
        data = (self.place / "run" / "part1" / "data.toml").read_text(encoding="utf-8")
        self.assertIn(f'cache_directory = {json.dumps(handing.slashed(self.place / "run" / "prepared"), ensure_ascii=False)}', data)
        self.assertIn("resolution = [1024, 1024]", data)

    def test_what_it_cannot_do_is_told_and_what_it_does_by_itself_is_not(self):
        plan = trainers.begin(self.plan(values={"blocks_out": 10, "conv_rank": 8}), self.place, 1)
        self.assertEqual(set(handing.hand(plan).left_out), {"timestep_scale", "blocks_out", "conv_rank"})

    def test_sdxl_is_one_file_and_takes_its_two_options(self):
        runs, told = self.told(self.plan("illustrious-style", values={"optimizer_args": ["weight_decay=0.1", "eps=1e-6"], "warmup": 0.1}))
        self.assertEqual({run.words[run.words.index("--model") + 1] for run in runs[:2]}, {"/models/illustrious-v2"})
        words = runs[-1].words
        self.assertEqual([words[place + 1] for place, word in enumerate(words) if word == "--family_option"], ["min_snr=5", "noise_offset=0.0357"])
        self.assertEqual((told["--optimizer_args"], told["--gradient_accumulation_steps"], told["--lr_warmup_steps"]), (["weight_decay=0.1 eps=1e-6"], ["2"], [str(round(self.plan("illustrious-style").total * 0.1))]))

    def test_krea_2_is_squeezed_and_moved_out_as_far_as_the_card_needs(self):
        _, told = self.told(self.plan("krea2-style", values={"blocks_out": 0}))
        self.assertEqual((told["--family"], told["--precision"], told["--blocks_to_swap"]), (["krea2"], ["auto"], ["-1"]))
        _, told = self.told(self.plan("krea2-style", values={"blocks_out": 12, "squeeze": "int8"}))
        self.assertEqual((told["--precision"], told["--blocks_to_swap"]), (["int8"], ["12"]))

    def test_krea_2_keeps_eight_bits_when_parts_of_it_are_to_wait_in_main_memory(self):
        """On a card with 16 GB it would choose four bits by itself, and then nothing waits there."""
        _, told = self.told(self.plan("krea2-style"))
        self.assertEqual((told["--precision"], told["--blocks_to_swap"]), (["int8"], ["16"]))

    def test_of_a_base_in_four_bits_nothing_is_said_to_wait_in_main_memory(self):
        plan = self.plan("krea2-style", values={"squeeze": "nf4"})
        self.assertIn("blocks_out", handing.hand(plan).left_out)
        self.assertFalse(handing.takes(plan, "blocks_out", 26))
        self.assertTrue(handing.takes(self.plan("krea2-style"), "blocks_out", 26))

    def test_a_base_that_is_not_to_be_squeezed_stays_whole(self):
        """Left to itself it takes Krea 2 in eight or four bits on every card."""
        for recipe in ("krea2-style", "anima-style", "illustrious-style"):
            _, told = self.told(self.plan(recipe, values={"squeeze": "none"}))
            self.assertEqual(told["--precision"], ["bf16"], recipe)

    def test_a_lokr_has_one_size_there_and_the_rank_is_told_as_left_out(self):
        for network, idle in (("lokr", {"rank", "alpha"}), ("lora", set())):
            told = handing.hand(self.plan(values={"network": network}), look_only=True).left_out
            self.assertEqual({"rank", "alpha"} & {*told}, idle, network)

    def test_an_optimizer_with_a_pace_of_its_own_follows_no_schedule_and_that_is_told(self):
        for optimizer, scheduler, idle in (("prodigy", "cosine", {"scheduler", "warmup"}), ("automagic", "constant", {"warmup"}), ("adamw8bit", "cosine", set())):
            told = handing.hand(self.plan(values={"optimizer": optimizer, "scheduler": scheduler, "warmup": 20}), look_only=True).left_out
            self.assertEqual({"scheduler", "warmup"} & {*told}, idle, optimizer)

    def test_krea_2_always_draws_its_steps_with_its_own_shift(self):
        for way, told in (("krea2_shift", False), ("logit_normal", True), ("shift", True)):
            self.assertEqual("timesteps" in handing.hand(self.plan("krea2-style", values={"timesteps": way}), look_only=True).left_out, told, way)

    def laid(self, plan):
        """The word lists as Hugging Face's own library finds them, beside the names of the snapshot."""
        runs, _ = self.told(replace(plan, environment=about.everyone()["Fizgig"].houses[0].environment))
        (there,) = Path(runs[0].environment["HF_HUB_CACHE"]).iterdir()
        snapshot = there / "snapshots" / (there / "refs" / "main").read_text(encoding="utf-8")
        self.assertEqual(there.parent, self.place / "run" / "hub")
        return there.name, {file.relative_to(snapshot).as_posix(): file.read_text(encoding="utf-8") for file in snapshot.rglob("*") if file.is_file()}

    def test_the_word_lists_of_anima_come_from_comfyui_and_nothing_goes_online(self):
        for name, folder in connect._FROM_COMFY.items():
            self.text(f"comfy_here/comfy/text_encoders/{folder}/{name.split('/')[-1]}", name)
        with mock.patch.object(connect.places, "last_start", lambda: SimpleNamespace(places=SimpleNamespace(comfy=self.base / "comfy_here"))):
            self.assertEqual(self.laid(self.plan()), (connect._ANIMA, {name: name for name in connect._FROM_COMFY}))

    def test_where_comfyui_lacks_them_the_word_lists_that_fizgig_fetched_before_do(self):
        cache = self.text(f"cache/{connect._ANIMA}/refs/main", "abc").parents[1]
        for name in ("tokenizer/tokenizer.json", "t5_tokenizer/tokenizer.json", "transformer/large.bin"):
            self.text(f"cache/{connect._ANIMA}/snapshots/abc/{name}", name)
        with mock.patch.object(connect.places, "last_start", lambda: SimpleNamespace(places=SimpleNamespace(comfy=self.base / "nowhere"))), mock.patch.dict(os.environ, {"HF_HUB_CACHE": str(cache.parent)}):
            self.assertEqual(self.laid(self.plan()), (connect._ANIMA, {name: name for name in ("tokenizer/tokenizer.json", "t5_tokenizer/tokenizer.json")}))

    def test_the_small_files_of_sdxl_come_from_our_folder(self):
        self.text("words/hub/models--sdxl/refs/main", "abc")
        self.text("words/hub/models--sdxl/snapshots/abc/vae/config.json", "{}")
        plan = self.plan("illustrious-style")
        self.assertIn("folder", about.everyone()["Fizgig"].bases["illustrious"].files)
        self.assertEqual(self.laid(replace(plan, files={**plan.files, "folder": str(self.base / "words")})), ("models--sdxl", {"vae/config.json": "{}"}))

    def test_moss_image_is_trained_there_with_the_word_list_of_our_folder(self):
        self.text("words/hub/models--OpenMOSS-Team--MOSS-Image-SFT/refs/main", "abc")
        self.text("words/hub/models--OpenMOSS-Team--MOSS-Image-SFT/snapshots/abc/tokenizer/tokenizer.json", "list")
        plan = self.plan("moss-style", values={"timesteps": "truncated_logit_normal"})
        runs, told = self.told(plan)
        self.assertEqual([run.words[run.words.index("--model") + 1] for run in runs[:2]], [plan.files["vae"], plan.files["text_encoder"]])
        self.assertEqual({run.words[run.words.index("--family") + 1] for run in runs}, {"moss_image"})
        self.assertEqual((told["--dit"], told["--precision"], told["--blocks_to_swap"], told["--network_dim"]), ([plan.files["dit"]], ["auto"], ["-1"], ["32"]))
        self.assertEqual((handing.hand(plan, look_only=True).left_out, handing.hand(replace(plan, values={**plan.values, "timesteps": "sigmoid"}), look_only=True).left_out), ((), ("timesteps",)))
        self.assertEqual(self.laid(replace(plan, files={**plan.files, "folder": str(self.base / "words")})), ("models--OpenMOSS-Team--MOSS-Image-Base", {"tokenizer/tokenizer.json": "list"}))

    def test_of_every_base_a_trial_knows_how_many_layers_a_whole_lora_has(self):
        self.assertEqual({base: known.pairs.get("lora") for base, known in about.everyone()["Fizgig"].bases.items()}, {"krea2": 264, "anima": 280, "illustrious": 722, "moss": 252})

    def test_an_older_copy_is_asked_and_not_guessed_at(self):
        self.copy("seed", "keep_last_n_states")
        found = knowing.words(self.base / "AI" / "Fizgig", [{"argparse": ["src/fizgig/families/train.py"]}], "")
        self.assertTrue({"metadata_title", "metadata_thumbnail", "network_dim"} <= set(found))
        self.assertNotIn("seed", found)

    def test_a_preview_is_drawn_on_the_way_and_not_put_into_the_file(self):
        plan = self.plan()
        self.assertTrue(plan.shows)
        _, told = self.told(plan)
        self.assertEqual((told["--sample_every_n_epochs"], told["--metadata_thumbnail"], told["--sample_at_first"]), (["4"], ["off"], []))
        self.assertEqual(len(Path(told["--sample_prompts"][0]).read_text(encoding="utf-8").splitlines()), 1)

    def test_going_on_hands_over_the_state_and_asks_for_no_first_picture_again(self):
        state = str(self.place / "run" / "part1" / "style-000008-state")
        _, told = self.told(self.plan(), 2, state, 320)
        self.assertEqual((told["--resume"], told["--max_train_epochs"]), ([handing.slashed(state)], ["24"]))
        self.assertNotIn("--sample_at_first", told)

    def test_the_copy_is_found_with_its_version_and_python(self):
        folder = self.copy()
        found, = copies.at(about.everyone(), folder)
        self.assertEqual((found.name, found.python is not None, found.can("anima"), found.can("illustrious"), found.can("nothing")), ("Fizgig 9.9.8", True, True, True, False))
        (folder / "src" / "fizgig" / "families" / "anima.py").unlink()
        self.assertFalse(found.can("anima"), "a copy from before this base")


class Old(Here):
    def read(self, **more):
        told = {
            "LEARNING_RATE": "5e-5", "NETWORK_DIM": "16", "NETWORK_ALPHA": "8", "NETWORK_TYPE": "LoRA (standard)", "MAX_TRAIN_EPOCHS": "30", "SAVE_EVERY_N_EPOCHS": "2", "SEED": "7", "DATASET_MEGAPIXELS": "1.0",
            "FAMILY_EMA": "0.98 (recommended)", "FAMILY_PRECISION": "4-bit NF4 (smallest)", "BLOCKS_SWAP": "Auto (detect from GPU)", "OPTIMIZER_TYPE": "automagic4", "OPTIMIZER_ARGS": "", "LR_SCHEDULER": "cosine", "CAPTION_DROPOUT": "0.10 (strong)",
            "SDXL_MIN_SNR": "5", "SDXL_NOISE_OFFSET": "0", "ADAPTIVE_LR": False, "SAVE_STATE": True, "ENABLE_BUCKET": True, "FAMILY_SLIDER_GUIDANCE": "3", "MAX_GRAD_NORM": "1.0", "FAMILY_FT": False,
        }
        return old_settings.read(Path(self.text("presets/mine.json", json.dumps({**told, **more}))), {"Fizgig": about.everyone()["Fizgig"]}, 40)

    def test_a_preset_of_its_window_is_read(self):
        """Its names are in capitals, its choices read as they do in the window, and most of it is for other kinds of training."""
        old = self.read()
        self.assertEqual(old.taken, {
            "looks": 30, "save_after_looks": 2, "resolution": 1024, "rank": 16, "alpha": 8, "learning_rate": 5e-05, "network": "lora", "optimizer": "automagic", "scheduler": "cosine", "min_snr": 5, "leave_out_words": 0.1, "seed": 7,
            "squeeze": "nf4", "blocks_out": 0, "average": 0.98,
        })
        self.assertEqual((old.refused, old.strange, old.idle, old.steps), ({}, {}, {}, 1200))

    def test_what_a_preset_leaves_to_fizgig_or_has_no_counterpart_here_is_told(self):
        old = self.read(ADAPTIVE_LR=True, FAMILY_PRECISION="Auto (fits your free VRAM)", MAX_GRAD_NORM="0.5", NETWORK_TYPE="LoKR (Kronecker)", LOKR_FACTOR="16")
        self.assertEqual((old.refused, old.taken["network"], {*old.strange}), ({"squeeze": "auto"}, "lokr", {"ADAPTIVE_LR", "MAX_GRAD_NORM", "LOKR_FACTOR"}))
        self.assertEqual((old.idle, {"learning_rate", "scheduler"} & old.taken.keys()), ({"LEARNING_RATE": "5e-5", "LR_SCHEDULER": "cosine"}, set()))


class Heard(Here):
    def write(self, log: str, *files: str) -> Path:
        here = self.place / "run" / "part1"
        for file in files:
            (here / file).parent.mkdir(parents=True, exist_ok=True)
            common.style_file(here / file) if file.endswith("tensors") else (here / file).write_text("{}")
        self.text("job/run/part1/log.txt", log)
        return here

    def test_looks_of_another_length_are_spread_over_our_steps(self):
        plan = self.plan(pictures=200)
        self.assertEqual((plan.total, connect.looks(plan)), (4002, (20, 3)))
        self.write("steps:  50%|##   | 2100/4200 [10:00<10:00,  1.00it/s, avr_loss=0.0812, lr=5e-5]", "style-000003.safetensors", "style-000006.safetensors", "style-000009.safetensors", "style-000009-state/training_state.json")
        seen = trainers.seen(plan, self.place, 1)
        self.assertEqual((seen.step, seen.loss, seen.resume_step), (2001, 0.0812, 1801))
        self.assertEqual([step for step, _ in seen.versions], [600, 1201, 1801])
        self.assertAlmostEqual(seen.seconds_per_step, 4200 / 4002)

    def test_what_the_real_trainer_wrote(self):
        """Captured from Fizgig 9.9.8 on a real card: forty pictures, two looks, a version after each."""
        plan = replace(self.plan(), total=80, save_every=40)
        log = (CAPTURED / "finished.txt").read_text(encoding="utf-8")
        self.write(log, "style-000001.safetensors", "style-000002.safetensors", "style.safetensors")
        seen = trainers.seen(plan, self.place, 1)
        self.assertEqual((seen.phase, seen.step, seen.loss, seen.ended, seen.error), ("training", 80, 0.0049, "finished", ""))
        self.assertAlmostEqual(seen.seconds_per_step, 0.885, 3)
        self.assertEqual([step for step, _ in seen.versions], [40, 80])
        self.write(log[: log.index(" 31/80")])
        seen = trainers.seen(plan, self.place, 1)
        self.assertEqual((seen.step, seen.ended), (30, ""))

    def test_a_state_without_its_last_file_is_not_gone_on_from(self):
        self.write("steps:  50%|##   | 480/960 [10:00<10:00,  1.00it/s, avr_loss=0.08]", "style-000008-state/training_state.json", "style-000012-state/optimizer.pt")
        self.assertEqual(trainers.seen(self.plan(), self.place, 1).resume_step, 320)

    def test_it_is_asked_only_when_the_end_of_a_look_is_near(self):
        plan = self.plan()
        for done, asked in ((0, False), (482, False), (510, True)):
            here = self.write(f"steps:  50%|##   | {done}/960 [10:00<10:00,  1.50s/it, avr_loss=0.08]")
            self.assertEqual((trainers.ask_to_stop(plan, self.place, 1), (here / ".pause_requested").exists()), (asked, asked), done)
        trainers.commands(plan, self.place, 1)
        self.assertFalse((here / ".pause_requested").exists(), "an old wish does not stop a new start")


if __name__ == "__main__":
    unittest.main()
