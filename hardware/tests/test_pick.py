# SPDX-License-Identifier: Apache-2.0
import contextlib
import io
import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills" / "model-picker" / "scripts"))

import pick  # noqa: E402
from comfykit import presets  # noqa: E402
from comfykit.client import ServerError  # noqa: E402

GIB = 1024 ** 3
REAL_NVIDIA_GPU = pick.nvidia_gpu  # setUp below replaces it


def run(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = pick.main([*argv, "--json"])
    return code, json.loads(out.getvalue())


def lines(report, level):
    return [f["text"] for f in report["findings"] if f["level"] == level]


def stats(kind="cuda", vram_gib=12, ram_gib=32, name="Test GPU"):
    return {"system": {"ram_total": ram_gib * GIB},
            "devices": [{"type": kind, "name": name, "vram_total": vram_gib * GIB}]}


def picks_of(report):
    return {use: report["data"].get(use) for use in pick.USES if use in report["data"]}


class DataTests(unittest.TestCase):
    def test_every_build_resolves_to_known_files_and_its_family(self):
        picks, table = pick.load_picks(), pick.load_files()
        families = presets.families()
        for use in pick.USES:
            self.assertTrue(picks["uses"][use], use)
            for build in picks["uses"][use]:
                files = pick.resolve(build, table)
                self.assertEqual(len(files), len(build["files"]), build["name"])
                for f in files:
                    self.assertTrue(f["page"].startswith("https://"), f["file"])
                    self.assertGreater(f["size_gb"], 0, f["file"])
                    if f not in build.get("extra_files", []) and len([r for r in table if r["file"] == f["file"]]) > 1:
                        self.assertIn(build["source"], f["models"], f"{build['name']}: {f['file']} from another model")
                self.assertIn(build["family"], families, build["name"])
                self.assertEqual(presets.guess(build["files"][0])[0], build["family"], build["name"])
                self.assertNotIn(",", build["name"], "names are joined with commas in the output")

    def test_system_ram_is_read_on_this_computer(self):
        self.assertGreater(pick.system_ram() or 0, GIB)


class FitTests(unittest.TestCase):
    def test_eight_gigabytes(self):
        code, report = run("--vram", "8")
        self.assertEqual(code, 0)
        ok = lines(report, "ok")
        self.assertTrue(ok[0].startswith("anime: Anima Aesthetic 1.1 (4.2 GB on the GPU, 5.6 GB to download)"))
        self.assertTrue(ok[1].startswith("general: Z-Image Turbo (int8)"))
        self.assertTrue(ok[2].startswith("edit: FLUX.1 Kontext dev (GGUF Q4)"))
        self.assertIn("ComfyUI-GGUF", ok[2])
        self.assertIn("  also fits: WAI-Illustrious v17, Illustrious XL 2.0", lines(report, "info"))
        self.assertIn("the RAM check is skipped", lines(report, "info")[1])
        self.assertIn("download only the build the user chooses", report["next"][0])
        self.assertTrue(report["next"][1].endswith("preset --guess anima-aesthetic-v1.1.safetensors"))

    def test_big_card_takes_the_first_build(self):
        _, report = run("--vram", "24", "--want", "general", "--want", "edit")
        ok = lines(report, "ok")
        self.assertEqual(len(ok), 2)
        self.assertTrue(ok[0].startswith("general: Qwen-Image 2512 (fp8)"))
        self.assertTrue(ok[1].startswith("edit: Qwen-Image-Edit 2511 (fp8)"))

    def test_a_checkpoint_counts_only_its_unet(self):
        _, report = run("--vram", "3.1", "--want", "general")
        self.assertTrue(lines(report, "ok")[0].startswith("general: Stable Diffusion 1.5 (1.7 GB on the GPU, 2.1 GB"))

    def test_system_ram_rules_out_builds_that_fit_the_gpu(self):
        _, report = run("--vram", "16", "--ram", "16", "--want", "general")
        self.assertTrue(lines(report, "ok")[0].startswith("general: Z-Image Turbo (int8)"))
        self.assertIn("  Krea 2 Turbo (fp8) fits the GPU but needs about 21 GB of system RAM", lines(report, "info"))

    def test_ram_check_keeps_four_gigabytes_for_the_system(self):
        _, report = run("--vram", "24", "--ram", "9", "--want", "anime")
        self.assertTrue(lines(report, "ok")[0].startswith("anime: Anima Aesthetic 1.1"))
        _, report = run("--vram", "24", "--ram", "8.9", "--want", "anime")
        self.assertEqual(lines(report, "ok"), [])
        self.assertIn("nothing fits the system RAM; Anima Aesthetic 1.1 fits the GPU but needs about 9 GB",
                      lines(report, "warn")[0])

    def test_nothing_fits_names_the_smallest(self):
        code, report = run("--vram", "4", "--want", "anime")
        self.assertEqual(code, 0)
        self.assertEqual(lines(report, "ok"), [])
        self.assertIn("the smallest, Anima Aesthetic 1.1, needs about 5.3 GB", lines(report, "warn")[0])
        self.assertEqual(report["next"], [])

    def test_a_use_asked_twice_is_shown_once(self):
        _, report = run("--vram", "8", "--want", "anime", "--want", "anime")
        self.assertEqual(len(lines(report, "ok")), 1)

    def test_numbers_must_be_above_zero(self):
        for bad in ("0", "-2", "nan", "inf", "eight"):
            with self.assertRaises(SystemExit) as caught, contextlib.redirect_stderr(io.StringIO()):
                pick.main(["--vram", bad])
            self.assertEqual(caught.exception.code, 2, bad)


class MachineTests(unittest.TestCase):
    def setUp(self):
        # Never read the computer running the tests unless a test says what it holds.
        for name, value in (("find_local_server", None), ("nvidia_gpu", None), ("is_apple_silicon", False)):
            patcher = mock.patch.object(pick, name, return_value=value)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = mock.patch.dict(pick.os.environ, {"COMFY_URL": ""})
        patcher.start()
        self.addCleanup(patcher.stop)

    def server(self, reply):
        if isinstance(reply, Exception):
            return mock.patch.object(pick.Client, "system_stats", side_effect=reply)
        return mock.patch.object(pick.Client, "system_stats", return_value=reply)

    def test_reads_the_machine_from_comfyui(self):
        with self.server(stats(vram_gib=12, ram_gib=32)):
            _, report = run("--url", "http://127.0.0.1:8188", "--want", "general")
        self.assertEqual(lines(report, "info")[0], "Test GPU at http://127.0.0.1:8188: GPU memory 12 GB, system RAM 32 GB")
        self.assertTrue(lines(report, "ok")[0].startswith("general: Z-Image Turbo (int8)"))

    def test_a_mac_gets_the_same_picks_by_every_route(self):
        for gib in (8, 18, 24):
            with self.server(stats(kind="mps", vram_gib=gib, ram_gib=gib, name="mps")):
                _, by_server = run("--url", "http://127.0.0.1:8188")
            _, by_flag = run("--mac", str(gib))
            _, by_numbers = run("--vram", str(gib * 2 / 3), "--ram", str(gib))
            with mock.patch.object(pick, "is_apple_silicon", return_value=True), \
                    mock.patch.object(pick, "system_ram", return_value=gib * GIB):
                _, by_reading = run()
            self.assertEqual(picks_of(by_server), picks_of(by_flag), gib)
            self.assertEqual(picks_of(by_flag), picks_of(by_numbers), gib)
            self.assertEqual(picks_of(by_flag), picks_of(by_reading), gib)
        self.assertIn("counting two thirds of it as GPU memory, 16 GB", lines(by_flag, "info")[0])

    def test_reads_an_nvidia_card_when_no_comfyui_runs(self):
        with mock.patch.object(pick, "nvidia_gpu", return_value=("NVIDIA GeForce RTX 4060 Ti", 16 * GIB)), \
                mock.patch.object(pick, "system_ram", return_value=32 * GIB):
            code, report = run("--want", "general")
        self.assertEqual(code, 0)
        self.assertEqual(lines(report, "info")[0],
                         "NVIDIA GeForce RTX 4060 Ti on this computer: GPU memory 16 GB, system RAM 32 GB")
        self.assertTrue(lines(report, "ok")[0].startswith("general: Krea 2 Turbo (fp8)"))

    def test_nvidia_smi_is_asked_for_name_and_memory_only(self):
        done = subprocess.CompletedProcess([], 0, stdout="NVIDIA GeForce RTX 4060, 8188\n")
        with mock.patch("pick.shutil.which", return_value="/usr/bin/nvidia-smi"), \
                mock.patch("pick.subprocess.run", return_value=done) as called:
            found = REAL_NVIDIA_GPU()
        self.assertEqual(found, ("NVIDIA GeForce RTX 4060", 8188 * 2 ** 20))
        self.assertEqual(called.call_args.args[0][1:],
                         ["--query-gpu=name,memory.total", "--format=csv,noheader,nounits"])

    def test_cpu_only_comfyui_here_falls_back_to_this_computer(self):
        with self.server(stats(kind="cpu", vram_gib=0)), \
                mock.patch.object(pick, "nvidia_gpu", return_value=("NVIDIA GeForce RTX 3060", 12 * GIB)), \
                mock.patch.object(pick, "system_ram", return_value=32 * GIB):
            code, report = run("--url", "http://127.0.0.1:8188", "--want", "anime")
        self.assertEqual(code, 0)
        self.assertIn("runs on the CPU, so it does not show the GPU; reading this computer instead",
                      lines(report, "warn")[0])
        self.assertTrue(any(n.startswith("to see why ComfyUI is not using a GPU, run: ") and n.endswith(" doctor")
                            for n in report["next"]))
        self.assertTrue(lines(report, "ok")[0].startswith("anime: Anima Aesthetic 1.1"))

    def test_cpu_only_comfyui_elsewhere_asks_the_user(self):
        with self.server(stats(kind="cpu", vram_gib=0)), \
                mock.patch.object(pick, "nvidia_gpu", side_effect=AssertionError("read the wrong computer")):
            code, report = run("--url", "http://render-box.example:8188")
        self.assertEqual(code, 2)
        self.assertEqual(lines(report, "ok"), [])
        self.assertIn("runs on the CPU", lines(report, "fail")[0])
        self.assertTrue(any(n.startswith("ask the user how many GB") for n in report["next"]))

    def test_replies_that_are_not_comfyui_are_reported(self):
        for reply in ("<html>hello</html>", [1, 2], {}, {"system": {}, "devices": []},
                      {"system": {}, "devices": [{"type": "cuda", "vram_total": "8GB"}]},
                      ServerError("cannot reach", kind="refused")):
            with self.server(reply):
                code, report = run("--url", "http://render-box.example:8188")
            self.assertEqual(code, 2, reply)
            self.assertEqual(len(lines(report, "fail")), 1, reply)

    def test_a_bad_address_is_reported(self):
        code, report = run("--url", "http://[::1")
        self.assertEqual(code, 2)
        self.assertIn("not a valid address", lines(report, "fail")[0])

    def test_nothing_to_read_asks_the_user_without_made_up_numbers(self):
        code, report = run()
        self.assertEqual(code, 2)
        self.assertIn("cannot tell how much GPU memory", lines(report, "fail")[0])
        self.assertTrue(report["next"][0].startswith("ask the user how many GB of memory the graphics card has"))
        self.assertTrue(report["next"][1].startswith("for a Mac with Apple silicon"))
        self.assertFalse(any(" --vram 8" in n for n in report["next"]))


if __name__ == "__main__":
    unittest.main()
