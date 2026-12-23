# SPDX-License-Identifier: Apache-2.0
"""The lookup tables the CLI reads: shape, sources, and that each error pattern hits its own samples."""

from __future__ import annotations

import json
import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent / "skills" / "comfyui"
sys.path.insert(0, str(SKILL / "scripts"))

from comfykit import explain, models, presets  # noqa: E402

SAMPLES = json.loads((HERE / "fixtures" / "error_samples.json").read_text(encoding="utf-8"))


class ErrorTableTests(unittest.TestCase):
    def setUp(self):
        self.entries = json.loads((SKILL / "data" / "errors.json").read_text(encoding="utf-8"))["errors"]

    def test_shape(self):
        ids = [e["id"] for e in self.entries]
        self.assertEqual(len(ids), len(set(ids)), "duplicate ids")
        for e in self.entries:
            with self.subTest(e["id"]):
                for key in ("match", "title", "cause", "fix", "sources"):
                    self.assertTrue(e.get(key), f"{e['id']} lacks {key}")
                for pattern in e["match"]:
                    re.compile(pattern, re.IGNORECASE)
                for url in e["sources"]:
                    self.assertTrue(url.startswith("https://"), url)

    def test_each_sample_hits_its_entry_first(self):
        ids = {e["id"] for e in self.entries}
        for entry_id, texts in SAMPLES["samples"].items():
            self.assertIn(entry_id, ids)
            for text in texts if isinstance(texts, list) else [texts]:
                with self.subTest(entry_id, text=text[:60]):
                    hits = explain.match(text, limit=1)
                    self.assertTrue(hits, "no entry matched")
                    self.assertEqual(hits[0].entry["id"], entry_id)

    def test_ordinary_log_lines_match_nothing(self):
        for line in SAMPLES["ordinary_lines"]:
            with self.subTest(line=line[:60]):
                self.assertEqual(explain.match(line), [])

    def test_every_entry_has_a_sample(self):
        missing = {e["id"] for e in self.entries} - set(SAMPLES["samples"])
        self.assertEqual(missing, set())


class PresetTableTests(unittest.TestCase):
    def test_shape_and_sources(self):
        for fid, fam in presets.families().items():
            with self.subTest(fid):
                self.assertTrue(fam.get("name"))
                self.assertTrue(fam.get("match"))
                self.assertTrue(fam.get("settings"))
                self.assertTrue(fam.get("sources"), "every family needs a source")
                for src in fam["sources"]:
                    self.assertIn(src.get("kind"), ("official", "measured", "community"))
                    self.assertTrue(src.get("url", "").startswith("https://"))


class PresetGuessTests(unittest.TestCase):
    def test_official_file_names_find_their_family(self):
        cases = {
            "sd_xl_base_1.0.safetensors": "sdxl",
            "qwen_image_fp8_e4m3fn.safetensors": "qwen-image",
            "qwen_image_edit_2509_fp8_e4m3fn.safetensors": "qwen-image-edit-2509",
            "flux1-dev-kontext_fp8_scaled.safetensors": "flux1-kontext-dev",
            "z_image_turbo_bf16.safetensors": "z-image-turbo",
            "NoobAI-XL-Vpred-v1.0.safetensors": "noobai-vpred",
            "noobaiXLNAIXL_vPred10Version.safetensors": "noobai-vpred",
            "noobaiXLNAIXL_epsilonPred11Version.safetensors": "noobai-eps",
            "anima-turbo-v1.2.safetensors": "anima-turbo",
            "moss_base_turbo_v1.1_int8_convrot.safetensors": "moss-image-turbo",
        }
        for name, family in cases.items():
            with self.subTest(name):
                self.assertEqual(presets.guess(name)[0], family)

    def test_unrelated_names_find_nothing(self):
        for name in ("mymodel_v15.safetensors", "lensflare_lora.safetensors", "my_merge.safetensors"):
            self.assertEqual(presets.guess(name), [], name)


class DownloadTableTests(unittest.TestCase):
    def test_shape(self):
        rows = json.loads(models.KNOWN_FILES.read_text(encoding="utf-8"))["files"]
        self.assertGreater(len(rows), 20)
        folders = {"checkpoints", "diffusion_models", "unet", "text_encoders", "clip", "vae", "loras", "clip_vision",
                   "controlnet", "upscale_models", "latent_upscale_models", "model_patches", "audio_encoders"}
        for row in rows:
            with self.subTest(row["file"]):
                self.assertIn(row["folder"], folders)
                self.assertTrue(row["page"].startswith("https://huggingface.co/"))
                self.assertTrue(row["page"].endswith("/" + row["file"]))
                self.assertGreater(row["size_gb"], 0)
                self.assertTrue(row["models"])


if __name__ == "__main__":
    unittest.main()
