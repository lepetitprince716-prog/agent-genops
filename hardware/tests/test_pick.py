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
    def test_every_build_of_the_list_has_files_and_a_family_with_settings(self):
        picks = pick.load_picks()
        for use in pick.USES:
            builds = pick.listed(picks["uses"][use])
            self.assertEqual({b.name for b in builds if not b.files}, set())
            self.assertGreaterEqual(len(builds), 3, use)
            for build in builds:
                for f in build.files:
                    self.assertTrue(f["page"].startswith("https://"), f["file"])
                    self.assertGreater(f["size_gb"], 0, f["file"])
                self.assertTrue(build.terms.startswith("https://"), build.name)
                self.assertNotIn(",", build.name, "names are joined with commas in the output")
                if not build.marked:
                    self.assertTrue(presets.guess(build.files[0]["file"]), f"{build.name}: no starting settings")

    def test_the_wider_builds_resolve_and_are_not_in_the_list(self):
        picks, table = pick.load_picks(), pick.load_files()
        known = {f["name"] for f in json.loads(pick.LIST.read_text(encoding="utf-8"))["files"]}
        for use in pick.USES:
            for entry, build in zip(picks["wider"][use], pick.wider(picks["wider"][use], table)):
                self.assertNotIn(build.files[0]["file"], known, build.name)
                self.assertIn(entry["source"], build.files[0]["models"])
                self.assertTrue(presets.guess(build.files[0]["file"]), build.name)

    def test_no_size_or_page_is_written_down_twice(self):
        self.assertNotRegex(pick.PICKS.read_text(encoding="utf-8"), r"https?://|\"(size_gb|page|sha256)\"")

    def test_both_file_tables_agree_where_they_meet(self):
        sizes = {f["name"]: (f["folder"], f["bytes"]) for f in json.loads(pick.LIST.read_text(encoding="utf-8"))["files"]}
        met = [(f, *sizes[f["file"]]) for f in pick.load_files() if f["file"] in sizes]
        self.assertGreater(len(met), 30)
        for f, folder, size in met:
            self.assertEqual(f["folder"], folder, f["file"])
            self.assertAlmostEqual(f["size_gb"], size / 1e9, delta=0.002, msg=f["file"])

    def test_the_first_pick_is_the_one_the_desk_draws_with(self):
        card = ROOT.parent / "underlight" / "cards" / "text_to_picture" / "card.json"
        data = json.loads(pick.LIST.read_text(encoding="utf-8"))
        bundles = {b["id"]: b for b in data["bundles"]}
        desk = [bundles[choice["model"]] for choice in json.loads(card.read_text(encoding="utf-8"))["choices"]]
        uses = pick.load_picks()["uses"]
        for use in ("anime", "general"):
            first = next(b["name"] for b in desk if b["family"] in uses[use]["families"])
            _, report = run("--vram", "16", "--ram", "32", "--want", use)
            self.assertEqual(report["data"][use][0], first)

    def test_a_file_behind_a_login_names_the_page_where_one_signs_in(self):
        self.assertEqual(pick.page_of({"login": "https://example.com/model", "sources": [{"host": "huggingface"}]}),
                         "https://example.com/model")
        self.assertEqual(pick.page_of({"sources": [{"host": "huggingface", "repo": "a/b", "path": "x y.safetensors"}]}),
                         "https://huggingface.co/a/b/blob/main/x%20y.safetensors")

    def test_system_ram_is_read_on_this_computer(self):
        self.assertGreater(pick.system_ram() or 0, GIB)


