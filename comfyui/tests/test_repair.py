# SPDX-License-Identifier: Apache-2.0
"""Repainting one area of a finished image: the graph that does it, and the fix command."""

from __future__ import annotations

import contextlib
import copy
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "skills" / "comfyui" / "scripts"))
sys.path.insert(0, str(HERE))

from comfykit import cli, graph as g, repair  # noqa: E402
from comfykit.report import shell_quote  # noqa: E402
from fake_comfy import FakeComfy, tiny_png  # noqa: E402
from test_graph import flux, hires, sdxl  # noqa: E402


def classes(graph: dict) -> list[str]:
    return sorted(node["class_type"] for node in graph.values())


def of_type(graph: dict, class_type: str) -> list[str]:
    return [nid for nid, node in graph.items() if node["class_type"] == class_type]


class AreaTests(unittest.TestCase):
    def test_areas_are_tiles_of_a_three_by_three_grid(self):
        self.assertEqual(repair.area_box("top-left", 832, 1216), (0, 0, 374, 547))
        self.assertEqual(repair.area_box("bottom-left", 832, 1216), (0, 669, 374, 1216))
        self.assertEqual(repair.area_box("bottom-right", 832, 1216), (458, 669, 832, 1216))
        x0, y0, x1, y1 = repair.area_box("middle", 832, 1216)
        self.assertLessEqual(abs(x0 + x1 - 832), 1)
        self.assertLessEqual(abs(y0 + y1 - 1216), 1)
        with self.assertRaises(repair.RepairError):
            repair.area_box("centre", 832, 1216)

    def test_point_gets_a_square_kept_inside_the_image(self):
        self.assertEqual(repair.point_box("0.5,0.5", 832, 1216), (291, 483, 541, 733))
        self.assertEqual(repair.point_box("0.98,0.02", 832, 1216), (582, 0, 832, 250))
        self.assertEqual(repair.point_side(512, 512), 192)
        self.assertEqual(repair.point_side(160, 900), 160)
        for bad in ("1.2,0.5", "0.5", "left,top"):
            with self.assertRaises(repair.RepairError):
                repair.point_box(bad, 832, 1216)

    def test_box_is_clamped_to_the_image_and_must_not_be_tiny(self):
        self.assertEqual(repair.parse_box("-10,20,900,400", 832, 1216), (0, 20, 832, 400))
        with self.assertRaises(repair.RepairError):
            repair.parse_box("10,10,30,500", 832, 1216)
        with self.assertRaises(repair.RepairError):
            repair.parse_box("10,10,30", 832, 1216)


