# SPDX-License-Identifier: Apache-2.0
"""PNG decoding and model-file classification."""

from __future__ import annotations

import json
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "skills" / "comfyui" / "scripts"))
sys.path.insert(0, str(HERE))

from comfykit import models, png  # noqa: E402
from fake_comfy import tiny_png  # noqa: E402


def filtered_rgb_png(width: int, height: int) -> bytes:
    """RGB PNG whose rows use all five filter types, to exercise the decoder."""
    pixels = [[((x * 37 + y * 11) % 256, (x * 5) % 256, (y * 9) % 256) for x in range(width)] for y in range(height)]
    raw = bytearray()
    prev = bytearray(width * 3)
    for y, row in enumerate(pixels):
        line = bytearray(c for px in row for c in px)
        ftype = y % 5
        out = bytearray()
        for i, value in enumerate(line):
            left = line[i - 3] if i >= 3 else 0
            up = prev[i]
            ul = prev[i - 3] if i >= 3 else 0
            if ftype == 0:
                pred = 0
            elif ftype == 1:
                pred = left
            elif ftype == 2:
                pred = up
            elif ftype == 3:
                pred = (left + up) >> 1
            else:
                pred = png._paeth(left, up, ul)
            out.append((value - pred) & 0xFF)
        raw.append(ftype)
        raw.extend(out)
        prev = line

    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(raw))) + chunk(b"IEND", b"")), pixels


def fake_safetensors(path: Path, keys: list[str], meta: dict | None = None, truncate: bool = False) -> None:
    header = {}
    offset = 0
    for key in keys:
        header[key] = {"dtype": "F16", "shape": [2], "data_offsets": [offset, offset + 4]}
        offset += 4
    if meta:
        header["__metadata__"] = meta
    blob = json.dumps(header).encode()
    data = b"\x00" * (offset - (4 if truncate else 0))
    path.write_bytes(struct.pack("<Q", len(blob)) + blob + data)


