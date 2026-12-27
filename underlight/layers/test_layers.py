from __future__ import annotations

import io
import os
import random
import struct
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image, ImageCms

from underlight.layers import Document, Group, Layer, PsdError, flatten, read_psd, write_psd
from underlight.layers import packbits
from underlight.layers.blend import PSD_KEYS

try:
    from psd_tools import PSDImage
except ImportError:
    PSDImage = None


def plain(height, width, color, alpha=255):
    pixels = np.empty((height, width, 4), np.uint8)
    pixels[...] = (*color, alpha)
    return pixels


def noise(height, width, seed=0, opaque=False):
    pixels = np.random.default_rng(seed).integers(0, 256, (height, width, 4), np.uint8)
    pixels[0, 0, 3] = pixels[-1, -1, 3] = 255
    if opaque:
        pixels[..., 3] = 255
    return pixels


def reference_unpack(data):
    out, cursor = bytearray(), 0
    while cursor < len(data):
        head = data[cursor]
        cursor += 1
        if head < 128:
            out += data[cursor : cursor + head + 1]
            cursor += head + 1
        elif head > 128:
            out += data[cursor : cursor + 1] * (257 - head)
            cursor += 1
    return bytes(out)


def reference_pack(row):
    return b"".join(
        bytes([len(row[i : i + 128]) - 1]) + row[i : i + 128] for i in range(0, len(row), 128)
    )


def raster_channels(pixels, method):
    height = pixels.shape[0]
    channels = []
    for index in (3, 0, 1, 2):
        plane = pixels[..., index]
        if method == 0:
            channels.append(b"\0\0" + plane.tobytes())
        else:
            rows = [reference_pack(row.tobytes()) for row in plane]
            counts = struct.pack(f">{height}H", *map(len, rows))
            channels.append(struct.pack(">H", method) + counts + b"".join(rows))
    return list(zip((-1, 0, 1, 2), channels))


def block(key, data):
    return b"8BIM" + key + struct.pack(">I", len(data)) + data


def record(name, rect, channels, blocks=b"", key=b"norm", clip=0, flags=8, mask=b"", opacity=255):
    legacy = bytes([len(name)]) + name
    legacy += bytes(-len(legacy) % 4)
    extra = struct.pack(">I", len(mask)) + mask + bytes(4) + legacy + blocks
    head = struct.pack(">4iH", *rect, len(channels))
    head += b"".join(struct.pack(">hI", number, len(data)) for number, data in channels)
    head += b"8BIM" + key + struct.pack(">4BI", opacity, clip, flags, 0, len(extra))
    return head + extra, b"".join(data for _, data in channels)


