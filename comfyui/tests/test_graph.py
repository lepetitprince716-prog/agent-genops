# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "skills" / "comfyui" / "scripts"))
sys.path.insert(0, str(HERE))

from comfykit import graph as g, runner  # noqa: E402
from fake_comfy import tiny_png  # noqa: E402


def sdxl():
    return g.normalise({
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": "sd_xl_base_1.0.safetensors"}},
        "3": {"class_type": "EmptyLatentImage", "inputs": {"width": 1024, "height": 1024, "batch_size": 1}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"text": "neg", "clip": ["1", 1]}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"text": "pos", "clip": ["1", 1]}},
        "6": {"class_type": "KSampler", "inputs": {"seed": 0, "steps": 25, "cfg": 7.0, "sampler_name": "dpmpp_2m",
                                                   "scheduler": "karras", "denoise": 1.0, "model": ["1", 0],
                                                   "positive": ["5", 0], "negative": ["4", 0], "latent_image": ["3", 0]}},
        "2": {"class_type": "VAEDecode", "inputs": {"samples": ["6", 0], "vae": ["1", 2]}},
        "7": {"class_type": "SaveImage", "inputs": {"filename_prefix": "x", "images": ["2", 0]}},
    })


def flux():
    return g.normalise({
        "10": {"class_type": "UNETLoader", "inputs": {"unet_name": "flux1-dev-fp8.safetensors", "weight_dtype": "default"}},
        "11": {"class_type": "DualCLIPLoader", "inputs": {"clip_name1": "t5", "clip_name2": "l", "type": "flux"}},
        "12": {"class_type": "CLIPTextEncode", "inputs": {"text": "a cat", "clip": ["11", 0]}},
        "13": {"class_type": "FluxGuidance", "inputs": {"guidance": 3.5, "conditioning": ["12", 0]}},
        "14": {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["12", 0]}},
        "15": {"class_type": "CFGGuider", "inputs": {"model": ["10", 0], "positive": ["13", 0], "negative": ["14", 0], "cfg": 1.0}},
        "16": {"class_type": "RandomNoise", "inputs": {"noise_seed": 42}},
        "17": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler"}},
        "18": {"class_type": "BasicScheduler", "inputs": {"model": ["10", 0], "scheduler": "simple", "steps": 20, "denoise": 1.0}},
        "19": {"class_type": "EmptySD3LatentImage", "inputs": {"width": 1024, "height": 1024, "batch_size": 1}},
        "20": {"class_type": "SamplerCustomAdvanced", "inputs": {"noise": ["16", 0], "guider": ["15", 0], "sampler": ["17", 0],
                                                                 "sigmas": ["18", 0], "latent_image": ["19", 0]}},
        "21": {"class_type": "VAEDecode", "inputs": {"samples": ["20", 0], "vae": ["22", 0]}},
        "22": {"class_type": "VAELoader", "inputs": {"vae_name": "ae.safetensors"}},
        "23": {"class_type": "SaveImage", "inputs": {"filename_prefix": "f", "images": ["21", 0]}},
    })


def hires():
    graph = sdxl()
    graph["8"] = {"class_type": "LatentUpscaleBy", "inputs": {"samples": ["6", 0], "upscale_method": "nearest-exact", "scale_by": 1.5}}
    graph["9"] = {"class_type": "KSampler", "inputs": {"seed": 5, "steps": 12, "cfg": 7.0, "sampler_name": "euler",
                                                      "scheduler": "normal", "denoise": 0.4, "model": ["1", 0],
                                                      "positive": ["5", 0], "negative": ["4", 0], "latent_image": ["8", 0]}}
    graph["2"]["inputs"]["samples"] = ["9", 0]
    return graph