class BuildTests(unittest.TestCase):
    def test_sdxl_area_is_cropped_rendered_larger_and_pasted_back(self):
        graph, seed = repair.build(sdxl(), "shot.png", (832, 1216), (0, 669, 374, 1216), 0.45, seed=7, add="detailed hands")
        self.assertEqual(seed, 7)
        self.assertNotIn("EmptyLatentImage", classes(graph))
        sampler = graph["6"]["inputs"]
        self.assertEqual((sampler["denoise"], sampler["seed"]), (0.45, 7))
        encode = graph[str(sampler["latent_image"][0])]
        self.assertEqual(encode["class_type"], "VAEEncode")
        self.assertEqual(encode["inputs"]["vae"], ["1", 2])
        big = graph[str(encode["inputs"]["pixels"][0])]["inputs"]
        self.assertEqual((big["width"] % 16, big["height"]), (0, 1024))
        load = graph[of_type(graph, "LoadImage")[0]]["inputs"]
        self.assertEqual(load["image"], "shot.png")
        crop = graph[of_type(graph, "ImageCrop")[0]]["inputs"]
        self.assertEqual((crop["x"], crop["y"], crop["width"], crop["height"]), (0, 669, 374, 547))
        paste = graph[of_type(graph, "ImageCompositeMasked")[0]]["inputs"]
        self.assertEqual((paste["x"], paste["y"]), (0, 669))
        self.assertEqual(str(paste["destination"][0]), of_type(graph, "LoadImage")[0])
        feather = graph[of_type(graph, "FeatherMask")[0]]["inputs"]
        self.assertEqual((feather["left"], feather["bottom"]), (0, 0))
        self.assertGreater(feather["top"], 0)
        self.assertGreater(feather["right"], 0)
        saves = of_type(graph, "SaveImage")
        self.assertEqual(len(saves), 1)
        self.assertEqual(graph[saves[0]]["inputs"]["filename_prefix"], "comfy_fix")
        self.assertEqual(graph["5"]["inputs"]["text"], "pos, detailed hands")
        self.assertEqual(graph["4"]["inputs"]["text"], "neg")

    def test_hires_graph_repaints_with_the_final_pass(self):
        graph, _ = repair.build(hires(), "shot.png", (1536, 1536), (0, 0, 691, 691), 0.5, seed=1)
        self.assertNotIn("6", graph)
        self.assertNotIn("LatentUpscaleBy", classes(graph))
        self.assertEqual(graph["9"]["inputs"]["denoise"], 0.5)
        self.assertEqual(graph[str(graph["9"]["inputs"]["latent_image"][0])]["class_type"], "VAEEncode")

    def test_flux_custom_sampler_gets_denoise_on_its_scheduler(self):
        graph, _ = repair.build(flux(), "shot.png", (1024, 1024), (0, 0, 460, 460), 0.4, seed=3)
        self.assertEqual(graph["18"]["inputs"]["denoise"], 0.4)
        self.assertEqual(graph["16"]["inputs"]["noise_seed"], 3)
        self.assertNotIn("EmptySD3LatentImage", classes(graph))
        encode = graph[str(graph["20"]["inputs"]["latent_image"][0])]
        self.assertEqual(encode["inputs"]["vae"], ["22", 0])

    def test_sampler_without_denoise_is_refused(self):
        graph = sdxl()
        graph["6"] = {"class_type": "KSamplerAdvanced", "inputs": {
            "add_noise": "enable", "noise_seed": 0, "steps": 25, "cfg": 7.0, "sampler_name": "euler", "scheduler": "normal",
            "start_at_step": 0, "end_at_step": 10000, "return_with_leftover_noise": "disable", "model": ["1", 0],
            "positive": ["5", 0], "negative": ["4", 0], "latent_image": ["3", 0]}}
        with self.assertRaisesRegex(repair.RepairError, "no denoise"):
            repair.build(g.normalise(graph), "shot.png", (1024, 1024), (0, 0, 460, 460), 0.4)

    def test_graph_without_a_save_node_is_refused(self):
        graph = sdxl()
        del graph["7"]
        with self.assertRaisesRegex(repair.RepairError, "SaveImage"):
            repair.build(graph, "shot.png", (1024, 1024), (0, 0, 460, 460), 0.4)

    def test_the_seed_returned_is_the_seed_the_sampler_reads(self):
        constant = sdxl()
        constant["8"] = {"class_type": "PrimitiveInt", "inputs": {"value": 123}}
        constant["6"]["inputs"]["seed"] = ["8", 0]
        shared = copy.deepcopy(constant)
        shared["6"]["inputs"]["steps"] = ["8", 0]
        fed = copy.deepcopy(constant)
        fed["9"] = {"class_type": "SeedConverter", "inputs": {"value": ["8", 0]}}
        fed["6"]["inputs"]["seed"] = ["9", 0]
        text = sdxl()
        text["6"]["inputs"]["seed"] = "123"
        for name, workflow in (("own number", sdxl()), ("constant", constant), ("constant shared with steps", shared),
                               ("fed by another node", fed), ("text", text)):
            with self.subTest(name):
                graph, seed = repair.build(workflow, "shot.png", (1024, 1024), (0, 0, 460, 460), 0.4, seed=77)
                value = graph["6"]["inputs"]["seed"]
                read = graph[str(value[0])]["inputs"]["value"] if g.is_link(value) else value
                self.assertEqual((seed, read), (77, 77))
        graph, _ = repair.build(shared, "shot.png", (1024, 1024), (0, 0, 460, 460), 0.4, seed=77)
        self.assertEqual((graph["8"]["inputs"]["value"], graph["6"]["inputs"]["steps"]), (123, ["8", 0]))
        graph, _ = repair.build(fed, "shot.png", (1024, 1024), (0, 0, 460, 460), 0.4, seed=77)
        self.assertFalse({"8", "9"} & set(graph))
        noiseless = flux()
        noiseless["16"] = {"class_type": "DisableNoise", "inputs": {}}
        _, seed = repair.build(noiseless, "shot.png", (1024, 1024), (0, 0, 460, 460), 0.4, seed=77)
        self.assertIsNone(seed)

    def test_a_fixed_image_can_be_fixed_again(self):
        first, _ = repair.build(sdxl(), "shot.png", (1024, 1024), (0, 0, 460, 460), 0.4, seed=1)
        second, _ = repair.build(first, "shot_fix.png", (1024, 1024), (564, 564, 1024, 1024), 0.4, seed=2)
        self.assertEqual(len(of_type(second, "LoadImage")), 1)
        self.assertEqual(second[of_type(second, "LoadImage")[0]]["inputs"]["image"], "shot_fix.png")
        self.assertEqual(len(of_type(second, "SaveImage")), 1)


