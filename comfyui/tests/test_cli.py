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
from comfykit.report import shell_quote  # noqa: E402
from fake_comfy import FakeComfy  # noqa: E402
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
        self.assertIn("--wait-queue", out)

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
        self.assertIn("seed comes from node 9, which also sets other inputs", out)
        self.assertIn("remove the link into the sampler's seed", out.split("NEXT:", 1)[-1])
        code, out = call("--url", self.server.url, "run", str(self.wf), "--seed", "77", "--out", str(self.dir / "o"))
        self.assertEqual(code, 0, out)
        self.assertIn("--seed: the sampler's seed comes from node 9", out)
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
        self.assertTrue(any(f"{script} run WORKFLOW.json --steps" in n for n in data["next"]), data["next"])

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