class RoleTests(unittest.TestCase):
    def test_sdxl_roles_and_patch(self):
        res = g.apply(sdxl(), g.Patch(prompt="P", negative="N", seed=7, steps=30, cfg=5.5, width=832, height=1216, batch=2))
        out = res.graph
        self.assertEqual(out["5"]["inputs"]["text"], "P")
        self.assertEqual(out["4"]["inputs"]["text"], "N")
        self.assertEqual(out["6"]["inputs"]["seed"], 7)
        self.assertEqual(out["6"]["inputs"]["steps"], 30)
        self.assertEqual(out["6"]["inputs"]["cfg"], 5.5)
        self.assertEqual((out["3"]["inputs"]["width"], out["3"]["inputs"]["height"], out["3"]["inputs"]["batch_size"]), (832, 1216, 2))
        self.assertEqual(res.warnings, [])

    def test_patch_does_not_mutate_input(self):
        base = sdxl()
        g.apply(base, g.Patch(prompt="changed"))
        self.assertEqual(base["5"]["inputs"]["text"], "pos")

    def test_flux_custom_sampler_chain(self):
        res = g.apply(flux(), g.Patch(prompt="a dog", negative="ugly", seed=9, steps=28, cfg=1.0))
        out = res.graph
        self.assertEqual(out["12"]["inputs"]["text"], "a dog")
        self.assertEqual(out["16"]["inputs"]["noise_seed"], 9)
        self.assertEqual(out["18"]["inputs"]["steps"], 28)
        self.assertTrue(any("zeroes the negative" in w for w in res.warnings))
        self.assertNotEqual(out["12"]["inputs"]["text"], "ugly")

    def test_two_pass_targets_first_pass(self):
        graph = hires()
        self.assertEqual(g.main_sampler(graph), "6")
        out = g.apply(graph, g.Patch(steps=40, width=896, height=1152)).graph
        self.assertEqual(out["6"]["inputs"]["steps"], 40)
        self.assertEqual(out["9"]["inputs"]["steps"], 12)
        self.assertEqual(out["3"]["inputs"]["width"], 896)
        warnings = g.apply(graph, g.Patch(steps=40)).warnings
        self.assertTrue(any("#9" in w for w in warnings), warnings)
        self.assertFalse(g.apply(graph, g.Patch(seed=3)).warnings)

    def test_prompt_through_string_node(self):
        graph = sdxl()
        graph["30"] = {"class_type": "PrimitiveStringMultiline", "inputs": {"value": "from primitive"}}
        graph["5"]["inputs"]["text"] = ["30", 0]
        out = g.apply(graph, g.Patch(prompt="new")).graph
        self.assertEqual(out["30"]["inputs"]["value"], "new")
        self.assertEqual(out["5"]["inputs"]["text"], ["30", 0])

    def test_controlnet_keeps_positive_and_negative_apart(self):
        graph = sdxl()
        graph["40"] = {"class_type": "ControlNetApplyAdvanced", "inputs": {"positive": ["5", 0], "negative": ["4", 0],
                                                                          "control_net": ["41", 0], "image": ["42", 0], "strength": 1.0}}
        graph["6"]["inputs"]["positive"] = ["40", 0]
        graph["6"]["inputs"]["negative"] = ["40", 1]
        out = g.apply(graph, g.Patch(prompt="P", negative="N")).graph
        self.assertEqual(out["5"]["inputs"]["text"], "P")
        self.assertEqual(out["4"]["inputs"]["text"], "N")

    def test_set_and_errors(self):
        out = g.apply(sdxl(), g.Patch(sets=[g.parse_set("1.ckpt_name=other.safetensors"), g.parse_set("6.cfg=4.5")])).graph
        self.assertEqual(out["1"]["inputs"]["ckpt_name"], "other.safetensors")
        self.assertEqual(out["6"]["inputs"]["cfg"], 4.5)
        with self.assertRaises(g.GraphError):
            g.apply(sdxl(), g.Patch(sets=[("99", "x", 1)]))
        with self.assertRaises(g.GraphError):
            g.parse_set("no-equals")

    def test_img2img_size_warning(self):
        graph = sdxl()
        graph["3"] = {"class_type": "VAEEncode", "inputs": {"pixels": ["50", 0], "vae": ["1", 2]}}
        res = g.apply(graph, g.Patch(width=512, height=512))
        self.assertTrue(any("empty latent" in w for w in res.warnings))


class LoadTests(unittest.TestCase):
    def test_ui_format_is_refused_with_export_hint(self):
        with self.assertRaises(g.GraphError) as ctx:
            g.normalise({"nodes": [], "links": [], "version": 0.4})
        self.assertIn("Export (API)", str(ctx.exception))

    def test_a_node_whose_inputs_are_not_an_object_is_refused(self):
        for inputs in (None, [1, 2], "x"):
            with self.assertRaises(g.GraphError) as ctx:
                g.normalise({"1": {"class_type": "SaveImage", "inputs": inputs}}, "wf.json")
            self.assertIn("node '1'", str(ctx.exception))

    def test_prompt_wrapper_and_png(self):
        api = {"1": {"class_type": "SaveImage", "inputs": {}}}
        self.assertEqual(list(g.normalise({"prompt": api})), ["1"])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "x.png"
            path.write_bytes(tiny_png(text={"prompt": json.dumps(api)}))
            self.assertEqual(g.load(path)["1"]["class_type"], "SaveImage")
            bare = Path(tmp) / "bare.png"
            bare.write_bytes(tiny_png())
            with self.assertRaises(g.GraphError):
                g.load(bare)

    def test_describe(self):
        info = g.describe(flux())
        self.assertEqual(info["negative_state"], "zeroed")
        self.assertEqual(info["size"], [1024, 1024])
        self.assertEqual(info["settings"]["noise_seed"], 42)

    def test_negative_at_cfg_1_warns(self):
        result = g.apply(sdxl(), g.Patch(negative="blurry", cfg=1.0))
        self.assertEqual(result.graph["4"]["inputs"]["text"], "blurry")
        self.assertTrue(any("cfg 1" in w for w in result.warnings), result.warnings)
        self.assertFalse(g.apply(sdxl(), g.Patch(negative="blurry")).warnings)

    def test_webui_sampler_names(self):
        self.assertEqual(g.sampler_names("DPM++ 2M Karras"), ("dpmpp_2m", "karras"))
        self.assertEqual(g.sampler_names("DPM++ 2M SDE Karras"), ("dpmpp_2m_sde", "karras"))
        self.assertEqual(g.sampler_names("Euler a"), ("euler_ancestral", None))
        self.assertEqual(g.sampler_names("euler_a"), ("euler_ancestral", None))
        self.assertEqual(g.sampler_names("dpmpp_2m_sde_gpu"), ("dpmpp_2m_sde_gpu", None))
        self.assertEqual(g.sampler_names("uni_pc_bh2"), ("uni_pc_bh2", None))
        self.assertEqual(g.sampler_names("karras"), ("karras", None))

    def test_webui_sampler_sets_scheduler_unless_one_is_given(self):
        graph = sdxl()
        graph["6"]["inputs"].update(sampler_name="euler", scheduler="normal")
        done = g.apply(graph, g.Patch(sampler_name="DPM++ 2M Karras")).graph
        self.assertEqual((done["6"]["inputs"]["sampler_name"], done["6"]["inputs"]["scheduler"]), ("dpmpp_2m", "karras"))
        done = g.apply(graph, g.Patch(sampler_name="DPM++ 2M Karras", scheduler="simple")).graph
        self.assertEqual(done["6"]["inputs"]["scheduler"], "simple")