def call(*argv: str) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        code = cli.main(list(argv))
    return code, out.getvalue()


class FixCommandTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.server = FakeComfy().__enter__()
        self.image = self.dir / "made.png"
        self.image.write_bytes(tiny_png(832, 1216, value=None, text={"prompt": json.dumps(sdxl())}))

    def tearDown(self):
        self.server.__exit__(None, None, None)
        self.tmp.cleanup()

    def test_fix_uploads_repaints_and_points_to_the_check(self):
        qa = self.dir / "image-qa"
        with mock.patch.object(cli.kit, "sibling", return_value=qa):
            code, out = call("--url", self.server.url, "fix", str(self.image), "--where", "bottom-left",
                             "--seed", "11", "--out", str(self.dir / "out"))
        self.assertEqual(code, 0, out)
        self.assertEqual(self.server.uploads, ["made.png"])
        sent = self.server.submitted[-1]
        self.assertEqual(sent[of_type(sent, "LoadImage")[0]]["inputs"]["image"], "made.png")
        self.assertEqual(sent["6"]["inputs"]["seed"], 11)
        self.assertTrue(any(p.name.startswith("made_fix-11") for p in (self.dir / "out").iterdir()))
        self.assertIn("long side of 1024 px (sdxl's own size)", out)
        self.assertIn(f"{shell_quote(str(qa / 'scripts' / 'qa.py'))} prepare", out)
        prepare = next(line for line in out.splitlines() if " prepare " in line)
        self.assertTrue(prepare.endswith(f" --url {self.server.url}"), prepare)

    def test_fix_review_command_names_the_server_from_the_environment(self):
        qa = self.dir / "image-qa"
        with mock.patch.object(cli.kit, "sibling", return_value=qa), \
                mock.patch.dict(os.environ, {"COMFY_URL": self.server.url}):
            code, out = call("fix", str(self.image), "--where", "bottom-left", "--seed", "11",
                             "--out", str(self.dir / "out"))
        self.assertEqual(code, 0, out)
        prepare = next(line for line in out.splitlines() if " prepare " in line)
        self.assertTrue(prepare.endswith(f" --url {self.server.url}"), prepare)
        self.assertIn("area 1/1 repainted", out)

    def test_fix_without_the_check_skill_says_to_compare_by_eye(self):
        with mock.patch.object(cli.kit, "sibling", return_value=None):
            code, out = call("--url", self.server.url, "fix", str(self.image), "--where", "top", "--out", str(self.dir / "o"))
        self.assertEqual(code, 0, out)
        self.assertIn("compare the repainted area with the original", out)
        self.assertNotIn("qa.py", out)

    def test_family_size_sets_the_render_size(self):
        graph = sdxl()
        graph["1"]["inputs"]["ckpt_name"] = "v1-5-pruned-emaonly.safetensors"
        self.image.write_bytes(tiny_png(512, 768, value=None, text={"prompt": json.dumps(graph)}))
        saved = self.dir / "fix.json"
        code, out = call("fix", str(self.image), "--where", "middle", "--dry-run", "--save", str(saved))
        self.assertEqual(code, 0, out)
        self.assertIn("long side of 512 px (sd15's own size)", out)
        built = json.loads(saved.read_text())
        big = next(n["inputs"] for n in built.values() if n["class_type"] == "ImageScale" and n["inputs"]["height"] == 512)
        self.assertLessEqual(big["width"], 512)

    def test_a_sampler_that_takes_no_seed_is_reported_without_one(self):
        graph = flux()
        graph["16"] = {"class_type": "DisableNoise", "inputs": {}}
        self.image.write_bytes(tiny_png(1024, 1024, value=None, text={"prompt": json.dumps(graph)}))
        code, out = call("fix", str(self.image), "--where", "top", "--seed", "77", "--dry-run")
        self.assertEqual(code, 0, out)
        line = next(line for line in out.splitlines() if "repainting" in line)
        self.assertIn("no seed (this workflow's sampler takes none)", line)
        self.assertNotIn("seed 77", line)

    def test_several_areas_are_repainted_one_after_another(self):
        with mock.patch.object(cli.kit, "sibling", return_value=None):
            code, out = call("--url", self.server.url, "fix", str(self.image), "--where", "top-left", "--where", "bottom-right",
                             "--seed", "5", "--out", str(self.dir / "out"))
        self.assertEqual(code, 0, out)
        self.assertEqual(len(self.server.submitted), 2)
        self.assertEqual(self.server.uploads[0], "made.png")
        self.assertTrue(self.server.uploads[1].startswith("made_fix-5"))
        crops = [next(n["inputs"] for n in g.values() if n["class_type"] == "ImageCrop") for g in self.server.submitted]
        self.assertEqual([(c["x"], c["y"]) for c in crops], [(0, 0), (458, 669)])
        self.assertIn("area 2/2 repainted", out)

    def test_render_size_is_capped_at_the_image_size(self):
        graph = sdxl()
        graph["1"]["inputs"]["ckpt_name"] = "krea2_turbo_bf16.safetensors"
        self.image.write_bytes(tiny_png(1024, 1024, value=None, text={"prompt": json.dumps(graph)}))
        saved = self.dir / "fix.json"
        code, out = call("fix", str(self.image), "--where", "top", "--dry-run", "--save", str(saved))
        self.assertEqual(code, 0, out)
        self.assertIn("long side of 1024 px", out)
        self.assertNotIn("own size", out)
        built = json.loads(saved.read_text())
        big = [n["inputs"] for n in built.values() if n["class_type"] == "ImageScale"]
        self.assertLessEqual(max(max(b["width"], b["height"]) for b in big), 1024)

    def test_png_without_a_workflow_asks_for_one(self):
        bare = self.dir / "bare.png"
        bare.write_bytes(tiny_png(64, 64, value=None))
        code, out = call("fix", str(bare), "--where", "top")
        self.assertEqual(code, 2)
        self.assertIn("add --workflow and that file's path to the same command", out)
        self.assertNotIn("WORKFLOW.json", out)

    def test_points_and_areas_can_be_combined(self):
        saved = self.dir / "fix.json"
        code, out = call("fix", str(self.image), "--at", "0.5,0.5", "--where", "top", "--dry-run", "--save", str(saved))
        self.assertEqual(code, 0, out)
        self.assertIn("repainting x 291-541, y 483-733", out)
        self.assertIn("repainting x 229-603, y 0-547", out)
        self.assertIn("denoise 0.4,", out)

    def test_missing_area_is_a_usage_error(self):
        code, out = call("fix", str(self.image))
        self.assertEqual(code, 2)
        self.assertIn("--where", out)


if __name__ == "__main__":
    unittest.main()
