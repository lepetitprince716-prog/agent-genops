# SPDX-License-Identifier: Apache-2.0
"""End-to-end CLI behaviour against a fake ComfyUI server."""

from __future__ import annotations

import contextlib
import io
import json
import os
import shlex
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "skills" / "comfyui" / "scripts"))
sys.path.insert(0, str(HERE))

from comfykit import cli, runner  # noqa: E402
from comfykit.client import ServerError  # noqa: E402
from comfykit.report import shell_quote  # noqa: E402
from fake_comfy import FakeComfy, tiny_png  # noqa: E402
from test_files import fake_safetensors  # noqa: E402
from test_graph import sdxl  # noqa: E402


def call(*argv: str) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        code = cli.main(list(argv))
    return code, out.getvalue()


class CLITests(unittest.TestCase):
    def setUp(self):
        self.server = FakeComfy().__enter__()
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.wf = self.dir / "wf.json"
        self.wf.write_text(json.dumps(sdxl()))
        self.patcher = mock.patch.object(runner, "POLL_START", 0.01)
        self.patcher.start()

    def tearDown(self):
        self.patcher.stop()
        self.server.__exit__()
        self.tmp.cleanup()

    def test_doctor_reports_server_and_workflow(self):
        code, out = call("--url", self.server.url, "doctor", "--workflow", str(self.wf))
        self.assertEqual(code, 0, out)
        self.assertIn("ComfyUI 0.45.0", out)
        self.assertIn("16.0 GB total", out)
        self.assertIn("every node type in the workflow is installed", out)

    def test_doctor_names_the_model_picker_command_only_when_it_is_installed(self):
        picker = self.dir / "model-picker"
        with mock.patch.object(cli.doctor.kit, "sibling", return_value=picker):
            _, out = call("--url", self.server.url, "doctor")
        self.assertIn(f"which models fit 16 GB: {'python' if os.name == 'nt' else 'python3'} "
                      f"{shell_quote(str(picker / 'scripts' / 'pick.py'))} --vram 16 --ram 32", out)
        with mock.patch.object(cli.doctor.kit, "sibling", return_value=None):
            _, out = call("--url", self.server.url, "doctor")
        self.assertNotIn("which models fit", out)

    def test_doctor_flags_missing_file_with_fix(self):
        graph = sdxl()
        graph["1"]["inputs"]["ckpt_name"] = "sd_xl_base.safetensors"
        self.wf.write_text(json.dumps(graph))
        code, out = call("--url", self.server.url, "doctor", "--workflow", str(self.wf))
        self.assertEqual(code, 1)
        self.assertIn("closest: sd_xl_base_1.0.safetensors", out)
        wf, script = shell_quote(str(self.wf)), shell_quote(str(cli.SCRIPT))
        self.assertIn(f"{script} --url {self.server.url} run {wf} --set 1.ckpt_name=sd_xl_base_1.0.safetensors --count 1", out)

    def run_next(self, out: str, lead: str):
        line = next(l for l in out.splitlines() if l.startswith("NEXT:") and lead in l)
        words = shlex.split(line.split(lead, 1)[1].split("   (")[0])
        self.assertEqual(Path(words[1]).name, "comfy.py")
        return call(*words[2:])

    def test_next_command_runs_as_printed(self):
        graph = sdxl()
        graph["1"]["inputs"]["ckpt_name"] = "sd_xl_base.safetensors"
        self.wf.write_text(json.dumps(graph))
        _, out = call("--url", self.server.url, "doctor", "--workflow", str(self.wf))
        line = next(l for l in out.splitlines() if l.startswith("NEXT:") and " run " in l)
        words = shlex.split(line[len("NEXT:"):].split("   (")[0])
        self.assertEqual(Path(words[1]).name, "comfy.py")
        self.assertTrue(Path(words[1]).is_file())
        code, out = call(*words[2:], "--out", str(self.dir / "o"))
        self.assertEqual(code, 0, out)
        self.assertEqual(self.server.submitted[-1]["1"]["inputs"]["ckpt_name"], "sd_xl_base_1.0.safetensors")

    def test_doctor_cpu_flag_says_how_to_use_the_gpu(self):
        self.server.system["argv"] = ["main.py", "--cpu"]
        self.server.devices = [{"name": "cpu", "type": "cpu", "vram_total": 0, "vram_free": 0}]
        _, out = call("--url", self.server.url, "doctor")
        self.assertIn("started with --cpu", out)
        self.server.system.update(argv=["main.py"], os="darwin")
        _, out = call("--url", self.server.url, "doctor")
        self.assertIn("references/install.md", out)

    def test_doctor_points_to_the_official_download_page(self):
        graph = sdxl()
        graph["1"]["inputs"]["ckpt_name"] = "Illustrious-XL-v2.0.safetensors"
        self.wf.write_text(json.dumps(graph))
        code, out = call("--url", self.server.url, "doctor", "--workflow", str(self.wf))
        self.assertEqual(code, 1)
        self.assertIn("https://huggingface.co/OnomaAIResearch/Illustrious-XL-v2.0/", out)
        self.assertIn("ComfyUI/models/checkpoints/", out)
        self.assertNotIn("--set", out)

    def test_doctor_lists_allowed_values_for_non_file_inputs(self):
        graph = sdxl()
        graph["6"]["inputs"]["sampler_name"] = "euler_a"
        self.wf.write_text(json.dumps(graph))
        _, out = call("--url", self.server.url, "doctor", "--workflow", str(self.wf))
        self.assertIn("allowed: euler, dpmpp_2m", out)
        self.assertNotIn("download euler_a", out)

    def test_run_flags_black_output(self):
        self.server.view_value = 0
        _, out = call("--url", self.server.url, "run", str(self.wf), "--out", str(self.dir / "o"))
        self.assertIn("one flat color (brightness 0 of 255)", out)
        self.assertIn('explain "black image"', out)
        self.server.view_value = None
        _, out = call("--url", self.server.url, "run", str(self.wf), "--out", str(self.dir / "o2"))
        self.assertNotIn("flat color", out)

    def test_run_accepts_webui_sampler_names(self):
        call("--url", self.server.url, "run", str(self.wf), "--sampler", "Euler a", "--out", str(self.dir / "o"))
        self.assertEqual(self.server.submitted[-1]["6"]["inputs"]["sampler_name"], "euler_ancestral")

    def test_doctor_install_folder_of_a_portable_build(self):
        portable = self.dir / "ComfyUI_windows_portable"
        root = portable / "ComfyUI"
        (root / "comfy").mkdir(parents=True)
        (root / "main.py").write_text("")
        (root / "comfyui_version.py").write_text('__version__ = "0.45.0"\n')
        (portable / "python_embeded").mkdir()
        (root / "models" / "checkpoints").mkdir(parents=True)
        fake_safetensors(root / "models" / "checkpoints" / "style.safetensors", ["lora_unet_x.lora_down.weight"])
        (root / "custom_nodes" / "ComfyUI-Broken").mkdir(parents=True)
        log = portable / "comfyui_detail.log"
        broken = root / "custom_nodes" / "ComfyUI-Broken"
        log.write_text(f"Import times for custom nodes:\n   0.0 seconds (IMPORT FAILED): {broken}\n")
        code, out = call("doctor", "--comfy-dir", str(portable))
        self.assertEqual(code, 1, out)
        self.assertIn("ComfyUI 0.45.0 in ComfyUI/ (portable build)", out)
        self.assertIn("models/loras/", out)
        self.assertIn("failed to import at the last start: ComfyUI-Broken", out)
        self.assertIn(f"explain --log {shell_quote(str(log))}", out)
        self.assertIn("move each model file the FAIL lines name", out)

    def test_doctor_install_folder_without_the_program(self):
        data = self.dir / "Documents" / "ComfyUI"
        (data / "models" / "checkpoints").mkdir(parents=True)
        fake_safetensors(data / "models" / "checkpoints" / "style.safetensors", ["lora_unet_x.lora_down.weight"])
        (data / "custom_nodes" / "some-pack").mkdir(parents=True)
        code, out = call("doctor", "--comfy-dir", str(data))
        self.assertEqual(code, 1, out)
        self.assertIn("data folder ComfyUI/", out)
        self.assertIn("models/loras/", out)
        self.assertIn("1 custom node folder(s)", out)
        code, out = call("doctor", "--comfy-dir", str(self.dir))
        self.assertEqual(code, 1, out)
        self.assertIn("is not a ComfyUI folder", out)

    def test_bad_address_is_a_report_not_a_traceback(self):
        for url in ("http://[::1", "http://127.0.0.1:abc"):
            code, out = call("--url", url, "doctor")
            self.assertNotIn("Traceback", out)
            self.assertIn("FAIL", out, url)
            self.assertNotEqual(code, 0, url)

    def test_doctor_unreachable_is_hold(self):
        code, out = call("--url", "http://127.0.0.1:9", "doctor")
        self.assertEqual(code, 3)
        self.assertIn("NEXT:", out)

    def test_doctor_unreachable_points_a_first_time_user_to_the_guide_it_names(self):
        _, out = call("--url", "http://127.0.0.1:9", "doctor")
        self.assertIn("references/first-image.md", out)
        skill = Path(__file__).resolve().parents[1] / "skills" / "comfyui"
        self.assertTrue((skill / "references" / "first-image.md").is_file())

    def test_doctor_says_when_comfyui_is_on_another_computer(self):
        _, out = call("--url", self.server.url, "doctor")
        self.assertNotIn("references/remote.md", out)
        with mock.patch("comfykit.doctor._on_this_computer", return_value=False):
            _, out = call("--url", self.server.url, "doctor")
        self.assertIn("references/remote.md", out)
        skill = Path(__file__).resolve().parents[1] / "skills" / "comfyui"
        self.assertTrue((skill / "references" / "remote.md").is_file())

    def test_only_loopback_addresses_count_as_this_computer(self):
        from comfykit import doctor
        for url in ("http://127.0.0.1:8188", "http://localhost:8188", "http://[::1]:8188", "http://0.0.0.0:8188"):
            self.assertTrue(doctor._on_this_computer(url), url)
        for url in ("http://192.0.2.20:8188", "http://render-box.example:8188", "http://198.51.100.7:8188"):
            self.assertFalse(doctor._on_this_computer(url), url)

    def test_run_downloads_and_patches(self):
        out_dir = self.dir / "out"
        code, out = call("--url", self.server.url, "run", str(self.wf), "--prompt", "a red fox",
                         "--seed", "11", "--out", str(out_dir), "--label", "fox")
        self.assertEqual(code, 0, out)
        sent = self.server.submitted[-1]
        self.assertEqual(sent["5"]["inputs"]["text"], "a red fox")
        self.assertEqual(sent["6"]["inputs"]["seed"], 11)
        files = list(out_dir.glob("fox-11-*.png"))
        self.assertEqual(len(files), 1)
        self.assertTrue(files[0].read_bytes().startswith(b"\x89PNG"))

    def test_run_validation_error_suggests_set(self):
        graph = sdxl()
        graph["1"]["inputs"]["ckpt_name"] = "dreamshaper8.safetensors"
        self.wf.write_text(json.dumps(graph))
        code, out = call("--url", self.server.url, "run", str(self.wf), "--out", str(self.dir / "o"))
        self.assertEqual(code, 1)
        self.assertIn("closest available: dreamshaper_8.safetensors", out)
        wf, o = shell_quote(str(self.wf)), shell_quote(str(self.dir / "o"))
        self.assertIn(f"--url {self.server.url} run {wf} --out {o} --set 1.ckpt_name=dreamshaper_8.safetensors", out)

    def test_run_execution_error_is_explained(self):
        self.server.mode = "oom"
        code, out = call("--url", self.server.url, "run", str(self.wf), "--out", str(self.dir / "o"))
        self.assertEqual(code, 1)
        self.assertIn("OutOfMemoryError", out)
        self.assertIn("[cuda-oom]", out)
        self.assertIn("NEXT:", out)

    def test_run_refuses_busy_server(self):
        self.server.mode = "busy"
        code, out = call("--url", self.server.url, "run", str(self.wf), "--out", str(self.dir / "o"))
        self.assertEqual(code, 3)
        self.assertIn("if they agree to wait", out)
        self.assertEqual(out.split("NEXT:", 1)[-1].count("--wait-queue"), 1, out)
        code, out = call("--url", self.server.url, "run", str(self.wf), "--wait-queue", "0", "--out", str(self.dir / "o"))
        step = out.split("NEXT:", 1)[-1]
        self.assertIn("--wait-queue 600", step)
        self.assertNotIn("--wait-queue 0 ", step)
        code, out = call("--url", self.server.url, "run", str(self.wf), "--wait-queue", "1", "--out", str(self.dir / "o"))
        self.assertEqual(code, 3)
        self.assertIn("run the same command again once it is empty", out)
        self.assertEqual(self.server.submitted, [])

    def test_batch_stops_after_smoke_when_too_long(self):
        # Windows before Python 3.13 moves time.monotonic() in 15.6 ms steps, so a fast smoke image timed with it
        # can take 0 s and slip past the limit; a frozen clock makes that case certain here.
        with mock.patch.object(runner.time, "monotonic", return_value=1000.0):
            code, out = call("--url", self.server.url, "run", str(self.wf), "--count", "5", "--max-minutes", "0",
                             "--out", str(self.dir / "o"))
        self.assertEqual(code, 0, out)
        self.assertEqual(len(self.server.submitted), 1)
        self.assertIn("stopped after the smoke image", out)

    def _seed_from_primitive(self):
        graph = sdxl()
        graph["9"] = {"class_type": "PrimitiveInt", "inputs": {"value": 5}}
        graph["6"]["inputs"]["seed"] = ["9", 0]
        self.wf.write_text(json.dumps(graph))

    def test_batch_advances_a_seed_fed_from_a_primitive_node(self):
        self._seed_from_primitive()
        code, out = call("--url", self.server.url, "run", str(self.wf), "--count", "3", "--out", str(self.dir / "o"))
        self.assertEqual(code, 0, out)
        self.assertEqual([p["9"]["inputs"]["value"] for p in self.server.submitted], [5, 6, 7])
        self.assertTrue(all(p["6"]["inputs"]["seed"] == ["9", 0] for p in self.server.submitted))

    def test_seed_option_sets_a_seed_fed_from_a_primitive_node(self):
        self._seed_from_primitive()
        code, out = call("--url", self.server.url, "run", str(self.wf), "--count", "2", "--seed", "100",
                         "--out", str(self.dir / "o"))
        self.assertEqual(code, 0, out)
        self.assertEqual([p["9"]["inputs"]["value"] for p in self.server.submitted], [100, 101])
        self.assertNotIn("WARN", out)

    def test_batch_without_a_seed_to_change_sends_nothing(self):
        graph = sdxl()
        del graph["6"]["inputs"]["seed"]
        self.wf.write_text(json.dumps(graph))
        code, out = call("--url", self.server.url, "run", str(self.wf), "--count", "3", "--out", str(self.dir / "o"))
        self.assertEqual(code, 2, out)
        self.assertEqual(self.server.submitted, [])
        self.assertIn("all 3 images would be the same", out)

    def test_seed_that_cannot_be_set_is_not_reported_as_used(self):
        graph = sdxl()
        del graph["6"]["inputs"]["seed"]
        self.wf.write_text(json.dumps(graph))
        code, out = call("--url", self.server.url, "run", str(self.wf), "--seed", "100", "--out", str(self.dir / "o"))
        self.assertEqual(code, 0, out)
        self.assertIn("--seed: no seed or noise_seed input found", out)
        self.assertNotIn("seed 100", out)
        self.assertFalse(any("100" in p.name for p in (self.dir / "o").iterdir()))

    def test_batch_refuses_a_seed_shared_with_another_setting(self):
        self._seed_from_primitive()
        graph = json.loads(self.wf.read_text())
        graph["3"]["inputs"]["width"] = ["9", 0]
        self.wf.write_text(json.dumps(graph))
        code, out = call("--url", self.server.url, "run", str(self.wf), "--count", "3", "--out", str(self.dir / "o"))
        self.assertEqual(code, 2, out)
        self.assertEqual(self.server.submitted, [])
        self.assertIn("seed comes from node 9, which also sets width on node 3, so it is left alone", out)
        self.assertIn("--set " + shell_quote("6.seed=5"), out.split("NEXT:", 1)[-1])
        code, out = self.run_next(out, "give the sampler a seed of its own: ")
        self.assertEqual(code, 0, out)
        self.assertEqual([p["6"]["inputs"]["seed"] for p in self.server.submitted], [5, 6, 7])
        self.assertTrue(all(p["3"]["inputs"]["width"] == ["9", 0] and p["9"]["inputs"]["value"] == 5
                            for p in self.server.submitted))
        self.server.submitted.clear()
        code, out = call("--url", self.server.url, "run", str(self.wf), "--seed", "77", "--out", str(self.dir / "o"))
        self.assertEqual(code, 0, out)
        self.assertIn("--seed: the sampler's seed comes from node 9, which also sets width on node 3", out)
        self.assertIn("--set " + shell_quote("6.seed=77"), out.split("NEXT:", 1)[-1])
        self.assertEqual([p["9"]["inputs"]["value"] for p in self.server.submitted], [5])

    def test_batch_advances_a_seed_node_that_keeps_its_number_in_seed(self):
        graph = sdxl()
        graph["9"] = {"class_type": "Seed (rgthree)", "inputs": {"seed": 7}}
        graph["6"]["inputs"]["seed"] = ["9", 0]
        self.wf.write_text(json.dumps(graph))
        code, out = call("--url", self.server.url, "run", str(self.wf), "--count", "3", "--out", str(self.dir / "o"))
        self.assertEqual(code, 0, out)
        self.assertEqual([p["9"]["inputs"]["seed"] for p in self.server.submitted], [7, 8, 9])

    def test_batch_from_a_random_seed_asks_for_a_first_seed(self):
        graph = sdxl()
        graph["9"] = {"class_type": "Seed (rgthree)", "inputs": {"seed": -1}}
        graph["6"]["inputs"]["seed"] = ["9", 0]
        self.wf.write_text(json.dumps(graph))
        code, out = call("--url", self.server.url, "run", str(self.wf), "--count", "3", "--out", str(self.dir / "o"))
        self.assertEqual(code, 2, out)
        self.assertEqual(self.server.submitted, [])
        self.assertIn("--seed 1", out)
        code, out = call("--url", self.server.url, "run", str(self.wf), "--count", "3", "--seed", "1",
                         "--out", str(self.dir / "o"))
        self.assertEqual(code, 0, out)
        self.assertEqual([p["9"]["inputs"]["seed"] for p in self.server.submitted], [1, 2, 3])

    def test_batch_increments_seed(self):
        code, out = call("--url", self.server.url, "run", str(self.wf), "--count", "3", "--seed", "100",
                         "--out", str(self.dir / "o"))
        self.assertEqual(code, 0, out)
        self.assertEqual([p["6"]["inputs"]["seed"] for p in self.server.submitted], [100, 101, 102])

    def test_dry_run_sends_nothing(self):
        code, out = call("--url", self.server.url, "run", str(self.wf), "--steps", "40", "--dry-run")
        self.assertEqual(code, 0)
        self.assertIn("set #6.steps: 25 -> 40", out)
        self.assertEqual(self.server.submitted, [])

    def test_sweep_writes_sheet(self):
        code, out = call("--url", self.server.url, "sweep", str(self.wf), "--vary", "cfg=4,6", "--vary", "steps=10,20",
                         "--out", str(self.dir / "sw"))
        self.assertEqual(code, 0, out)
        sheets = list((self.dir / "sw").glob("sweep-*/index.html"))
        self.assertEqual(len(sheets), 1)
        rows = (sheets[0].parent / "results.csv").read_text().splitlines()
        self.assertEqual(len(rows), 5)
        self.assertEqual({p["6"]["inputs"]["seed"] for p in self.server.submitted}, {0})

    def test_sweep_refuses_a_setting_the_workflow_cannot_take(self):
        graph = sdxl()
        graph["3"] = {"class_type": "VAEEncode", "inputs": {"pixels": ["8", 0], "vae": ["1", 2]}}
        graph["8"] = {"class_type": "LoadImage", "inputs": {"image": "start.png"}}
        self.wf.write_text(json.dumps(graph))
        self.server.mode = "busy"  # the refusal comes before the queue check, so a busy server does not matter
        code, out = call("--url", self.server.url, "sweep", str(self.wf), "--vary", "size=512x512,1024x1024",
                         "--out", str(self.dir / "sw"))
        self.assertEqual(code, 2, out)
        self.assertEqual(out.count("does not start from an empty latent"), 1, out)
        self.assertIn("give the same workflow", out)
        self.assertIn("the WARN line above", out)
        self.assertEqual(self.server.submitted, [])
        self.assertFalse((self.dir / "sw").exists())

    def test_sweep_refuses_repeated_values(self):
        code, out = call("--url", self.server.url, "sweep", str(self.wf), "--vary", "cfg=7,7.0",
                         "--out", str(self.dir / "sw"))
        self.assertEqual(code, 2, out)
        self.assertIn("give the same workflow", out)
        self.assertIn("list each value once", out)
        self.assertNotIn("WARN", out)
        self.assertEqual(self.server.submitted, [])

    def test_sweep_reports_a_value_that_is_not_a_number(self):
        code, out = call("--url", self.server.url, "sweep", str(self.wf), "--vary", "steps=a,b",
                         "--out", str(self.dir / "sw"))
        self.assertEqual(code, 2, out)
        self.assertIn("--vary steps: 'a' is not a whole number", out)
        self.assertEqual(self.server.submitted, [])
        self.assertFalse((self.dir / "sw").exists())

    def test_sweep_without_a_seed_in_the_workflow_adds_no_seed_warning(self):
        graph = sdxl()
        del graph["6"]["inputs"]["seed"]
        self.wf.write_text(json.dumps(graph))
        code, out = call("--url", self.server.url, "sweep", str(self.wf), "--vary", "steps=10,20",
                         "--out", str(self.dir / "sw"))
        self.assertEqual(code, 0, out)
        self.assertNotIn("--seed", out)
        self.assertEqual(len(self.server.submitted), 2)
        page = next((self.dir / "sw").glob("sweep-*/index.html")).read_text(encoding="utf-8")
        self.assertIn("seed from the workflow", page)

    def test_sweep_names_no_seed_it_could_not_set(self):
        graph = sdxl()
        del graph["6"]["inputs"]["seed"]
        self.wf.write_text(json.dumps(graph))
        code, out = call("--url", self.server.url, "sweep", str(self.wf), "--vary", "steps=10,20", "--seed", "100",
                         "--out", str(self.dir / "sw"))
        self.assertEqual(code, 0, out)
        self.assertIn("--seed: no seed or noise_seed input found", out)
        page = next((self.dir / "sw").glob("sweep-*/index.html")).read_text(encoding="utf-8")
        self.assertIn("seed from the workflow", page)
        self.assertNotIn("seed 100", page)

    def test_sweep_from_a_random_seed_asks_for_a_seed_unless_it_varies_the_seed(self):
        graph = sdxl()
        graph["9"] = {"class_type": "Seed (rgthree)", "inputs": {"seed": -1}}
        graph["6"]["inputs"]["seed"] = ["9", 0]
        self.wf.write_text(json.dumps(graph))
        code, out = call("--url", self.server.url, "sweep", str(self.wf), "--vary", "steps=10,20",
                         "--out", str(self.dir / "sw"))
        self.assertEqual(code, 2, out)
        self.assertEqual(self.server.submitted, [])
        self.assertIn("--seed 1", out)
        code, out = call("--url", self.server.url, "sweep", str(self.wf), "--vary", "seed=3,4",
                         "--out", str(self.dir / "sw"))
        self.assertEqual(code, 0, out)
        self.assertEqual([p["9"]["inputs"]["seed"] for p in self.server.submitted], [3, 4])

    def test_commands_without_a_server_end_in_a_next_line(self):
        for argv in (["queue"], ["free"], ["cancel"], ["explain", "--prompt-id", "abc"],
                     ["sweep", str(self.wf), "--vary", "steps=10,20", "--out", str(self.dir / "sw")]):
            code, out = call("--url", "http://127.0.0.1:9", *argv)
            self.assertEqual(code, 3, (argv, out))
            self.assertIn("doctor", out.split("NEXT:", 1)[-1], (argv, out))

    def test_missing_files_end_in_a_next_line(self):
        for argv in (["inspect", str(self.dir / "missing.json")], ["fix", str(self.dir / "missing.png"), "--at", "0.5,0.5"]):
            code, out = call(*argv)
            self.assertEqual(code, 2, (argv, out))
            self.assertIn("file not found", out)
            self.assertIn("NEXT:", out)

    def test_after_one_image_the_next_step_fits_the_seed(self):
        no_seed = sdxl()
        del no_seed["6"]["inputs"]["seed"]
        random_seed = sdxl()
        random_seed["9"] = {"class_type": "Seed (rgthree)", "inputs": {"seed": -1}}
        random_seed["6"]["inputs"]["seed"] = ["9", 0]
        for graph, wanted, unwanted in ((sdxl(), "add --count N", "--set"),
                                        (no_seed, "renders the same image every time", "add --count N"),
                                        (random_seed, "--seed 1", "add --count N")):
            self.wf.write_text(json.dumps(graph))
            code, out = call("--url", self.server.url, "run", str(self.wf), "--out", str(self.dir / "o"))
            self.assertEqual(code, 0, out)
            self.assertIn(wanted, out)
            self.assertNotIn(unwanted, out.split("NEXT:", 1)[-1])
        code, out = self.run_next(out, "for a seed you can repeat, run: ")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.server.submitted[-1]["9"]["inputs"]["seed"], 1)

    def test_a_batch_on_a_sampler_without_a_seed_offers_one_image(self):
        graph = sdxl()
        del graph["6"]["inputs"]["seed"]
        self.wf.write_text(json.dumps(graph))
        code, out = call("--url", self.server.url, "run", str(self.wf), "--count", "3", "--out", str(self.dir / "o"))
        self.assertEqual(code, 2, out)
        step = out.split("NEXT:", 1)[-1]
        self.assertIn("render one image instead", step)
        self.assertNotIn("--count", step)
        code, out = self.run_next(out, "render one image instead: ")
        self.assertEqual(code, 0, out)
        self.assertEqual(len(self.server.submitted), 1)

    def test_a_batch_on_a_seed_written_as_text_counts_up_from_it(self):
        graph = sdxl()
        graph["6"]["inputs"]["seed"] = "7"
        self.wf.write_text(json.dumps(graph))
        code, out = call("--url", self.server.url, "run", str(self.wf), "--count", "2", "--out", str(self.dir / "o"))
        self.assertEqual(code, 2, out)
        self.assertIn("comes from node 6, where it is '7', not an integer", out)
        code, out = self.run_next(out, "give the sampler a seed of its own: ")
        self.assertEqual(code, 0, out)
        self.assertEqual([p["6"]["inputs"]["seed"] for p in self.server.submitted], [7, 8])

    def test_a_negative_seed_is_refused_before_anything_is_sent(self):
        image = self.dir / "made.png"
        image.write_bytes(tiny_png(64, 64, value=None, text={"prompt": json.dumps(sdxl())}))
        for argv in (["run", str(self.wf), "--seed", "-1", "--count", "3"],
                     ["sweep", str(self.wf), "--seed", "-1", "--vary", "steps=10,20"],
                     ["fix", str(image), "--seed=-5", "--where", "top"]):
            code, out = call("--url", self.server.url, *argv, "--out", str(self.dir / "o"))
            self.assertEqual(code, 2, (argv, out))
            self.assertIn("a seed is a whole number from 0 up", out)
            self.assertEqual(self.server.submitted, [])
            with mock.patch.object(cli.kit, "sibling", return_value=self.dir / "image-qa"):
                code, out = self.run_next(out, "run it without --seed: ")
            self.assertEqual(code, 0, (argv, out))
            self.assertNotIn("--seed", out.split("NEXT:", 1)[0])
            self.server.submitted.clear()
        code, out = call("--url", self.server.url, "sweep", str(self.wf), "--vary", "seed=-1,2",
                         "--out", str(self.dir / "o"))
        self.assertEqual(code, 2, out)
        self.assertIn("a seed is a whole number from 0 up", out)
        self.assertIn("correct that --vary value", out)
        self.assertEqual(self.server.submitted, [])

    def test_sweep_over_the_seed_names_each_cell_by_its_own_seed(self):
        graph = sdxl()
        graph["6"]["inputs"]["seed"] = 5
        self.wf.write_text(json.dumps(graph))
        code, out = call("--url", self.server.url, "sweep", str(self.wf), "--vary", "seed=3,4",
                         "--out", str(self.dir / "sw"))
        self.assertEqual(code, 0, out)
        folder = next((self.dir / "sw").glob("sweep-*"))
        self.assertNotIn("seed 5", (folder / "index.html").read_text(encoding="utf-8"))
        self.assertEqual(sorted(p.name for p in folder.glob("cell*.png")), ["cell01-3-1.png", "cell02-4-1.png"])

    def test_sweep_over_a_node_seed_input_runs_when_the_workflow_seed_is_random(self):
        graph = sdxl()
        graph["9"] = {"class_type": "Seed (rgthree)", "inputs": {"seed": -1}}
        graph["6"]["inputs"]["seed"] = ["9", 0]
        self.wf.write_text(json.dumps(graph))
        code, out = call("--url", self.server.url, "sweep", str(self.wf), "--vary", "9.seed=3,4",
                         "--out", str(self.dir / "sw"))
        self.assertEqual(code, 0, out)
        self.assertEqual([p["9"]["inputs"]["seed"] for p in self.server.submitted], [3, 4])

    def test_sweep_over_a_kept_seed_names_the_axis_that_works(self):
        self._seed_from_primitive()
        graph = json.loads(self.wf.read_text())
        graph["3"]["inputs"]["width"] = ["9", 0]
        self.wf.write_text(json.dumps(graph))
        code, out = call("--url", self.server.url, "sweep", str(self.wf), "--vary", "seed=3,4",
                         "--out", str(self.dir / "sw"))
        self.assertEqual(code, 2, out)
        self.assertEqual(self.server.submitted, [])
        self.assertIn("--vary " + shell_quote("6.seed=3,4"), out.split("NEXT:", 1)[-1])
        code, out = self.run_next(out, "vary the sampler's own seed: ")
        self.assertEqual(code, 0, out)
        self.assertEqual([p["6"]["inputs"]["seed"] for p in self.server.submitted], [3, 4])
        self.assertTrue(all(p["9"]["inputs"]["value"] == 5 for p in self.server.submitted))

    def test_sweep_with_a_seed_it_cannot_set_names_the_way_to_set_it(self):
        self._seed_from_primitive()
        graph = json.loads(self.wf.read_text())
        graph["3"]["inputs"]["width"] = ["9", 0]
        self.wf.write_text(json.dumps(graph))
        code, out = call("--url", self.server.url, "sweep", str(self.wf), "--seed", "7", "--vary", "steps=10,20",
                         "--out", str(self.dir / "sw"))
        self.assertEqual(code, 0, out)
        self.assertIn("--seed: the sampler's seed comes from node 9", out)
        self.assertTrue(out.split("NEXT:")[-1].strip().endswith("--set " + shell_quote("6.seed=7")), out)
        self.server.submitted.clear()
        code, out = self.run_next(out, "to compare at seed 7: ")
        self.assertEqual(code, 0, out)
        self.assertNotIn("left alone", out)
        self.assertNotIn("to compare at seed", out)
        self.assertEqual([p["6"]["inputs"]["seed"] for p in self.server.submitted], [7, 7])

    def test_sweep_over_the_seed_of_a_sampler_without_one_sends_nothing(self):
        graph = sdxl()
        del graph["6"]["inputs"]["seed"]
        self.wf.write_text(json.dumps(graph))
        code, out = call("--url", self.server.url, "sweep", str(self.wf), "--vary", "seed=1,2",
                         "--out", str(self.dir / "sw"))
        self.assertEqual(code, 2, out)
        self.assertEqual(self.server.submitted, [])
        self.assertIn("no seed input on its sampler", out)

    def test_a_server_error_during_a_render_ends_in_a_next_line(self):
        image = self.dir / "made.png"
        image.write_bytes(tiny_png(512, 512, value=None, text={"prompt": json.dumps(sdxl())}))
        down = ServerError("cannot reach the server: [Errno 61] Connection refused", kind="refused")
        broken = ServerError("HTTP 500 from /prompt", status=500)
        for argv in (["run", str(self.wf)], ["sweep", str(self.wf), "--vary", "steps=10,20"],
                     ["fix", str(image), "--where", "top"]):
            for exc, wanted, step in ((down, 3, "doctor"), (broken, 1, "explain --log")):
                with mock.patch.object(runner, "run_once", side_effect=exc):
                    code, out = call("--url", self.server.url, *argv, "--out", str(self.dir / "o"))
                self.assertEqual(code, wanted, (argv, out))
                self.assertIn(step, out.split("NEXT:", 1)[-1], (argv, out))
                self.assertNotIn("contact sheet", out)

    def test_an_error_answer_is_told_apart_from_no_server(self):
        self.server.fail_paths["/interrupt"] = 500
        code, out = call("--url", self.server.url, "cancel")
        self.assertEqual(code, 1, out)
        step = out.split("NEXT:", 1)[-1]
        self.assertIn("explain --log", step)
        self.assertNotIn("doctor", step)

    def test_a_damaged_or_fake_png_input_ends_in_a_next_line(self):
        made = tiny_png(16, 16, 128, text={"prompt": json.dumps(sdxl())})
        cut = self.dir / "cut.png"
        cut.write_bytes(made[:made.index(b"prompt") + 60])
        page = self.dir / "page.png"
        page.write_text("<html>403 Forbidden</html>", encoding="utf-8")
        for path in (cut, page):
            for argv in (["inspect", str(path)], ["run", str(path), "--out", str(self.dir / "o")]):
                code, out = call("--url", self.server.url, *argv)
                self.assertEqual(code, 2, (argv, out))
                self.assertIn("NEXT:", out, argv)
        self.assertEqual(self.server.submitted, [])

    def test_run_warns_when_its_image_cannot_be_read_back(self):
        self.server.view_bytes = tiny_png(16, 16, 128)[:-30]
        code, out = call("--url", self.server.url, "run", str(self.wf), "--out", str(self.dir / "o"))
        self.assertEqual(code, 0, out)
        self.assertIn("cannot be read back", out)

    def test_next_lines_hold_no_placeholders(self):
        for argv in (["--url", self.server.url, "doctor"], ["preset"], ["preset", "--guess", "nothing-known"],
                     ["preset", "--guess", "sd_xl_base_1.0.safetensors"], ["explain", "something nobody has seen"]):
            _, out = call(*argv)
            for line in out.splitlines():
                if line.startswith("NEXT:"):
                    self.assertNotRegex(line, r"WORKFLOW|\bFILE\b|FAMILY|MODEL_FILE_NAME", (argv, line))

    def test_every_failure_ends_with_a_next_line(self):
        image = self.dir / "made.png"
        image.write_bytes(tiny_png(64, 64, value=None, text={"prompt": json.dumps(sdxl())}))
        no_seed = json.loads(self.wf.read_text())
        failures = [
            ["explain", "--log", str(self.dir / "console.txt")],
            ["preset", "no-such-family"],
            ["run", str(self.wf), "--set", "no-equals-sign"],
            ["run", str(self.wf), "--set", "99.seed=1"],
            ["sweep", str(self.wf), "--vary", "steps"],
            ["sweep", str(self.wf), "--vary", "99.seed=1,2"],
            ["fix", str(image)],
            ["sweep", str(self.wf), "--vary", "steps=10,20,30", "--max-cells", "2"],
            ["doctor", "--workflow", str(self.dir / "unknown-node.json")],
        ]
        (self.dir / "unknown-node.json").write_text(json.dumps({**sdxl(), "8": {"class_type": "NoSuchNode", "inputs": {}}}))
        for argv in failures:
            with self.subTest(argv=argv[:2]):
                out_dir = ["--out", str(self.dir / "o")] if argv[0] in ("run", "sweep", "fix") else []
                code, out = call("--url", self.server.url, *argv, *out_dir)
                self.assertNotEqual(code, 0, out)
                self.assertIn("FAIL", out)
                self.assertIn("NEXT:", out)
        with mock.patch.object(sys, "stdin", io.StringIO("")):
            code, out = call("explain")
        self.assertEqual(code, 2, out)
        self.assertIn("explain --log comfyui-console.txt", out)
        late = runner.JobResult("p1", None, 0.1, status="timeout", error=["no result after 0 s"])
        for argv in (["run", str(self.wf)], ["sweep", str(self.wf), "--vary", "steps=10,20"],
                     ["fix", str(image), "--where", "top"]):
            with self.subTest(argv=argv[:1]), mock.patch.object(runner, "run_once", return_value=late):
                code, out = call("--url", self.server.url, *argv, "--out", str(self.dir / "o"))
                self.assertEqual(code, 1, out)
                self.assertIn("see its queue: ", out)
        self.assertEqual(no_seed, json.loads(self.wf.read_text()))

    def test_doctor_node_list_error_ends_with_the_console_step(self):
        for status in (500, 404):
            with self.subTest(status=status):
                self.server.fail_paths = {"/object_info": status}
                code, out = call("--url", self.server.url, "doctor")
                self.assertEqual(code, 1, out)
                self.assertIn("ComfyUI 0.45.0 at", out)
                self.assertIn(f"FAIL HTTP {status} from /object_info", out)
                self.assertIn("could not list its nodes", out)
                self.assertIn("explain --log comfyui-console.txt", out)
                self.assertNotIn("finds the server", out)

    def test_doctor_names_damaged_model_files_and_how_to_replace_them(self):
        root = self.dir / "ComfyUI"
        (root / "comfy").mkdir(parents=True)
        (root / "main.py").write_text("")
        (root / "models" / "checkpoints").mkdir(parents=True)
        (root / "models" / "loras").mkdir(parents=True)
        fake_safetensors(root / "models" / "checkpoints" / "cut.safetensors", ["model.diffusion_model.x.weight"],
                         truncate=True)
        (root / "models" / "loras" / "pointer.safetensors").write_text(
            "version https://git-lfs.github.com/spec/v1\noid sha256:" + "0" * 64 + "\nsize 123\n")
        code, out = call("doctor", "--comfy-dir", str(root))
        self.assertEqual(code, 1, out)
        self.assertIn("the download is incomplete", out)
        self.assertIn("this is a Git LFS pointer", out)
        self.assertIn("download each damaged model file again from its page", out)
        self.assertNotIn("move each model file", out)

    def test_doctor_names_the_base_of_every_lora_whether_or_not_a_file_is_damaged(self):
        root = self.dir / "ComfyUI"
        (root / "comfy").mkdir(parents=True)
        (root / "main.py").write_text("")
        loras = root / "models" / "loras"
        loras.mkdir(parents=True)
        fake_safetensors(loras / "ink.safetensors", ["lora_unet_x.lora_down.weight"],
                         meta={"ss_base_model_version": "sdxl_base_v1-0"})
        fake_safetensors(loras / "paper.safetensors", ["lora_unet_double_blocks_0.lora_down.weight"])
        lines = ("LoRA ink.safetensors: trained for sdxl_base_v1-0",
                 "LoRA paper.safetensors: trained for flux-like (double/single blocks)")
        _, out = call("doctor", "--comfy-dir", str(root))
        for line in lines:
            self.assertIn(line, out)
        (root / "models" / "checkpoints").mkdir()
        fake_safetensors(root / "models" / "checkpoints" / "cut.safetensors", ["model.diffusion_model.x.weight"],
                         truncate=True)
        code, out = call("doctor", "--comfy-dir", str(root))
        self.assertEqual(code, 1, out)
        for line in lines:
            self.assertIn(line, out)
        self.assertIn("download each damaged model file again from its page", out)

    def test_a_missing_console_file_says_how_to_get_it(self):
        log = self.dir / "console.txt"
        code, out = call("explain", "--log", str(log))
        self.assertEqual(code, 2, out)
        self.assertIn("ask the user for the last 40 lines of the ComfyUI console", out)
        log.write_text("torch.OutOfMemoryError: CUDA out of memory. Tried to allocate 2.00 GiB\n", encoding="utf-8")
        code, out = self.run_next(out, "then run: ")
        self.assertIn("[cuda-oom]", out)

    def test_explain_matches_and_misses(self):
        code, out = call("explain", "RuntimeError: CUDA out of memory. Tried to allocate 1 GiB")
        self.assertEqual(code, 1)
        self.assertIn("[cuda-oom]", out)
        code, out = call("explain", "something nobody has seen")
        self.assertEqual(code, 1)
        self.assertIn("no known pattern matched", out)

    def test_preset_guess_and_json(self):
        code, out = call("--json", "preset", "--guess", "sd_xl_base_1.0.safetensors")
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(data["data"]["family"], "sdxl")
        script = shell_quote(str(cli.SCRIPT))
        self.assertTrue(any(n.startswith("render with these settings: add --steps") for n in data["next"]), data["next"])
        self.assertFalse(any(script in n for n in data["next"]), data["next"])

    def test_nodes_lookup_uses_cached_map(self):
        graph = sdxl()
        graph["9"] = {"class_type": "FaceDetailer", "inputs": {}}
        self.wf.write_text(json.dumps(graph))
        cache = self.dir / "cache"
        (cache / "comfykit").mkdir(parents=True)
        (cache / "comfykit" / "extension-node-map.json").write_text(json.dumps(
            {"https://github.com/example/impact-pack": [["FaceDetailer"], {"title_aux": "Impact Pack"}]}))
        with mock.patch.dict(os.environ, {"XDG_CACHE_HOME": str(cache)}):
            code, out = call("--url", self.server.url, "nodes", str(self.wf), "--lookup")
        self.assertEqual(code, 1)
        self.assertIn("FaceDetailer: Impact Pack <https://github.com/example/impact-pack>", out)

    def test_ui_workflow_gets_export_hint(self):
        self.wf.write_text(json.dumps({"nodes": [], "links": []}))
        code, out = call("--url", self.server.url, "run", str(self.wf))
        self.assertEqual(code, 2)
        self.assertIn("Export (API)", out)


if __name__ == "__main__":
    unittest.main()
