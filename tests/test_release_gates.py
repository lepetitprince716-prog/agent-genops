"""Standard-library unit tests for civitai_card_lint, pretrain_gate, and dataset_lakehouse."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "lab" / "training"))

import civitai_card_lint as card_lint
import dataset_lakehouse as lakehouse
import pretrain_gate as pt_gate


VALID_V3_CARD = (
    "<p>Style LoRA trained on 60 curated ink-and-gouache illustrations.</p>"
    "<h3>Quick Start</h3>"
    "<ol><li>Drop the weight into <code>ComfyUI/models/loras/</code> and drag the workflow JSON into ComfyUI.</li></ol>"
    "<h3>Settings</h3>"
    "<ul><li>Strength: <code>0.85</code></li></ul>"
    "<p>Non-commercial SFW release.</p>"
)


class CivitaiCardLintTests(unittest.TestCase):
    def test_valid_v3_card_passes(self) -> None:
        self.assertEqual(card_lint.lint_html(VALID_V3_CARD, surface="model", v3=True, title="Example Style [MOSS]"), [])

    def test_rejects_disallowed_tag_and_script(self) -> None:
        bad = "<script>alert(1)</script>" + VALID_V3_CARD
        errs = card_lint.lint_html(bad, surface="model", v3=True)
        self.assertTrue(any("Disallowed tag <script>" in e for e in errs))

    def test_v3_requires_quick_start(self) -> None:
        no_qs = "<p>Plain description without setup.</p><h3>Settings</h3><ul><li>Strength: 0.8</li></ul>"
        errs = card_lint.lint_html(no_qs, surface="model", v3=True)
        self.assertTrue(any("Quick Start" in e for e in errs))

    def test_v3_rejects_badge_spam_em_dash_and_sha_dump(self) -> None:
        slop = (
            '<p><span style="color:#40C057">● 100% SFW</span></p>'
            "<h3>Quick Start</h3><p>SHA-256: deadbeef — exquisite results.</p>"
        )
        errs = card_lint.lint_html(slop, surface="model", v3=True, title="Foo — Bar")
        self.assertTrue(any("SaaS badge" in e for e in errs))
        self.assertTrue(any("inline hex color" in e for e in errs))
        self.assertTrue(any("SHA-256" in e for e in errs))
        self.assertTrue(any("Em-dash forbidden in model title" in e for e in errs))

    def test_lint_jobs_detects_duplicate_openings(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            for name in ("a", "b"):
                job = {
                    "name": f"Model {name}",
                    "descriptionHtml": VALID_V3_CARD,
                    "version": {"descriptionHtml": "<p>Version note.</p><ul><li>Strength: <code>0.85</code></li></ul>"},
                }
                (d / f"model-job-{name}.json").write_text(json.dumps(job), encoding="utf-8")
            errs = card_lint.lint_job_files([d], v3=True)
            self.assertTrue(any("[dedup]" in e for e in errs))


class PretrainGateTests(unittest.TestCase):
    def _make_dataset(self, root: Path, count: int, caption: str) -> None:
        for i in range(count):
            (root / f"img_{i:03d}.png").write_bytes(f"synthetic-img-{i}".encode("utf-8"))
            (root / f"img_{i:03d}.txt").write_text(caption, encoding="utf-8")

    def test_verify_prose_and_eyeball_tamper_detection(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            self._make_dataset(d, 5, "A traveler in a wool coat standing on a rainy station platform at dusk.")
            # Unsigned dataset fails closed
            res_unsigned = pt_gate.verify_dataset(d, min_images=5, skip_pixels=True, require_eyeball=True)
            self.assertFalse(res_unsigned["ok"])
            self.assertTrue(any("MISSING_EYEBALL_AUDIT" in e for e in res_unsigned["errors"]))

            # Sign and pass
            pt_gate.sign_eyeball_receipt(d, reviewer="unit-test", notes="all checked")
            res_ok = pt_gate.verify_dataset(d, min_images=5, skip_pixels=True, require_eyeball=True)
            self.assertTrue(res_ok["ok"], res_ok["errors"])

            # Mutating one image invalidates SHA-256 receipt
            (d / "img_000.png").write_bytes(b"tampered-image-bytes")
            res_tamper = pt_gate.verify_dataset(d, min_images=5, skip_pixels=True, require_eyeball=True)
            self.assertFalse(res_tamper["ok"])
            self.assertTrue(any("EYEBALL_SHA_MISMATCH" in e for e in res_tamper["errors"]))

    def test_rejects_appledouble_style_leak_and_bad_tags(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            self._make_dataset(d, 2, "A digital illustration with oil painting brushwork, 1girl, solo, looking at viewer.")
            (d / "._img_000.png").write_bytes(b"appledouble")
            res = pt_gate.verify_dataset(d, min_images=2, skip_pixels=True, require_eyeball=False)
            self.assertFalse(res["ok"])
            joined = "\n".join(res["errors"])
            self.assertIn("APPLEDOUBLE_FILE", joined)
            self.assertIn("TAG_SOUP_IN_PROSE", joined)
            self.assertIn("STYLE_MEDIUM_LEAK", joined)

        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            self._make_dataset(d, 2, "safe, 1girl, masterpiece, long_hair, @trig01")
            res = pt_gate.verify_dataset(d, caption_mode="tag", trigger="@trig01", min_images=2, skip_pixels=True, require_eyeball=False)
            joined = "\n".join(res["errors"])
            self.assertIn("TRIGGER_POSITION", joined)
            self.assertIn("BANNED_QUALITY_TAG", joined)
            self.assertIn("UNDERSCORE_TAG", joined)

    def test_rejects_shared_caption_stem_and_orphan_captions(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            (d / "sample.png").write_bytes(b"png-bytes-1")
            (d / "sample.jpg").write_bytes(b"jpg-bytes-2")
            (d / "sample.txt").write_text("A quiet street under overcast light.", encoding="utf-8")
            (d / "SHA256SUMS.txt").write_text("deadbeef  sample.png\n", encoding="utf-8")
            (d / "orphan.txt").write_text("Unpaired leftover caption.", encoding="utf-8")
            res = pt_gate.verify_dataset(d, min_images=1, skip_pixels=True, require_eyeball=False)
            self.assertFalse(res["ok"])
            joined = "\n".join(res["errors"])
            self.assertIn("DUPLICATE_CAPTION_STEM: sample.txt", joined)
            self.assertIn("ORPHAN_CAPTION: orphan.txt", joined)
            self.assertNotIn("SHA256SUMS.txt", joined)

    def test_palette_png_transparency_rejected_and_opaque_palette_allowed(self) -> None:
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow unavailable")

        with tempfile.TemporaryDirectory() as td:
            d_trns = Path(td) / "trns"
            d_trns.mkdir()
            # Palette-mode PNG with transparent index 0 (no explicit 'A' band)
            pal_trns = Image.new("P", (512, 512), 0)
            pal_trns.putpalette([0, 0, 0, 220, 180, 140] + [0] * (254 * 3))
            pal_trns.save(d_trns / "pal_transparent.png", transparency=0)
            (d_trns / "pal_transparent.txt").write_text("A ceramic cup resting on a cedar table.", encoding="utf-8")
            res_trns = pt_gate.verify_dataset(d_trns, min_images=1, skip_pixels=False, require_eyeball=False)
            self.assertFalse(res_trns["ok"])
            self.assertTrue(any("TRANSPARENT_ALPHA: pal_transparent.png" in e for e in res_trns["errors"]), res_trns["errors"])

            d_opaque = Path(td) / "opaque"
            d_opaque.mkdir()
            # Opaque palette-mode PNG (no transparency metadata)
            pal_opaque = Image.new("P", (512, 512), 1)
            pal_opaque.putpalette([0, 0, 0, 120, 160, 200] + [0] * (254 * 3))
            pal_opaque.save(d_opaque / "pal_opaque.png")
            (d_opaque / "pal_opaque.txt").write_text("A folded umbrella leaning against a stone wall.", encoding="utf-8")
            res_opaque = pt_gate.verify_dataset(d_opaque, min_images=1, skip_pixels=False, require_eyeball=False)
            self.assertTrue(res_opaque["ok"], res_opaque["errors"])


class DatasetLakehouseTests(unittest.TestCase):
    def test_oklab_and_lighting_poles(self) -> None:
        self.assertAlmostEqual(lakehouse.rgb_to_oklab_l(0, 0, 0), 0.0, places=5)
        self.assertAlmostEqual(lakehouse.rgb_to_oklab_l(255, 255, 255), 1.0, places=4)
        self.assertEqual(lakehouse.classify_lighting_pole(0.42, 0.35), "low_key_backlit")
        self.assertEqual(lakehouse.classify_lighting_pole(0.75, 0.02), "high_key_luminous")
        self.assertEqual(lakehouse.classify_lighting_pole(0.60, 0.12), "balanced_editorial")

    def test_semdedup_and_kcenter_greedy(self) -> None:
        vecs = [
            [1.0, 0.0, 0.0],
            [0.99, 0.05, 0.0],  # near-dup of 0
            [0.0, 1.0, 0.0],
            [0.0, 0.0, 1.0],
        ]
        scores = [0.8, 0.95, 0.7, 0.6]
        kept = lakehouse.semdedup_indices(vecs, scores, cos_threshold=0.95)
        # Index 1 beats index 0 because score 0.95 > 0.8
        self.assertEqual(kept, [1, 2, 3])

        chosen = lakehouse.kcenter_greedy_indices(
            [[1.0, 0.0], [0.95, 0.1], [0.0, 1.0], [-1.0, 0.0]],
            k=3,
            seed_index=0,
        )
        self.assertEqual(chosen[0], 0)
        self.assertIn(3, chosen)
        self.assertIn(2, chosen)

    def test_parse_pool_spec_and_discover(self) -> None:
        name, path, verified = lakehouse.parse_pool_spec("curated=/tmp/example:verified")
        self.assertEqual((name, path, verified), ("curated", Path("/tmp/example"), True))
        with self.assertRaises(ValueError):
            lakehouse.parse_pool_spec("missing_equals")

    def test_mark_eyeball_preserves_rejected_quarantine(self) -> None:
        sha_rej = "a" * 64
        sha_unv = "b" * 64
        sha_nul = "c" * 64

        where_clean = lakehouse.build_mark_eyeball_where([sha_rej, sha_unv], status="VERIFIED_CLEAN")
        self.assertIn("eyeball_status != 'REJECTED'", where_clean)
        self.assertIn("eyeball_status IS NULL", where_clean)

        where_rej = lakehouse.build_mark_eyeball_where([sha_unv], status="REJECTED")
        self.assertNotIn("!= 'REJECTED'", where_rej)

        with self.assertRaises(ValueError):
            lakehouse.validate_sha256_list(["not-a-sha"])
        with self.assertRaises(ValueError):
            lakehouse.validate_sha256_list([])

        class FakeTable:
            def __init__(self) -> None:
                self.rows = {
                    sha_rej: {"eyeball_status": "REJECTED", "eyeball_reason": "nsfw_quarantine"},
                    sha_unv: {"eyeball_status": "UNVERIFIED", "eyeball_reason": ""},
                    sha_nul: {"eyeball_status": None, "eyeball_reason": ""},
                }

            def count_rows(self, where: str) -> int:
                return sum(
                    1
                    for sha, row in self.rows.items()
                    if sha in where and row["eyeball_status"] == "REJECTED"
                )

            def update(self, *, where: str, values: dict[str, str]) -> None:
                protect_rejected = "eyeball_status != 'REJECTED'" in where
                for sha, row in self.rows.items():
                    if f"'{sha}'" not in where:
                        continue
                    if protect_rejected and row["eyeball_status"] == "REJECTED":
                        continue
                    row.update(values)

        tbl = FakeTable()
        res = lakehouse.apply_eyeball_update(
            tbl,
            [sha_rej, sha_unv, sha_nul],
            status="VERIFIED_CLEAN",
            reason="batch_pass",
        )
        self.assertEqual(res, {"requested": 3, "preserved_rejected": 1})
        self.assertEqual(tbl.rows[sha_rej], {"eyeball_status": "REJECTED", "eyeball_reason": "nsfw_quarantine"})
        self.assertEqual(tbl.rows[sha_unv], {"eyeball_status": "VERIFIED_CLEAN", "eyeball_reason": "batch_pass"})
        self.assertEqual(tbl.rows[sha_nul], {"eyeball_status": "VERIFIED_CLEAN", "eyeball_reason": "batch_pass"})


if __name__ == "__main__":
    unittest.main()