def psd(records, size=(4, 3), depth=8, mode=3, version=1, info_key=None):
    width, height = size
    info = struct.pack(">h", len(records)) + b"".join(r for r, _ in records)
    info += b"".join(c for _, c in records)
    info += bytes(-len(info) % 4)
    if info_key:
        section = bytes(8) + block(info_key, info)
    else:
        section = struct.pack(">I", len(info)) + info + bytes(4)
    head = struct.pack(">4sH6xHIIHH", b"8BPS", version, 3, height, width, depth, mode)
    merged = b"\0\0" + bytes(3 * width * height * depth // 8)
    return head + bytes(8) + struct.pack(">I", len(section)) + section + merged


class Folder(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.folder = Path(holder.name)
        self.path = self.folder / "图.psd"

    def load(self, data):
        self.path.write_bytes(data)
        return read_psd(self.path)

    def round_trip(self, layers, size, **options):
        write_psd(self.path, size, layers, **options)
        return read_psd(self.path)


class PackBits(unittest.TestCase):
    def rows(self):
        rng = np.random.default_rng(3)
        for width in (1, 2, 3, 127, 128, 129, 130, 257, 1001):
            yield np.zeros((5, width), np.uint8)
            yield rng.integers(0, 256, (7, width), np.uint8)
            yield rng.integers(0, 2, (90, width), np.uint8)
            yield np.repeat(rng.integers(0, 9, (60, width)), 3, axis=1)[:, :width].astype(np.uint8)

    def test_encoder_against_plain_decoder(self):
        for plane in self.rows():
            counts, data = packbits.encode(plane)
            self.assertEqual(counts.sum(), len(data))
            start = 0
            for row, count in zip(plane, counts):
                self.assertEqual(reference_unpack(data[start : start + count]), row.tobytes())
                start += count

    def test_decoder(self):
        for plane in self.rows():
            counts, data = packbits.encode(plane)
            packed = np.frombuffer(data, np.uint8)
            np.testing.assert_array_equal(packbits.decode(packed, counts, plane.shape[1]), plane)

    def test_decoder_skips_padding_bytes(self):
        row = b"\x80\x01\x05\x06\x80\xfe\x09\x80"
        for height in (3, 80):
            packed = np.frombuffer(row * height, np.uint8)
            result = packbits.decode(packed, np.full(height, len(row)), 5)
            self.assertTrue((result == [5, 6, 9, 9, 9]).all())

    def test_flat_rows_become_small(self):
        counts, _ = packbits.encode(np.full((2, 1280), 7, np.uint8))
        self.assertEqual(counts.tolist(), [20, 20])

    def test_bad_rows_are_refused(self):
        for row in (b"\x05\x01", b"\xfe\x01\x00\x01", b"\xf0\x01", b"\x00\x01"):
            for height in (1, 80):
                packed = np.frombuffer(row * height, np.uint8)
                with self.assertRaises(packbits.PackBitsError):
                    packbits.decode(packed, np.full(height, len(row)), 3)


class FileBytes(Folder):
    def test_header_and_sections(self):
        write_psd(self.path, (5, 3), [Layer("线稿", plain(3, 5, (1, 2, 3)))], dpi=350)
        data = self.path.read_bytes()
        self.assertEqual(
            data[:26], b"8BPS\0\1" + bytes(6) + struct.pack(">HIIHH", 3, 3, 5, 8, 3)
        )
        self.assertEqual(data[26:30], bytes(4))
        resources = int.from_bytes(data[30:34], "big")
        found, cursor = {}, 34
        while cursor < 34 + resources:
            self.assertEqual(data[cursor : cursor + 4], b"8BIM")
            number, name, size = struct.unpack(">HHI", data[cursor + 4 : cursor + 12])
            self.assertEqual(name, 0)
            found[number] = data[cursor + 12 : cursor + 12 + size]
            cursor += 12 + size + size % 2
        self.assertEqual(cursor, 34 + resources)
        self.assertEqual(found[1005], struct.pack(">IHHIHH", 350 << 16, 1, 1, 350 << 16, 1, 1))
        profile = ImageCms.ImageCmsProfile(io.BytesIO(found[1039]))
        self.assertIn("sRGB", ImageCms.getProfileDescription(profile))

        total, info, count = struct.unpack(">IIh", data[cursor : cursor + 10])
        self.assertEqual((info % 2, count), (0, 1))
        self.assertEqual(struct.unpack(">4iH", data[cursor + 10 : cursor + 28]), (0, 0, 3, 5, 4))
        layer = data[cursor + 10 : cursor + 8 + info]
        self.assertIn(b"\x07Layer 1", layer)
        self.assertIn(b"8BIMluni\0\0\0\x08\0\0\0\x02" + "线稿".encode("utf-16-be"), layer)
        merged = data[cursor + 4 + total :]
        self.assertEqual(merged[:2], b"\0\1")
        self.assertEqual(struct.unpack(">9H", merged[2:20]), (2,) * 9)
        self.assertEqual(merged[20:], b"\xfc\1" * 3 + b"\xfc\2" * 3 + b"\xfc\3" * 3)

    def test_hidden_flag_clipping_and_group_order(self):
        base = Layer("base", plain(2, 2, (9, 9, 9)))
        top = Layer("top", plain(2, 2, (9, 9, 9)), visible=False, clipped=True, blend="multiply")
        write_psd(self.path, (2, 2), [Group("g", [base, top], open=False)])
        data = self.path.read_bytes()
        marks = [data.index(name) for name in (b"\x0e</Layer group>", b"\4base", b"\3top", b"\1g\0")]
        self.assertEqual(marks, sorted(marks))
        self.assertIn(b"8BIMmul \xff\x01\x0a\0", data)
        self.assertIn(b"8BIMpass\xff\x00\x18\0", data)
        self.assertIn(b"8BIMlsct\0\0\0\x04\0\0\0\x03", data)
        self.assertIn(b"8BIMlsct\0\0\0\x0c\0\0\0\x028BIMpass", data)

    def test_transparent_picture_is_stored_over_white(self):
        write_psd(self.path, (1, 1), [Layer("a", plain(1, 1, (0, 100, 255), 51))])
        data = self.path.read_bytes()
        self.assertEqual(struct.unpack(">H", data[12:14]), (4,))
        self.assertTrue(data.endswith(bytes([0, 204, 0, 224, 0, 255, 0, 51])))
        self.assertIn(b"\xff\xff" + struct.pack(">4i", 0, 0, 1, 1), data)

    def test_pillow_reads_the_merged_picture(self):
        layers = [
            Layer("a", noise(33, 47, opaque=True)),
            Layer("b", noise(20, 21, 1), x=5, y=6, blend="screen", opacity=0.6),
        ]
        write_psd(self.path, (47, 33), layers, dpi=144)
        with Image.open(self.path) as picture:
            self.assertEqual((picture.format, picture.size), ("PSD", (47, 33)))
            merged = np.asarray(picture.convert("RGB"))
            self.assertIn("sRGB", _profile_name(picture.info["icc_profile"]))
        expected = np.rint(flatten(layers, (47, 33))[..., :3] * 255)
        np.testing.assert_array_equal(merged, expected)


def _profile_name(data):
    return ImageCms.getProfileDescription(ImageCms.ImageCmsProfile(io.BytesIO(data)))


class RoundTrip(Folder):
    def test_everything_survives(self):
        layers = [
            Layer("平涂", noise(37, 41, 1), x=3, y=-4),
            Group(
                "上色 グループ",
                [
                    Layer("阴影", noise(9, 11, 2), blend="multiply", opacity=0.4),
                    Layer("高光", noise(5, 5, 3), blend="add", clipped=True, visible=False),
                    Group("内", [Layer("x" * 255, noise(3, 3, 4), locked=True)], open=False),
                ],
                opacity=0.8,
                visible=False,
            ),
            Layer("🦊 emoji", noise(130, 7, 5), x=60, y=20),
        ]
        document = self.round_trip(layers, (51, 47), dpi=72.5)
        self.assertEqual((document.size, document.dpi), ((51, 47), 72.5))
        self.assertEqual((document.skipped, document.notes), ((), ()))
        self.compare(document.layers, layers)

    def compare(self, found, expected):
        self.assertEqual(len(found), len(expected))
        for a, b in zip(found, expected):
            self.assertIs(type(a), type(b))
            fields = ["name", "visible", "blend", "clipped"]
            fields += ["open"] if isinstance(a, Group) else ["locked", "x", "y"]
            for name in fields:
                self.assertEqual(getattr(a, name), getattr(b, name), name)
            self.assertAlmostEqual(a.opacity, b.opacity, delta=0.5 / 255)
            if isinstance(a, Group):
                self.compare(a.children, b.children)
            else:
                np.testing.assert_array_equal(a.pixels, b.pixels * (b.pixels[..., 3:] > 0), "all but the colours of clear places")

    def test_every_blend_mode_survives(self):
        layers = [Layer(mode, noise(2, 3), blend=mode) for mode in PSD_KEYS]
        document = self.round_trip(layers, (3, 2))
        self.assertEqual([layer.blend for layer in document.layers], list(PSD_KEYS))

    def test_bounds_are_trimmed_to_visible_pixels(self):
        pixels = np.zeros((40, 31, 4), np.uint8)
        pixels[7:20, 5:18] = noise(13, 13, opaque=True)
        layer = self.round_trip([Layer("a", pixels, x=2, y=1)], (31, 40)).layers[0]
        self.assertEqual((layer.x, layer.y, layer.pixels.shape), (7, 8, (13, 13, 4)))
        np.testing.assert_array_equal(layer.pixels, pixels[7:20, 5:18])

    def test_no_colours_stay_under_clear_places(self):
        pixels = noise(12, 12, opaque=True)
        pixels[2:9, 2:9, 3] = 0
        before = pixels.copy()
        layer = self.round_trip([Layer("a", pixels)], (12, 12)).layers[0]
        self.assertFalse(layer.pixels[2:9, 2:9].any(), "what was only made transparent could be shown again")
        np.testing.assert_array_equal(layer.pixels[9:], before[9:])
        np.testing.assert_array_equal(pixels, before)

    def test_empty_layers_groups_and_documents(self):
        layers = [Layer("透明", np.zeros((4, 4, 4), np.float32)), Group("空", [])]
        document = self.round_trip(layers, (4, 4))
        self.assertEqual([node.name for node in document.layers], ["透明", "空"])
        self.assertEqual(document.layers[0].pixels.size, 0)
        document = self.round_trip([], (4, 4))
        self.assertEqual(document.layers[0].name, "Background")

    def test_float_pixels_keep_every_8_bit_level(self):
        pixels = np.repeat(np.arange(256, dtype=np.uint8), 4).reshape(16, 16, 4).copy()
        pixels[0, 0, 3] = 1
        layer = Layer("a", pixels.astype(np.float32) / 255)
        np.testing.assert_array_equal(layer.pixels, pixels)

    def test_custom_profile(self):
        icc = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
        self.assertEqual(self.round_trip([], (2, 2), icc=icc).icc, icc)
        lab = ImageCms.ImageCmsProfile(ImageCms.createProfile("LAB")).tobytes()
        for bad in (b"no profile", lab):
            with self.assertRaises(ValueError):
                write_psd(self.path, (2, 2), [], icc=bad)

    def test_very_wide_picture(self):
        pixels = noise(2, 30000, opaque=True)
        document = self.round_trip([Layer("wide", pixels)], (30000, 2))
        np.testing.assert_array_equal(document.layers[0].pixels, pixels)


class Refusals(Folder):
    def test_clear_errors(self):
        good = plain(2, 2, (0, 0, 0))
        nested = Group("1", [Group("2", [Group("3", [])])])
        for wrong in (
            lambda: write_psd(self.path, (30001, 5), []),
            lambda: write_psd(self.path, (0, 5), []),
            lambda: write_psd(self.path, (5, 5), [nested]),
            lambda: write_psd(self.path, (5, 5), [], dpi=0),
            lambda: write_psd(self.path, (5, 5), [Layer("a", good, clipped=True)]),
            lambda: Group("g", [Layer("a", good, clipped=True)]),
            lambda: Layer("a", good[..., :3]),
            lambda: Layer("a", good, blend="glow"),
            lambda: Layer("a", good, opacity=1.2),
            lambda: Layer("a", good, opacity=float("nan")),
            lambda: Layer("a", good, x=0.5),
            lambda: Layer("a\0b", good),
            lambda: Layer("\ud800", good),
            lambda: Layer("x" * 256, good),
            lambda: Layer("a", plain(2, 2, (9, 9, 9)).astype(np.float32)),
            lambda: Layer("a", np.full((2, 2, 4), np.nan, np.float32)),
        ):
            with self.subTest(), self.assertRaises(ValueError):
                wrong()
        self.assertFalse(self.path.exists())

    def test_interrupted_write_keeps_the_old_file(self):
        self.path.write_bytes(b"old")
        for target in ("os.replace", "os.fsync"):
            with mock.patch(target, side_effect=OSError("disk")), self.assertRaises(OSError):
                write_psd(self.path, (2, 2), [])
            self.assertEqual(self.path.read_bytes(), b"old")
            self.assertEqual(os.listdir(self.folder), [self.path.name])


class Merging(unittest.TestCase):
    def color(self, layers, size=(1, 1)):
        return flatten(layers, size)[0, 0]

    def test_known_colors(self):
        under, over = (51, 102, 204), (204, 153, 51)
        expected = {
            "normal": (0.8, 0.6, 0.2),
            "multiply": (0.16, 0.24, 0.16),
            "screen": (0.84, 0.76, 0.84),
            "overlay": (0.32, 0.48, 0.68),
            "add": (1.0, 1.0, 1.0),
            "darken": (0.2, 0.4, 0.2),
            "lighten": (0.8, 0.6, 0.8),
            "subtract": (0.0, 0.0, 0.6),
            "difference": (0.6, 0.2, 0.6),
            "linear_burn": (0.0, 0.0, 0.0),
            "hard_light": (0.68, 0.52, 0.32),
            "color_dodge": (1.0, 1.0, 1.0),
            "exclusion": (0.68, 0.52, 0.68),
        }
        for mode, color in expected.items():
            with self.subTest(mode):
                base = Layer("a", plain(1, 1, under))
                full = self.color([base, Layer("b", plain(1, 1, over), blend=mode)])
                np.testing.assert_allclose(full, (*color, 1), atol=1e-5)
                half = self.color([base, Layer("b", plain(1, 1, over), blend=mode, opacity=0.5)])
                mixed = (np.array(under) / 255 + color) / 2
                np.testing.assert_allclose(half[:3], mixed, atol=1e-5)

    def test_all_modes_stay_in_range_and_ignore_empty_backdrop(self):
        source = noise(16, 16, 1)
        for mode in PSD_KEYS:
            result = flatten([Layer("a", noise(16, 16)), Layer("b", source, blend=mode)], (16, 16))
            self.assertTrue(np.isfinite(result).all() and result.min() >= 0 and result.max() <= 1)
            alone = flatten([Layer("b", source, blend=mode)], (16, 16))
            seen = source[..., 3] > 0
            np.testing.assert_allclose(alone[seen], source[seen] / 255, atol=1e-5)

    def test_clipping_keeps_the_shape_below(self):
        base = Layer("a", plain(1, 1, (255, 255, 255), 51), opacity=0.5)
        clip = Layer("b", plain(3, 3, (255, 0, 0)), x=-1, y=-1, blend="multiply", clipped=True)
        result = flatten([base, clip], (2, 1))
        np.testing.assert_allclose(result[0], [(1, 0, 0, 0.1), (0, 0, 0, 0)], atol=1e-6)
        hidden = Layer("a", plain(1, 1, (0, 0, 0)), visible=False)
        self.assertEqual(self.color([hidden, clip])[3], 0)

    def test_group_modes(self):
        white = Layer("w", plain(1, 1, (255, 255, 255)))
        shade = Layer("s", plain(1, 1, (128, 128, 128)), blend="multiply")
        grey = Layer("g", plain(1, 1, (128, 128, 128)))
        level = 128 / 255
        through = self.color([white, grey, Group("g", [shade])])
        isolated = self.color([white, grey, Group("g", [shade], blend="normal")])
        faded = self.color([white, grey, Group("g", [shade], opacity=0.5)])
        self.assertAlmostEqual(through[0], level**2, places=5)
        self.assertAlmostEqual(isolated[0], level, places=5)
        self.assertAlmostEqual(faded[0], (level + level**2) / 2, places=5)

    def test_strips_do_not_change_the_result(self):
        layers = [
            Layer("a", noise(90, 70), x=-3, y=2),
            Group("g", [Layer("b", noise(50, 60, 1), y=11, blend="overlay")], opacity=0.7),
        ]
        whole = flatten(layers, (70, 90))
        with mock.patch("underlight.layers.composite.STRIP_PIXELS", 700):
            np.testing.assert_array_equal(flatten(layers, (70, 90)), whole)

    def test_document_needs_no_size(self):
        document = Document((3, 2), 72, [Layer("a", plain(2, 3, (0, 0, 0)))])
        self.assertEqual(flatten(document).shape, (2, 3, 4))
        with self.assertRaises(ValueError):
            flatten(document.layers)


class Reading(Folder):
    rect = (0, 0, 3, 4)

    def test_raw_and_packed_layers(self):
        pixels = noise(3, 4)
        for method in (0, 1):
            made = record(b"Ink", self.rect, raster_channels(pixels, method), opacity=51, key=b"scrn")
            layer = self.load(psd([made])).layers[0]
            self.assertEqual((layer.name, layer.blend, layer.opacity), ("Ink", "screen", 0.2))
            np.testing.assert_array_equal(layer.pixels, pixels)

    def test_unreadable_layers_are_listed(self):
        channels = raster_channels(noise(3, 4), 0)
        cases = {
            b"TySh": "text layer",
            b"SoLd": "smart object",
            b"levl": "adjustment layer",
            b"SoCo": "fill or shape layer",
            b"vmsk": "vector mask",
        }
        made = [record(key, self.rect, channels, block(key, bytes(4))) for key in cases]
        made.append(record(b"zip", self.rect, [(n, b"\0\2" + d[2:]) for n, d in channels]))
        made.append(record(b"keep", self.rect, channels))
        document = self.load(psd(made))
        self.assertEqual([layer.name for layer in document.layers], ["keep"])
        found = {remark.layer: remark.reason for remark in document.skipped}
        expected = {key.decode(): reason for key, reason in cases.items()}
        self.assertEqual(found, {**expected, "zip": "ZIP-compressed pixels"})

    def test_deep_colour_and_other_modes_are_listed(self):
        made = [record(b"deep", self.rect, [(0, b"\0\0")] * 4)]
        document = self.load(psd(made, depth=16, info_key=b"Lr16"))
        self.assertEqual((document.layers, document.skipped[0].layer), ((), "deep"))
        self.assertEqual(document.skipped[0].reason, "16-bit pixels")
        document = self.load(psd(made, mode=4))
        self.assertEqual(document.skipped[0].reason, "CMYK colour")

    def test_layer_clipped_to_a_skipped_layer_is_kept_but_hidden(self):
        channels = raster_channels(noise(3, 4), 0)
        made = [
            record(b"below", self.rect, channels),
            record(b"text", self.rect, channels, block(b"TySh", bytes(4))),
            record(b"glow", self.rect, channels, clip=1),
        ]
        document = self.load(psd(made))
        glow = document.layers[1]
        self.assertEqual((glow.name, glow.clipped, glow.visible), ("glow", False, False))
        self.assertEqual(document.notes[0].layer, "glow")

    def test_mask_is_merged_and_noted(self):
        pixels = plain(3, 4, (10, 20, 30))
        mask = struct.pack(">4i2B2x", 1, 1, 3, 3, 0, 0)
        channels = raster_channels(pixels, 0) + [(-2, b"\0\0" + bytes([255, 128, 0, 255]))]
        document = self.load(psd([record(b"m", self.rect, channels, mask=mask)]))
        alpha = document.layers[0].pixels[..., 3]
        self.assertEqual(alpha.tolist(), [[0] * 4, [0, 255, 128, 0], [0, 0, 255, 0]])
        self.assertIn("mask", document.notes[0].reason)

    def test_simplified_layers_are_noted(self):
        channels = raster_channels(noise(3, 4), 0)
        blocks = block(b"iOpa", b"\x80\0\0\0") + block(b"lfx2", bytes(4))
        document = self.load(psd([record(b"a", self.rect, channels, blocks, key=b"diss")]))
        self.assertEqual(len(document.notes), 3)
        self.assertAlmostEqual(document.layers[0].opacity, 128 / 255)

    def test_unbalanced_groups(self):
        opened = record(b"g", (0, 0, 0, 0), [], block(b"lsct", b"\0\0\0\1"))
        closed = record(b"e", (0, 0, 0, 0), [], block(b"lsct", b"\0\0\0\3"))
        for made in ([opened], [closed], [opened, closed], [closed] * 80 + [opened] * 80):
            with self.assertRaises(PsdError):
                self.load(psd(made))
        self.assertEqual(self.load(psd([closed, opened])).layers[0].name, "g")

    def test_wrong_files(self):
        good = psd([record(b"a", self.rect, raster_channels(noise(3, 4), 0))])
        huge = good[:14] + struct.pack(">II", 30000, 30000) + good[22:]
        for data in (b"", b"8BPS", b"\x89PNG" + bytes(90), psd([], version=2), huge):
            with self.assertRaises(PsdError):
                self.load(data)
        with self.assertRaises(FileNotFoundError):
            read_psd(self.folder / "missing.psd")

    def test_oversized_layers_are_refused_before_allocation(self):
        for method, body in ((0, b""), (1, bytes(60000))):
            channels = [(n, struct.pack(">H", method) + body) for n in (-1, 0, 1, 2)]
            made = record(b"bomb", (0, 0, 30000, 30000), channels)
            with mock.patch("numpy.empty", side_effect=AssertionError("allocated")):
                with self.assertRaises(PsdError):
                    self.load(psd([made]))
        made = record(b"a", self.rect, raster_channels(noise(3, 4), 0))
        self.path.write_bytes(psd([made]))
        with self.assertRaises(PsdError):
            read_psd(self.path, max_bytes=40)

    def test_every_truncation_is_an_error(self):
        layers = [Layer("线", noise(5, 7)), Group("组", [Layer("b", noise(3, 3), x=1)])]
        write_psd(self.path, (7, 5), layers)
        whole = self.path.read_bytes()
        for length in range(len(whole)):
            with self.assertRaises(PsdError, msg=length):
                self.load(whole[:length])

    def test_damaged_bytes_never_escape_as_other_errors(self):
        layers = [Group("组", [Layer("b", noise(9, 9), blend="multiply")]), Layer("c", noise(70, 9))]
        write_psd(self.path, (9, 70), layers)
        whole = self.path.read_bytes()
        rng = random.Random(1)
        refused = 0
        for _ in range(1500):
            data = bytearray(whole)
            for _ in range(rng.choice((1, 4, 16))):
                data[rng.randrange(len(data))] = rng.choice((0, 127, 128, 255, rng.randrange(256)))
            try:
                self.load(data)
            except PsdError:
                refused += 1
        self.assertGreater(refused, 100)


@unittest.skipIf(PSDImage is None, "psd-tools is not installed")
class IndependentReader(Folder):
    def layers(self):
        return [
            Layer("平涂", noise(61, 83, 1, opaque=True)),
            Group(
                "上色",
                [
                    Layer("阴影", noise(31, 33, 2), x=9, y=5, blend="multiply", opacity=0.6),
                    Layer("高光", noise(40, 21, 3), x=20, y=9, blend="screen", clipped=True),
                    Group("内", [Layer("ハイライト", noise(9, 9, 4), x=70, y=50, blend="add")]),
                ],
                opacity=0.5,
            ),
            Layer("线稿", noise(20, 20, 5), x=-5, y=50, visible=False),
        ]

    def test_structure_and_pixels(self):
        write_psd(self.path, (83, 61), self.layers(), dpi=300)
        document = PSDImage.open(self.path)
        found = list(document.descendants())
        names = ["平涂", "上色", "阴影", "高光", "内", "ハイライト", "线稿"]
        self.assertEqual([node.name for node in found], names)
        self.assertEqual(found[2].bbox, (9, 5, 42, 36))
        self.assertEqual((found[2].blend_mode.name, found[2].opacity), ("MULTIPLY", 153))
        self.assertEqual(found[5].blend_mode.name, "LINEAR_DODGE")
        self.assertEqual(found[1].blend_mode.name, "PASS_THROUGH")
        self.assertTrue(found[3].clipping)
        self.assertFalse(found[6].visible)
        for node, seed, shape in ((found[2], 2, (31, 33)), (found[3], 3, (40, 21))):
            self.assertTrue((np.rint(node.numpy() * 255) == noise(*shape, seed)).all())

    def test_composite(self):
        try:
            import scipy  # noqa: F401
        except ImportError:
            self.skipTest("scipy is needed by the other compositor")
        cases = [self.layers()]
        for mode in PSD_KEYS:
            top = Layer("b", noise(30, 30, 7), x=4, y=8, blend=mode, opacity=0.7)
            cases.append([Layer("a", noise(61, 83, 6)), top])
        for layers in cases:
            write_psd(self.path, (83, 61), layers)
            theirs = np.asarray(PSDImage.open(self.path).composite(force=True).convert("RGBA"))
            ours = flatten(layers, (83, 61)) * 255
            error = np.abs(theirs - ours) * np.append([1, 1, 1], 0) * ours[..., 3:] / 255
            self.assertLess(error.max(), 1.6, layers[-1].blend)
            self.assertLess(np.abs(theirs[..., 3] - ours[..., 3]).max(), 1.6)


if __name__ == "__main__":
    unittest.main()