class PNGTests(unittest.TestCase):
    def test_all_filters_decode_to_expected_gray(self):
        data, pixels = filtered_rgb_png(9, 10)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "f.png"
            path.write_bytes(data)
            width, height, rows = png.decode_gray(path)
        self.assertEqual((width, height), (9, 10))
        for y in range(height):
            for x in range(width):
                r, gg, b = pixels[y][x]
                self.assertEqual(rows[y][x], (r * 299 + gg * 587 + b * 114) // 1000)

    def test_colours_of_equal_brightness_are_not_flat(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "two.png"
            row = bytes([255, 0, 0] * 300 + [0, 130, 0] * 300)
            png.write_rgb(path, 600, 600, [row] * 600)
            self.assertIsNone(png.flat_color(path))

    def test_black_image_with_a_large_workflow_is_flat(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "black.png"
            path.write_bytes(tiny_png(1024, 1024, 0, text={"workflow": "x" * 30000}))
            self.assertGreater(path.stat().st_size / (1024 * 1024), 0.02)
            found = png.flat_color(path)
            self.assertIsNotNone(found)
            self.assertEqual(found["mean"], 0.0)

    def test_damaged_png_is_a_png_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "cut.png"
            path.write_bytes(tiny_png(1024, 1024, 0, text={"workflow": "x" * 30000})[:-40])
            with self.assertRaises(png.PNGError):
                png.flat_color(path)

            def chunk(kind: bytes, body: bytes) -> bytes:
                return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))

            short = Path(tmp) / "short.png"
            short.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 4, 4, 8, 2, 0, 0, 0))
                              + chunk(b"IDAT", zlib.compress(bytes(13))) + chunk(b"IEND", b""))
            with self.assertRaises(png.PNGError):
                png.flat_color(short)

    def test_a_png_cut_inside_its_header_is_a_png_error(self):
        whole = tiny_png(16, 16, 128)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "cut.png"
            for size in range(8, 40):
                path.write_bytes(whole[:size])
                self.assertEqual(png.dimensions(path), None if size < 24 else (16, 16), size)
                for read in (png.decode_rgb, png.sharpness):
                    with self.assertRaises(png.PNGError, msg=f"{read.__name__} on {size} bytes"):
                        read(path)
                try:
                    png.flat_color(path)
                except png.PNGError:
                    pass

    def test_a_png_without_pixels_is_a_png_error(self):
        def chunk(kind: bytes, body: bytes) -> bytes:
            return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "empty.png"
            path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 0, 4, 8, 2, 0, 0, 0))
                             + chunk(b"IDAT", zlib.compress(b"\x00" * 4)) + chunk(b"IEND", b""))
            self.assertIsNone(png.dimensions(path))
            self.assertIsNone(png.flat_color(path))
            for read in (png.decode_rgb, png.sharpness):
                with self.assertRaises(png.PNGError):
                    read(path)

    def test_flat_color_reports_brightness_weighted_by_colour(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "red.png"
            png.write_rgb(path, 64, 64, [bytes([255, 0, 0] * 64)] * 64)
            found = png.flat_color(path)
            self.assertIsNotNone(found)
            self.assertAlmostEqual(found["mean"], 76.245, places=3)

    def test_sharpness_and_blank_stats(self):
        with tempfile.TemporaryDirectory() as tmp:
            flat = Path(tmp) / "flat.png"
            flat.write_bytes(tiny_png(32, 32, 0))
            checker = Path(tmp) / "checker.png"
            checker.write_bytes(tiny_png(32, 32, None))
            self.assertEqual(png.sharpness(flat), 0.0)
            self.assertGreater(png.sharpness(checker), 1000)
            self.assertEqual(png.stats(flat)["std"], 0.0)

    def test_text_chunks(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "t.png"
            path.write_bytes(tiny_png(text={"prompt": "{}", "workflow": "{}"}))
            self.assertEqual(png.read_text_chunks(path), {"prompt": "{}", "workflow": "{}"})


class ModelFileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def kind(self, keys, **kw):
        path = self.dir / f"m{len(list(self.dir.iterdir()))}.safetensors"
        fake_safetensors(path, keys, **kw)
        return models.sniff(path)

    def test_kinds(self):
        self.assertEqual(self.kind(["lora_unet_down_blocks_0.lora_down.weight"]).kind, "lora")
        self.assertEqual(self.kind(["model.diffusion_model.input_blocks.0.weight", "first_stage_model.decoder.conv_in.weight"]).kind, "checkpoint")
        self.assertEqual(self.kind(["double_blocks.0.img_attn.qkv.weight"]).kind, "diffusion_model")
        self.assertEqual(self.kind(["decoder.conv_in.weight", "encoder.down.0.block.0.conv1.weight"]).kind, "vae")
        self.assertEqual(self.kind(["text_model.encoder.layers.0.mlp.fc1.weight"]).kind, "text_encoder")

    def test_lora_base_from_metadata_and_keys(self):
        info = self.kind(["lora_unet_x.lora_down.weight"], meta={"ss_base_model_version": "sdxl_base_v1-0"})
        self.assertEqual(info.base, "sdxl_base_v1-0")
        info = self.kind(["lora_unet_double_blocks_0.lora_down.weight"])
        self.assertIn("flux", info.base)

    def test_broken_pointer_gguf_pickle(self):
        self.assertEqual(self.kind(["double_blocks.0.w"], truncate=True).kind, "broken")
        pointer = self.dir / "p.safetensors"
        pointer.write_text("version https://git-lfs.github.com/spec/v1\noid sha256:abc\nsize 123\n")
        self.assertEqual(models.sniff(pointer).kind, "lfs-pointer")
        gguf = self.dir / "q.gguf"
        gguf.write_bytes(b"GGUF" + b"\x00" * 16)
        self.assertEqual(models.sniff(gguf).kind, "gguf")
        ckpt = self.dir / "old.ckpt"
        ckpt.write_bytes(b"\x80\x02")
        self.assertEqual(models.sniff(ckpt).kind, "pickle")
        junk = self.dir / "junk.safetensors"
        junk.write_bytes(b"\xff" * 16)
        self.assertEqual(models.sniff(junk).kind, "broken")

    def test_misplacement_message(self):
        info = self.kind(["lora_unet_x.lora_down.weight"])
        self.assertIn("models/loras/", models.misplacement(info, "checkpoints"))
        self.assertIsNone(models.misplacement(info, "loras"))
        unet = self.kind(["double_blocks.0.w"])
        self.assertIsNone(models.misplacement(unet, "unet"))

    def test_check_graph_combo_styles(self):
        info = {"A": {"input": {"required": {"ckpt_name": [["a.safetensors"], {}]}}},
                "B": {"input": {"optional": {"lora_name": ["COMBO", {"options": ["l.safetensors"]}]}}}}
        graph = {"1": {"class_type": "A", "inputs": {"ckpt_name": "x.safetensors"}},
                 "2": {"class_type": "B", "inputs": {"lora_name": "l.safetensors"}},
                 "3": {"class_type": "Missing", "inputs": {}}}
        missing, bad = models.check_graph(graph, info)
        self.assertEqual(missing, ["Missing"])
        self.assertEqual([(b["node"], b["input"]) for b in bad], [("1", "ckpt_name")])
        self.assertEqual(models.loader_options(info), {"ckpt_name": ["a.safetensors"], "lora_name": ["l.safetensors"]})
        info["Detector"] = {"input": {"required": {"class_name": [["person", "dog"]], "model_name": [["yolo.pt"]]}}}
        info["KSampler"] = {"input": {"required": {"sampler_name": [["euler", "dpmpp_2m"]]}}}
        self.assertEqual(sorted(models.loader_options(info)), ["ckpt_name", "lora_name", "model_name"])


class ClosestNameTests(unittest.TestCase):
    OPTIONS = ["sd_xl_base_1.0.safetensors", "dreamshaper_8.safetensors", "juggernautXL_v9.safetensors",
               "anima-base-v1.0.safetensors", "noobaiXLNAIXL_vPred10Version.safetensors",
               "SD15/v1-5-pruned-emaonly.safetensors"]

    def test_same_file_written_differently_is_suggested(self):
        self.assertEqual(models.closest(self.OPTIONS, "dreamshaper8.safetensors")[0], "dreamshaper_8.safetensors")
        self.assertEqual(models.closest(self.OPTIONS, "sd_xl_base.safetensors")[0], "sd_xl_base_1.0.safetensors")
        self.assertEqual(models.closest(self.OPTIONS, "checkpoints\\sd_xl_base_1.0.safetensors")[0],
                         "sd_xl_base_1.0.safetensors")
        self.assertEqual(models.closest(self.OPTIONS, "v1-5-pruned.safetensors"), ["SD15/v1-5-pruned-emaonly.safetensors"])

    def test_other_models_are_not_suggested(self):
        for wanted in ("v6.safetensors", "anima-aesthetic-v1.1.safetensors", "NoobAI-XL-v1.1.safetensors",
                       "sd3.5_large.safetensors", "flux1-dev.safetensors", "Illustrious-XL-v2.0.safetensors"):
            self.assertEqual(models.closest(self.OPTIONS, wanted), [], wanted)

    def test_values_that_are_not_files_get_no_guess(self):
        self.assertEqual(models.closest(["euler", "euler_ancestral"], "euler_a"), [])

    def test_known_download_page(self):
        rows = models.known_downloads("models/checkpoints/SD_XL_BASE_1.0.safetensors")
        self.assertEqual(rows[0]["folder"], "checkpoints")
        self.assertTrue(rows[0]["page"].startswith("https://huggingface.co/stabilityai/"))
        self.assertEqual(models.known_downloads("my_own_merge.safetensors"), [])


if __name__ == "__main__":
    unittest.main()