class FitTests(unittest.TestCase):
    def test_eight_gigabytes(self):
        code, report = run("--vram", "8")
        self.assertEqual(code, 0)
        ok = lines(report, "ok")
        self.assertEqual(ok[0], "anime: Anima Turbo (4.2 GB in the diffusion model, 5.6 GB to download)")
        self.assertTrue(ok[1].startswith("general: MOSS-Image Turbo ("))
        self.assertTrue(ok[2].startswith("edit: MOSS-Image Edit ("))
        info = lines(report, "info")
        self.assertIn("  also fits: Anima Aesthetic, Illustrious XL 2.0", info)
        self.assertIn("  also fits, with terms to read first: Qwen-Image 2.1 Turbo", info)
        self.assertIn("the RAM check is skipped", info[2])
        self.assertTrue(any(line.startswith("  terms: https://") for line in info))
        self.assertIn("download only the build the user chooses", report["next"][0])
        self.assertTrue(report["next"][1].endswith("preset --guess anima-turbo-v1.2b.safetensors"))

    def test_a_card_sold_as_eight_gigabytes_reports_a_little_less(self):
        _, report = run("--vram", "7.996", "--ram", "15.8", "--want", "anime")
        self.assertEqual(report["data"]["anime"][0], "Anima Turbo")

    def test_a_big_card_is_also_offered_what_nobody_tried_and_told_so(self):
        _, report = run("--vram", "24", "--ram", "64", "--want", "general", "--want", "edit")
        self.assertEqual(report["data"]["general"], ["MOSS-Image Turbo", "MOSS-Image Base", "Krea 2 Turbo", "Qwen-Image 2.1 Turbo", "Ideogram 4.6"])
        self.assertIn("  may fit, untried: Qwen-Image 2512 (fp8), Stable Diffusion 1.5", lines(report, "info"))
        self.assertIn("  may fit, untried: Qwen-Image-Edit 2511 (fp8)", lines(report, "info"))

    def test_the_list_decides_what_a_card_can_do(self):
        _, report = run("--vram", "12", "--ram", "32", "--want", "general")
        self.assertNotIn("Ideogram 4.6", json.dumps(report))
        _, report = run("--vram", "6", "--ram", "16", "--want", "anime")
        self.assertEqual(lines(report, "ok"), [])
        self.assertIn("the smallest, Anima Turbo, needs about 8.0 GB", lines(report, "warn")[0])

    def test_a_small_card_gets_the_small_untried_checkpoint(self):
        _, report = run("--vram", "3.1", "--want", "general")
        self.assertIn("general: Stable Diffusion 1.5 (1.7 GB in the diffusion model, 2.1 GB", lines(report, "ok")[0])
        self.assertIn("untried on a computer like this one", lines(report, "ok")[0])

    def test_system_ram_rules_out_builds_that_fit_the_gpu(self):
        _, report = run("--vram", "16", "--ram", "16", "--want", "general")
        self.assertIn("  Krea 2 Turbo fits the GPU but needs about 24 GB of system RAM", lines(report, "info"))
        self.assertNotIn("Krea 2 Turbo", report["data"]["general"])
        self.assertIn("close other programs first", lines(report, "ok")[0])
        _, report = run("--vram", "24", "--ram", "8", "--want", "anime")
        self.assertEqual(lines(report, "ok"), [])
        self.assertIn("nothing fits the system RAM; Anima Turbo fits the GPU but needs about 16 GB",
                      lines(report, "warn")[0])

    def test_a_mac_is_offered_the_list_as_untried_and_no_fp8(self):
        _, report = run("--mac", "64")
        self.assertEqual(picks_of(report), {"anime": [], "general": [], "edit": []})
        self.assertEqual(report["data"]["untried"]["anime"][0], "Anima Turbo")
        self.assertNotIn("fp8", json.dumps(report["data"]))
        self.assertTrue(all("untried on a computer like this one" in line for line in lines(report, "ok")))

    def test_nothing_that_left_the_line_up_comes_back(self):
        _, report = run("--vram", "96", "--ram", "256")
        self.assertNotRegex(json.dumps(report).lower(), r"kontext|nsfw|z-image")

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
        self.assertTrue(lines(report, "ok")[0].startswith("general: MOSS-Image Turbo ("))

    def test_a_mac_gets_the_same_picks_by_every_route(self):
        for gib in (8, 18, 24):
            with self.server(stats(kind="mps", vram_gib=gib, ram_gib=gib, name="mps")):
                _, by_server = run("--url", "http://127.0.0.1:8188")
            _, by_flag = run("--mac", str(gib))
            with mock.patch.object(pick, "is_apple_silicon", return_value=True), \
                    mock.patch.object(pick, "system_ram", return_value=gib * GIB):
                _, by_reading = run()
            self.assertEqual(by_server["data"], by_flag["data"], gib)
            self.assertEqual(by_flag["data"], by_reading["data"], gib)
        self.assertIn("counting two thirds of it as GPU memory, 16 GB", lines(by_flag, "info")[0])

    def test_reads_an_nvidia_card_when_no_comfyui_runs(self):
        with mock.patch.object(pick, "nvidia_gpu", return_value=("NVIDIA GeForce RTX 4060 Ti", 16 * GIB)), \
                mock.patch.object(pick, "system_ram", return_value=32 * GIB):
            code, report = run("--want", "general")
        self.assertEqual(code, 0)
        self.assertEqual(lines(report, "info")[0],
                         "NVIDIA GeForce RTX 4060 Ti on this computer: GPU memory 16 GB, system RAM 32 GB")
        self.assertTrue(lines(report, "ok")[0].startswith("general: MOSS-Image Turbo ("))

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
        self.assertTrue(lines(report, "ok")[0].startswith("anime: Anima Turbo"))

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