class SeedTests(unittest.TestCase):
    def linked(self, **source):
        graph = sdxl()
        graph["9"] = {"class_type": "PrimitiveInt", "inputs": source or {"value": 5}}
        graph["6"]["inputs"]["seed"] = ["9", 0]
        return graph

    def test_a_linked_seed_counts_when_a_constant_feeds_only_seeds(self):
        self.assertEqual(g.seed_inputs(self.linked(), ["6"]), [("9", "value")])
        self.assertEqual(g.seed_inputs(self.linked(seed=7), ["6"]), [("9", "seed")])
        two_samplers = self.linked()
        two_samplers["10"] = {"class_type": "KSamplerAdvanced", "inputs": {"noise_seed": ["9", 0]}}
        self.assertEqual(g.seed_inputs(two_samplers, ["6"]), [("9", "value")])

    def test_a_linked_seed_does_not_count_when_changing_it_would_change_something_else(self):
        shared = self.linked()
        shared["3"]["inputs"]["width"] = ["9", 0]
        self.assertEqual(g.seed_inputs(shared, ["6"]), [])
        self.assertEqual(g.seed_inputs(self.linked(value=3, a=["1", 0]), ["6"]), [])
        self.assertEqual(g.seed_inputs(self.linked(value=True), ["6"]), [])
        self.assertEqual(g.seed_inputs(self.linked(seed=7, value=3), ["6"]), [])
        by_number = self.linked()
        by_number["3"]["inputs"]["width"] = [9, 0]
        self.assertEqual(g.seed_inputs(by_number, ["6"]), [])

    def test_a_seed_that_cannot_be_set_says_why(self):
        shared = self.linked()
        shared["3"]["inputs"]["width"] = ["9", 0]
        kept = g.linked_seed_source(shared, ["6"])
        self.assertEqual((kept.node, kept.name, kept.source, kept.why, kept.start),
                         ("6", "seed", "9", "which also sets width on node 3", 5))
        self.assertEqual(g.linked_seed_source(self.linked(value=3, a=["1", 0]), ["6"]).why, "which is fed by node 1")
        for value, start in ((True, 1), ("7", 7), (7.0, 7)):
            kept = g.linked_seed_source(self.linked(value=value), ["6"])
            self.assertEqual((kept.why, kept.start), (f"where value is {value!r}, not an integer", start))
        self.assertEqual(g.linked_seed_source(self.linked(other=3), ["6"]).why,
                         "which holds no whole number in seed, noise_seed, value, int")
        for value, start in (("7", 7), (7.0, 7), (None, 1), ("-3", 1), ("\u00b2", 1)):
            graph = sdxl()
            graph["6"]["inputs"]["seed"] = value
            kept = g.linked_seed_source(graph, ["6"])
            self.assertEqual((kept.node, kept.source, kept.why, kept.start),
                             ("6", "6", f"where it is {value!r}, not an integer", start))
        several = g.linked_seed_source(self.linked(seed=7, value=3), ["6"])
        self.assertEqual((several.why, several.start), ("which holds more than one number (seed, value)", 1))
        self.assertIsNone(g.linked_seed_source(self.linked(), ["6"]))

    def test_a_batch_counts_up_from_the_sampler_seed_when_two_nodes_hold_one(self):
        graph = sdxl()
        graph["9"] = {"class_type": "RandomNoise", "inputs": {"noise_seed": 9}}
        graph["6"]["inputs"]["noise"] = ["9", 0]
        self.assertEqual(runner.seeds_for(graph, None, 2), [0, 1])


if __name__ == "__main__":
    unittest.main()
