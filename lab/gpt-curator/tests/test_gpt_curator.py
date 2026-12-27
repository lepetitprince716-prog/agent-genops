import io
import json
import shlex
import sqlite3
import subprocess
import sys
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from gpt_curator import pipeline, schemas, sheets
from gpt_curator.cli import main
from gpt_curator.gpt_backend import CodexMultimodalBackend, MockVisionBackend, VisionBackendError
from gpt_curator.ledger import Ledger
from gpt_curator.prefilter import (
    GateError, SFWGateRequiredError, prefilter_pool, scan_images, sfw_statuses, sha256_file,
)

try:
    from PIL import Image, ImageDraw
except ImportError:
    Image = ImageDraw = None


def gate(code):
    return [sys.executable, "-B", "-c", code]


PASS_GATE = gate(
    "import sys,json; print(json.dumps({'passed': sys.argv[1:], 'failed': []}))"
)


class TempPool(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.source = self.root / "input"
        self.source.mkdir()
        self.out = self.root / "out"
        self.ledger = Ledger(self.root / "verdicts.sqlite")

    def plate(self, name, content=None):
        path = self.source / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if content is not None else name.encode())
        return path

    def keep(self, path, rubric="rubric", score=8, **extras):
        sha = sha256_file(path)
        self.ledger.record_verdict(sha, rubric, "screen", "judge", "KEEP", craft_score=score, **extras)
        return sha

    def image(self, name, size=(512, 512), color=(30, 60, 90)):
        path = self.source / name
        Image.new("RGB", size, color).save(path)
        return path


class LedgerTests(TempPool):
    def test_reject_is_permanent_across_rubrics_and_stages(self):
        sha = self.keep(self.plate("plate.png"))
        self.ledger.record_verdict(sha, "rubric", "deep", "judge", "REJECT",
                                   reason="mark", defects=["signature_or_watermark"])
        self.ledger.record_verdict(sha, "rubric", "deep", "other", "KEEP", craft_score=10)
        self.ledger.record_verdict(sha, "new-rubric", "screen", "other", "KEEP")
        self.assertTrue(self.ledger.is_quarantined(sha))
        for rubric in ("rubric", "new-rubric", "never-reviewed"):
            self.assertEqual(self.ledger.effective_verdict(sha, rubric), "REJECT")
        with closing(sqlite3.connect(self.ledger.path)) as db:
            self.assertEqual(db.execute("SELECT reason, model FROM quarantine").fetchone(), ("mark", "judge"))
        with self.assertRaises(ValueError):
            self.ledger.unquarantine(sha, force_reason=" ")
        self.assertTrue(self.ledger.unquarantine(sha, force_reason="First model detected a false mark"))
        self.assertFalse(self.ledger.is_quarantined(sha))
        self.assertEqual(self.ledger.effective_verdict(sha, "new-rubric"), "KEEP")
        self.assertEqual(self.ledger.stats()["runs"], 1)

    def test_manual_quarantine_has_no_cache_prerequisite(self):
        sha = sha256_file(self.plate("plate.png"))
        self.ledger.quarantine_sha(sha, "manual decision")
        self.assertEqual(self.ledger.effective_verdict(sha, "rubric"), "REJECT")
        self.assertFalse(self.ledger.cached_stage("rubric", "screen"))

    def test_cache_reopens_and_deep_takes_precedence(self):
        sha = self.keep(self.plate("plate.png"))
        self.ledger.record_verdict(sha, "rubric", "deep", "judge", "BORDERLINE")
        self.ledger.record_verdict(sha, "rubric", "screen", "judge", "KEEP")
        reopened = Ledger(self.ledger.path)
        self.assertEqual(reopened.cached_stage("rubric", "screen"), {sha})
        self.assertEqual(reopened.cached_stage("rubric", "deep"), {sha})
        self.assertEqual(reopened.effective_verdict(sha, "rubric"), "BORDERLINE")
        self.assertIsNone(reopened.effective_verdict(sha, "another"))
        with closing(sqlite3.connect(reopened.path)) as db:
            self.assertEqual(db.execute("PRAGMA journal_mode").fetchone(), ("wal",))

    def test_invalid_batch_rolls_back_reject_and_quarantine(self):
        sha = sha256_file(self.plate("plate.png"))
        with self.assertRaisesRegex(ValueError, "invalid verdict"):
            self.ledger.record_sheet("rubric", "screen", "judge", [
                {"image_sha256": sha, "verdict": "REJECT"}, {"image_sha256": "other", "verdict": "INVALID"},
            ])
        self.assertFalse(self.ledger.is_quarantined(sha))
        self.assertIsNone(self.ledger.effective_verdict(sha, "rubric"))

    def test_concurrent_threads_do_not_lose_records_or_quarantine(self):
        sha = sha256_file(self.plate("plate.png"))
        barrier = threading.Barrier(8)

        def write(i):
            barrier.wait(timeout=10)
            for j in range(8):
                self.ledger.record_verdict(sha, f"rubric-{i}-{j}", "screen", "judge",
                                           "REJECT" if (i, j) == (0, 0) else "KEEP")

        with ThreadPoolExecutor(max_workers=8) as workers:
            list(workers.map(write, range(8)))
        self.assertEqual(self.ledger.stats()["verdicts"], {"KEEP": 63, "BORDERLINE": 0, "REJECT": 1})
        self.assertEqual(self.ledger.stats()["quarantine"], 1)
        self.assertEqual(self.ledger.effective_verdict(sha, "rubric-7-7"), "REJECT")


class GateAndPrefilterTests(TempPool):
    def test_default_requires_gate_even_without_pillow_or_files(self):
        with self.assertRaises(SFWGateRequiredError):
            prefilter_pool(self.source, self.ledger, skip_pixels=True)
        with self.assertRaises(SFWGateRequiredError):
            pipeline.scout(self.source, self.out, backend=MockVisionBackend())

    def test_quarantine_precedes_dedup_and_appledouble_and_pruning(self):
        lead = self.plate("a.JPG", b"identical")
        self.plate("b.webp", b"identical")
        q = self.plate("c.jpeg")
        self.plate("._ghost.jpg")
        for folder in (".pending", "_quarantine", "quarantine_sfw", "._hidden"):
            self.plate(f"{folder}/bad.png")
        good = self.plate("sub/good.png")
        self.plate("sub/notes.txt")
        self.ledger.quarantine_sha(sha256_file(q), "held")
        self.assertNotIn(good, scan_images(self.source))
        result = prefilter_pool(self.source, self.ledger, recursive=True, skip_pixels=True,
                                allow_unverified_sfw=True)
        self.assertEqual([item.path for item in result.accepted], [lead, good])
        self.assertEqual([(row["reason"], row["status"]) for row in result.rejected],
                         [("exact_duplicate", "FAIL"), ("quarantined", "FAIL")])
        self.assertEqual(result.rejected[0]["duplicate_of"], str(lead))

    def test_json_boolean_gate_and_template_reject_fail_with_exit_one(self):
        good, bad = self.plate("a sample.png"), self.plate("bad.png")
        command = shlex.join(gate(
            "import sys,json; paths=sys.argv[1:-1]; assert sys.argv[-1]=='tail'; "
            "print(json.dumps({'results':[{'path': p, 'ok': 'bad' not in p} for p in paths]})); sys.exit(1)"
        ) + ["{files}", "tail"])
        result = prefilter_pool(self.source, self.ledger, skip_pixels=True, sfw_gate_cmd=command)
        self.assertEqual([item.path for item in result.accepted], [good])
        self.assertEqual([(row["path"], row["reason"]) for row in result.rejected], [(str(bad), "sfw_fail")])

    def test_strict_gate_json_verdicts_unverified_and_missing_are_held(self):
        pass_path, fail_path, hold_path, missing = [
            self.plate(name) for name in ("a.png", "b.png", "c.png", "d.png")
        ]
        command = gate(
            "import sys,json; print(json.dumps({'ok':False,'results':[{'path':p,'verdict':v} "
            "for p,v in zip(sys.argv[1:],['PASS','FAIL','UNVERIFIED'])]})); sys.exit(1)"
        )
        statuses = sfw_statuses([pass_path, fail_path, hold_path, missing], command)
        self.assertEqual(list(statuses.values()), ["PASS", "FAIL", "UNVERIFIED", "UNVERIFIED"])

    def test_stdout_gate_supports_basenames_and_spaces(self):
        good, bad = self.plate("scene 1.png"), self.plate("scene 2.png")
        command = gate(
            "import sys; from pathlib import Path; print('PASS       '+Path(sys.argv[1]).name+'  exp=0.005 q=0.02');"
            "print('FAIL       '+Path(sys.argv[2]).name+'  exp=0.98 q=0.02'); sys.exit(1)"
        )
        self.assertEqual(sfw_statuses([good, bad], command), {good: "PASS", bad: "FAIL"})

    def test_stdout_does_not_guess_ambiguous_basename(self):
        paths = [self.plate("one/plate.png"), self.plate("two/plate.png")]
        with self.assertRaisesRegex(GateError, "ambiguous"):
            sfw_statuses(paths, gate("print('PASS plate.png')"))

    def test_bad_commands_and_conflicting_gate_reports_never_pass(self):
        path = self.plate("plate.png")
        cases = (
            gate("print('all good')"),
            gate("import sys; sys.exit(2)"),
            gate("import sys,json; print(json.dumps({'passed':sys.argv[1:],'failed':sys.argv[1:]}))"),
            gate("import sys,json; print(json.dumps({'passed':sys.argv[1:]})); sys.exit(1)"),
            gate("import sys,json; print(json.dumps({'results':[{'path':sys.argv[1],'ok':'true'}]}))"),
        )
        for command in cases:
            with self.subTest(command=command), self.assertRaises(GateError):
                sfw_statuses([path], command, allow_unverified_sfw=True)

    def test_rejects_bytes_changed_by_gate(self):
        self.plate("plate.png")
        command = gate(
            "import sys,json; from pathlib import Path; Path(sys.argv[1]).write_bytes(b'changed');"
            "print(json.dumps({'passed':sys.argv[1:]}))"
        )
        filtered = prefilter_pool(self.source, skip_pixels=True, sfw_gate_cmd=command)
        self.assertFalse(filtered.accepted)
        self.assertEqual(filtered.rejected[0]["reason"], "changed_during_prefilter")


@unittest.skipUnless(Image is not None, "requires optional Pillow")
class PixelsAndSheetsTests(TempPool):
    def test_palette_transparency_rgba_alpha_and_rgb_color_key(self):
        palette = Image.new("P", (512, 512), 1)
        palette.putpalette([0, 0, 0, 10, 50, 200])
        palette.save(self.source / "palette.png", transparency=1)
        Image.new("RGBA", (512, 512), (1, 2, 3, 249)).save(self.source / "rgba.png")
        Image.new("RGB", (512, 512), (4, 5, 6)).save(self.source / "key.png", transparency=(4, 5, 6))
        Image.new("RGBA", (512, 512), (7, 8, 9, 250)).save(self.source / "pass.png")
        filtered = prefilter_pool(self.source, allow_unverified_sfw=True)
        self.assertEqual([item.path.name for item in filtered.accepted], ["pass.png"])
        self.assertEqual([(Path(row["path"]).name, row["reason"]) for row in filtered.rejected],
                         [("key.png", "transparency"), ("palette.png", "transparency"), ("rgba.png", "transparency")])

    def test_invalid_decode_dimensions_aspect_and_monochrome(self):
        good = self.image("good.png", (1536, 512), (20, 200, 40))
        self.image("low.png", (511, 512))
        self.image("wide.png", (1537, 512))
        self.image("mono.png", color=(75, 75, 75))
        self.plate("corrupt.jpg")
        filtered = prefilter_pool(self.source, allow_unverified_sfw=True, drop_monochrome=True)
        self.assertEqual([item.path for item in filtered.accepted], [good])
        self.assertEqual({Path(row["path"]).name: row["reason"] for row in filtered.rejected}, {
            "corrupt.jpg": "corrupt_decode", "low.png": "low_resolution",
            "wide.png": "extreme_aspect_ratio", "mono.png": "monochrome",
        })

    def test_dhash_keeps_higher_resolution_even_when_sorted_later(self):
        for name, size in (("a-small.png", 512), ("z-large.png", 768)):
            image = Image.new("RGB", (size, size), (240, 50, 20))
            ImageDraw.Draw(image).rectangle((0, 0, size // 2, size - 1), fill=(60, 200, 255))
            image.save(self.source / name)
        different = Image.new("RGB", (512, 512), (60, 200, 255))
        ImageDraw.Draw(different).rectangle((0, 0, 255, 511), fill=(240, 50, 20))
        different.save(self.source / "different.png")
        filtered = prefilter_pool(self.source, near_dup_hamming=4, allow_unverified_sfw=True)
        self.assertEqual([item.path.name for item in filtered.accepted], ["different.png", "z-large.png"])
        self.assertEqual([(Path(row["path"]).name, row["reason"]) for row in filtered.rejected],
                         [("a-small.png", "near_duplicate")])

    def test_3_by_3_grid_renders_anchor_strip_and_numbered_plates(self):
        paths = [self.image(f"plate-{i}.png", (64, 64), (i, 80, 120)) for i in range(9)]
        anchor = self.image("reference.png", (64, 64), (240, 150, 15))
        out = self.root / "grid.png"
        self.assertEqual(sheets.build_grid_sheet(paths, out, cell_size=64, anchor_paths=[anchor]), out)
        with Image.open(out) as grid:
            header = sheets.ANCHOR_HEADER_HEIGHT
            panel = 64 + sheets.LABEL_HEIGHT
            self.assertEqual(grid.size, (3 * 64, header + 4 * panel))
            self.assertGreater(len(grid.crop((0, 0, 64, header)).getcolors()), 1)
            self.assertEqual(grid.getpixel((32, header + 30)), (240, 150, 15))
            self.assertEqual(grid.getpixel((2 * 64 + 32, header + 3 * panel + 32)), (8, 80, 120))
        self.assertEqual(sheets.plate_label(1, paths[0]), "01 | plate-0")

    def test_two_plate_deep_sheet_preserves_native_pixel_positions(self):
        real = self.image("real.png", (192, 192), (1, 2, 3))
        with Image.open(real) as original:
            image = original.copy()
        image.putpixel((64, 32), (255, 0, 0))
        image.putpixel((65, 32), (0, 255, 0))
        image.save(real)
        out = self.root / "deep.png"
        other = self.image("other.png", (64, 64), (12, 34, 56))
        sheets.build_deep_crop_sheet([real, other], out, cell_size=64)
        with Image.open(out) as sheet:
            self.assertEqual(sheet.size, (128, 2 * (64 + sheets.LABEL_HEIGHT)))
            self.assertEqual(sheet.getpixel((64, sheets.LABEL_HEIGHT)), (255, 0, 0))
            self.assertEqual(sheet.getpixel((65, sheets.LABEL_HEIGHT)), (0, 255, 0))
            self.assertEqual(sheet.getpixel((70, 64 + 2 * sheets.LABEL_HEIGHT)), (12, 34, 56))

    def test_pool_overview_samples_from_both_ends(self):
        paths = [self.image(f"plate-{i}.png", (32, 32), (i, 80, 120)) for i in range(6)]
        out = sheets.build_pool_overview_sheet(paths, self.root / "pool.png", max_items=3, cols=2, cell_size=32)
        with Image.open(out) as board:
            self.assertEqual(board.size, (64, 2 * (32 + sheets.LABEL_HEIGHT)))
            self.assertEqual(board.getpixel((1, sheets.LABEL_HEIGHT + 1)), (0, 80, 120))
            self.assertEqual(board.getpixel((33, sheets.LABEL_HEIGHT + 1)), (2, 80, 120))
            self.assertEqual(board.getpixel((1, 32 + 2 * sheets.LABEL_HEIGHT + 1)), (5, 80, 120))

    def test_oklab_luminance_quantiles_for_known_neutrals(self):
        self.keep(self.image("black.png", color=(0, 0, 0)), lighting_pole="low_key", shot_type="wide_scene")
        self.keep(self.image("white.png", color=(255, 255, 255)), lighting_pole="high_key", shot_type="closeup_face")
        report = pipeline.audit_pool(self.source, self.out, self.ledger, min_images=2, dry_run=True)
        self.assertEqual(report["metrics"]["oklab_luminance"], {"mean": 0.5, "p10": 0.1, "p90": 0.9})
        self.assertEqual(report["metrics"]["lighting_pole"], {"low_key": 1, "high_key": 1})
        self.assertEqual(report["metrics"]["shot_type"], {"wide_scene": 1, "closeup_face": 1})


class SchemaAndBackendTests(unittest.TestCase):
    def test_all_objects_are_closed_and_every_field_is_required(self):
        def check(schema):
            if schema["type"] == "object":
                self.assertIs(schema["additionalProperties"], False)
                self.assertCountEqual(schema["required"], schema["properties"])
                for child in schema["properties"].values():
                    check(child)
            elif schema["type"] == "array":
                check(schema["items"])

        for schema in (schemas.SOURCE_SCOUT_SCHEMA, schemas.GRID_SCREEN_SCHEMA, schemas.POOL_AUDIT_SCHEMA):
            check(schema)
        self.assertEqual(len(schemas.DEFECT_ENUM), 14)

    def test_runtime_validation_rejects_extra_nested_keys_enum_and_bool_score(self):
        validator = schemas.GRID_SCREEN_SCHEMA
        backend = MockVisionBackend()
        for update in ({"extra": "no"}, {"verdict": "PASS"}, {"craft_score": True}, {"style_cohesion": 11}):
            with self.subTest(update=update):
                response = backend.evaluate('Plate labels (JSON): ["01 | plate"]', [], validator,
                                            model="judge", effort="medium", timeout_s=1)
                schemas.validate_json(response, validator)
                response["cells"][0].update(update)
                with self.assertRaises(ValueError):
                    schemas.validate_json(response, validator)

    def test_every_prompt_requires_full_frame_defect_and_anchor_checks(self):
        for builder in (schemas.build_scout_prompt, schemas.build_grid_screen_prompt,
                        schemas.build_deep_audit_prompt, schemas.build_pool_audit_prompt):
            text = builder().lower()
            for required in ("all 4 edges", "corners", "clothing", "backgrounds", "signatures",
                             "watermarks", "@handles", "dates", "speech bubbles", "style-era drift",
                             "unfinished sketches", "chibis", "manga panels", "letterbox", "3d/photo drift",
                             "ai artifacts", "bad hands or faces", "style anchor", "explicitly compare"):
                self.assertIn(required, text, (builder.__name__, required))

    def test_codex_argv_stdin_schema_and_temp_cleanup(self):
        schema = schemas.SOURCE_SCOUT_SCHEMA
        prompt = "Check sample."
        images = [Path("one.png").resolve(), Path("two plates.png").resolve()]
        response = MockVisionBackend().evaluate(prompt, images, schema, model="m", effort="xhigh", timeout_s=12)
        roots = []

        def invoke(argv, **kwargs):
            root = kwargs["cwd"]
            roots.append(root)
            self.assertEqual(argv, [
                "codex", "exec", "-m", "m", "-c", 'model_reasoning_effort="xhigh"',
                "-c", 'service_tier="default"', "--ephemeral", "-s", "read-only",
                "--skip-git-repo-check", "--output-schema", str(root / "schema.json"),
                "-o", str(root / "response-0.json"), "-i", str(images[0]), "-i", str(images[1]), "-",
            ])
            self.assertEqual(json.loads((root / "schema.json").read_text()), schema)
            self.assertEqual(kwargs["input"], prompt)
            self.assertEqual(kwargs["timeout"], 12)
            (root / "response-0.json").write_text(json.dumps(response))
            return subprocess.CompletedProcess(argv, 0, "", "")

        with patch("gpt_curator.gpt_backend.subprocess.run", side_effect=invoke) as process:
            self.assertEqual(CodexMultimodalBackend().evaluate(
                prompt, images, schema, model="m", effort="xhigh", timeout_s=12,
            ), response)
        process.assert_called_once()
        self.assertFalse(roots[0].exists())

    def test_codex_retries_transient_and_bad_json_and_uses_fresh_output(self):
        schema = schemas.POOL_AUDIT_SCHEMA
        response = MockVisionBackend().evaluate("", [], schema, model="m", effort="max", timeout_s=1)
        outputs = []

        def invoke(argv, **kwargs):
            out = Path(argv[argv.index("-o") + 1])
            self.assertFalse(out.exists())
            outputs.append(out)
            if len(outputs) == 1:
                return subprocess.CompletedProcess(argv, 1, "", "HTTP 503")
            out.write_text("not json" if len(outputs) == 2 else json.dumps(response), encoding="utf-8")
            return subprocess.CompletedProcess(argv, 0, "", "")

        with patch("gpt_curator.gpt_backend.subprocess.run", side_effect=invoke) as process:
            self.assertEqual(CodexMultimodalBackend().evaluate(
                "", [], schema, model="m", effort="max", timeout_s=1,
            ), response)
        self.assertEqual(process.call_count, 3)
        self.assertEqual(len(set(outputs)), 3)
        self.assertFalse(outputs[-1].parent.exists())

    def test_codex_does_not_retry_invalid_config(self):
        with patch("gpt_curator.gpt_backend.subprocess.run",
                   return_value=subprocess.CompletedProcess([], 2, "", "invalid model")) as process:
            with self.assertRaisesRegex(VisionBackendError, "invalid model"):
                CodexMultimodalBackend().evaluate(
                    "", [], schemas.POOL_AUDIT_SCHEMA, model="invalid", effort="max", timeout_s=1,
                )
        process.assert_called_once()


class PipelineTests(TempPool):
    def test_scout_spreads_twelve_samples_and_excludes_failed_input(self):
        for i in range(20):
            self.plate(f"{i:02}.png")
        backend = Mock(wraps=MockVisionBackend())
        command = gate(
            "import sys,json; print(json.dumps({'passed':sys.argv[1:-1],'failed':sys.argv[-1:]})); sys.exit(1)"
        )
        result = pipeline.scout(self.source, self.out, sfw_gate_cmd=command, pack_sheet=False, backend=backend)
        self.assertEqual(result["verdict"], "GO")
        self.assertEqual(len(result["samples"]), 11)
        self.assertEqual(Path(result["samples"][0]["path"]).name, "00.png")
        self.assertEqual(Path(result["excluded"][0]["path"]).name, "19.png")
        self.assertEqual(len(backend.evaluate.call_args.args[1]), 11)
        self.assertTrue((self.out / "S1_SOURCE_SCORECARD.json").is_file())

    def test_screen_accepts_stem_label_variants_and_rejects_swapped_labels(self):
        self.plate("alpha.png")
        self.plate("beta.png")

        class StemJudge(MockVisionBackend):
            def evaluate(self, *args, **kwargs):
                response = super().evaluate(*args, **kwargs)
                response["cells"][0]["label"] = "01_alpha"
                response["cells"][1]["label"] = "beta"
                return response

        class SwappedJudge(MockVisionBackend):
            def evaluate(self, *args, **kwargs):
                response = super().evaluate(*args, **kwargs)
                response["cells"][0]["label"] = "02 | beta"
                return response

        def fake_sheet(plates, output, **kwargs):
            output.write_text("\n".join(path.name for path in plates))
            return output

        options = dict(skip_pixels=True, sfw_gate_cmd=PASS_GATE, workers=1, grid_size=2)
        with patch.object(pipeline, "build_grid_sheet", side_effect=fake_sheet):
            with self.assertRaisesRegex(ValueError, "mislabeled"):
                pipeline.screen(self.source, self.out, self.ledger, backend=SwappedJudge(), **options)
            report = pipeline.screen(self.source, self.out, self.ledger, backend=StemJudge(), **options)
        self.assertEqual(report["stats"]["verdicts"], {"KEEP": 2})
        self.assertTrue((self.out / "sheets" / "screen_001.png").is_file())

    def test_screen_dry_run_has_no_model_calls_or_receipts_in_ledger(self):
        self.plate("a.png")
        backend = Mock()
        report = pipeline.screen(self.source, self.out, self.ledger, skip_pixels=True,
                                 allow_unverified_sfw=True, dry_run=True, backend=backend)
        self.assertTrue(report["dry_run"])
        self.assertEqual(report["stats"]["screen_pending"], 1)
        self.assertEqual(self.ledger.stats()["runs"], 0)
        backend.evaluate.assert_not_called()

    def test_screen_holds_failed_reference_before_render_or_model(self):
        self.plate("plate.png")
        anchor = self.root / "anchor.png"
        anchor.write_bytes(b"reference")
        command = gate(
            "import json,sys; print(json.dumps({'results':[{'path':p,'ok':not p.endswith('anchor.png')} "
            "for p in sys.argv[1:]]}))"
        )
        backend = Mock()
        with self.assertRaisesRegex(GateError, "style anchors failed"):
            pipeline.screen(self.source, self.out, self.ledger, anchors=[anchor],
                            skip_pixels=True, sfw_gate_cmd=command, backend=backend)
        backend.evaluate.assert_not_called()
        self.assertEqual(self.ledger.stats()["runs"], 0)

    def test_screen_failed_sheet_does_not_destroy_completed_cache(self):
        a, b = self.plate("a.png"), self.plate("b.png")
        seen = []

        class Judge(MockVisionBackend):
            def evaluate(self, *args, **kwargs):
                response = super().evaluate(*args, **kwargs)
                label = response["cells"][0]["label"]
                seen.append(label)
                if label == "01 | b":
                    response["cells"].append(response["cells"][0].copy())
                return response

        def fake_sheet(plates, output, **kwargs):
            output.write_text("\n".join(path.name for path in plates))
            return output

        options = dict(skip_pixels=True, sfw_gate_cmd=PASS_GATE, workers=1, grid_size=1)
        with patch.object(pipeline, "build_grid_sheet", side_effect=fake_sheet):
            with self.assertRaisesRegex(ValueError, "duplicate"):
                pipeline.screen(self.source, self.out, self.ledger, backend=Judge(), **options)
            self.assertEqual(seen, ["01 | a", "01 | b"])
            self.assertEqual(self.ledger.stats()["verdicts"]["KEEP"], 1)
            judge = Mock(wraps=MockVisionBackend())
            report = pipeline.screen(self.source, self.out, Ledger(self.ledger.path), backend=judge, **options)
        self.assertEqual(report["stats"]["cached"], 1)
        self.assertEqual(report["stats"]["screened"], 1)
        judge.evaluate.assert_called_once()
        self.assertEqual(self.ledger.cached_stage(report["rubric_hash"], "screen"),
                         {sha256_file(a), sha256_file(b)})

    def test_audit_floor_dry_run_and_explicit_rubric_selection(self):
        path = self.plate("plate.png") if Image is None else self.image("plate.png")
        self.keep(path, "a", lighting_pole="balanced")
        self.keep(path, "b")
        backend = Mock()
        with self.assertRaisesRegex(ValueError, "multiple rubrics"):
            pipeline.audit_pool(self.source, self.out, self.ledger, dry_run=True, backend=backend)
        report = pipeline.audit_pool(self.source, self.out, self.ledger, rubric_hash="a",
                                     min_images=2, dry_run=True, backend=backend)
        self.assertEqual(report["verdict"], "ABORT")
        self.assertEqual(report["metrics"]["count"], 1)
        self.assertFalse(report["metrics"]["meets_floor"])
        self.assertEqual(report["metrics"]["lighting_pole"], {"balanced": 1})
        backend.evaluate.assert_not_called()

    def test_audit_is_fail_closed_before_render_or_model(self):
        rejected = self.plate("rejected.png") if Image is None else self.image("rejected.png")
        self.keep(rejected)
        backend = Mock()
        with self.assertRaises(SFWGateRequiredError):
            pipeline.audit_pool(self.source, self.out, self.ledger, min_images=1, backend=backend)
        command = gate("import sys,json; print(json.dumps({'failed':sys.argv[1:]})); sys.exit(1)")
        report = pipeline.audit_pool(self.source, self.out, self.ledger, min_images=1,
                                     sfw_gate_cmd=command, backend=backend)
        self.assertEqual(report["verdict"], "ABORT")
        self.assertEqual(report["sfw_failed"][0]["reason"], "sfw_fail")
        backend.evaluate.assert_not_called()

    def test_audit_cannot_send_an_image_changed_during_its_gate(self):
        plate = self.plate("plate.png") if Image is None else self.image("plate.png")
        self.keep(plate)
        backend = Mock()
        command = gate(
            "import sys,json; from pathlib import Path; Path(sys.argv[1]).write_bytes(b'changed');"
            "print(json.dumps({'passed':sys.argv[1:]}))"
        )
        report = pipeline.audit_pool(self.source, self.out, self.ledger, min_images=1,
                                     sfw_gate_cmd=command, backend=backend)
        self.assertEqual(report["verdict"], "ABORT")
        self.assertEqual(report["sfw_failed"][0]["reason"], "changed_during_audit")
        backend.evaluate.assert_not_called()

    def test_freeze_checks_craft_effective_verdict_and_sha_readback(self):
        good = self.keep(self.plate("good.png"))
        bad = self.keep(self.plate("bad.png"))
        self.ledger.quarantine_sha(bad, "excluded")
        self.keep(self.plate("bad.png"))
        self.keep(self.plate("low.webp"), score=6)
        border = self.keep(self.plate("border.JPG"))
        self.ledger.record_verdict(border, "rubric", "deep", "judge", "BORDERLINE", craft_score=9)
        self.plate("unreviewed.jpeg")
        pretrain = gate(
            "import sys; from pathlib import Path; d=Path(sys.argv[1]); paths=list(d.iterdir()); "
            "assert len(paths)==1 and paths[0].read_bytes()==b'good.png'"
        ) + ["{dataset}"]
        manifest = pipeline.freeze(self.source, self.out, self.ledger, pretrain_gate_cmd=pretrain)
        self.assertEqual(manifest["count"], 1)
        self.assertEqual(manifest["pretrain_gate"], "PASS")
        self.assertEqual(manifest, json.loads((self.out / "CURATION_MANIFEST.json").read_text()))
        file = f"dataset/{good}.png"
        self.assertEqual((self.out / "SHA256SUMS.txt").read_text(), f"{good}  {file}\n")
        self.assertEqual(sha256_file(self.out / file), good)
        self.assertEqual(len(list((self.out / "dataset").iterdir())), 1)
        with self.assertRaisesRegex(ValueError, "existing dataset"):
            pipeline.freeze(self.source, self.out, self.ledger)

    def test_pretrain_failure_does_not_publish_dataset(self):
        self.keep(self.plate("plate.png"))
        with self.assertRaisesRegex(GateError, "pretrain gate failed"):
            pipeline.freeze(self.source, self.out, self.ledger,
                            pretrain_gate_cmd=gate("import sys; sys.exit(3)"))
        self.assertFalse((self.out / "dataset").exists())
        self.assertFalse((self.out / "CURATION_MANIFEST.json").exists())

    def test_concurrent_quarantine_before_publication_blocks_freeze(self):
        sha = self.keep(self.plate("plate.png"))

        def gate_then_quarantine(argv, **kwargs):
            Ledger(self.ledger.path).quarantine_sha(sha, "new quarantine")
            return subprocess.CompletedProcess(argv, 0)

        with patch("gpt_curator.pipeline.subprocess.run", side_effect=gate_then_quarantine):
            with self.assertRaisesRegex(ValueError, "KEEP pool changed"):
                pipeline.freeze(self.source, self.out, self.ledger, pretrain_gate_cmd=["gate"])
        self.assertFalse((self.out / "dataset").exists())

    def test_hardlink_export_reuses_inode(self):
        path = self.plate("plate.png")
        self.keep(path)
        result = pipeline.freeze(self.source, self.out, self.ledger, copy_mode="hardlink")
        self.assertTrue(path.samefile(self.out / result["files"][0]["file"]))

    def test_cli_prefilter_stats_and_missing_gate(self):
        self.plate("plate.png")
        args = ["--input", str(self.source), "--out-dir", str(self.out), "--ledger", str(self.ledger.path)]
        with redirect_stderr(io.StringIO()) as stderr, self.assertRaises(SystemExit) as err:
            main(["prefilter", *args, "--skip-pixels"])
        self.assertEqual(err.exception.code, 2)
        self.assertIn("SFW gate required", stderr.getvalue())
        with redirect_stdout(io.StringIO()) as stdout:
            self.assertEqual(main(["prefilter", *args, "--skip-pixels",
                                   "--sfw-gate-cmd", shlex.join(PASS_GATE)]), 0)
        self.assertEqual(json.loads(stdout.getvalue()), {"accepted": 1, "rejected": 0})
        self.assertEqual(json.loads((self.out / "prefilter_manifest.json").read_text())["sfw_gate"], "verified")
        with redirect_stdout(io.StringIO()) as stdout:
            self.assertEqual(main(["stats", "--ledger", str(self.ledger.path)]), 0)
        self.assertEqual(json.loads(stdout.getvalue())["quarantine"], 0)

    def test_run_skips_double_sfw_gate_for_preverified_shas(self):
        for name, color in (("one.png", (100, 60, 20)), ("two.png", (20, 60, 100))):
            self.plate(name) if Image is None else self.image(name, color=color)
        calls_log = self.root / "gate_calls.txt"
        counting_gate = gate(
            f"import json, sys; from pathlib import Path; "
            f"Path({str(calls_log)!r}).open('a').write('call\\n'); "
            f"print(json.dumps({{'passed': sys.argv[1:], 'failed': []}}))"
        )

        def fake_sheet(plates, output, **kwargs):
            output.write_bytes(b"sheet")
            return output

        backend = MockVisionBackend()
        with (patch.object(pipeline, "build_grid_sheet", side_effect=fake_sheet),
              patch.object(pipeline, "build_pool_overview_sheet", side_effect=fake_sheet)):
            result = pipeline.run(
                self.source, self.out, self.ledger, skip_pixels=True, sfw_gate_cmd=counting_gate,
                screen_options={"backend": backend, "workers": 1},
                audit_options={"backend": backend, "min_images": 2},
            )
        self.assertEqual(result["verdict"], "GO")
        self.assertEqual(result["frozen_count"], 2)
        self.assertEqual(len(calls_log.read_text().splitlines()), 1)
        audit = json.loads((self.out / "POOL_AUDIT_REPORT.json").read_text())
        self.assertEqual(audit["sfw_gate"], "verified")

    def test_run_rejects_toctou_bytes_changed_between_prefilter_and_audit(self):
        one = self.plate("one.png") if Image is None else self.image("one.png", color=(100, 60, 20))
        self.plate("two.png") if Image is None else self.image("two.png", color=(20, 60, 100))
        calls_log = self.root / "gate_calls.txt"
        counting_gate = gate(
            f"import json, sys; from pathlib import Path; "
            f"Path({str(calls_log)!r}).open('a').write('call\\n'); "
            f"print(json.dumps({{'passed': sys.argv[1:], 'failed': []}}))"
        )

        class TamperingScreenBackend(MockVisionBackend):
            def evaluate(self, *args, **kwargs):
                response = super().evaluate(*args, **kwargs)
                one.write_bytes(b"tampered-after-prefilter")
                return response

        def fake_sheet(plates, output, **kwargs):
            output.write_bytes(b"sheet")
            return output

        audit_backend = Mock(wraps=MockVisionBackend())
        with (patch.object(pipeline, "build_grid_sheet", side_effect=fake_sheet),
              patch.object(pipeline, "build_pool_overview_sheet", side_effect=fake_sheet)):
            result = pipeline.run(
                self.source, self.out, self.ledger, skip_pixels=True, sfw_gate_cmd=counting_gate,
                screen_options={"backend": TamperingScreenBackend(), "workers": 1},
                audit_options={"backend": audit_backend, "min_images": 2},
            )
        self.assertEqual(result["verdict"], "ABORT")
        self.assertEqual(result["frozen_count"], 0)
        self.assertEqual(len(calls_log.read_text().splitlines()), 1)
        audit = json.loads((self.out / "POOL_AUDIT_REPORT.json").read_text())
        self.assertEqual(audit["sfw_gate"], "failed")
        self.assertEqual(audit["sfw_failed"][0]["reason"], "changed_during_audit")
        audit_backend.evaluate.assert_not_called()
        self.assertFalse((self.out / "dataset").exists())

    def test_standalone_audit_pool_stays_fail_closed_even_with_preverified_shas(self):
        plate = self.plate("plate.png") if Image is None else self.image("plate.png")
        sha = self.keep(plate)
        backend = Mock(wraps=MockVisionBackend())
        with self.assertRaises(SFWGateRequiredError):
            pipeline.audit_pool(self.source, self.out, self.ledger, min_images=1,
                                preverified_shas={sha}, backend=backend)
        backend.evaluate.assert_not_called()
        calls_log = self.root / "standalone_calls.txt"
        counting_gate = gate(
            f"import json, sys; from pathlib import Path; "
            f"Path({str(calls_log)!r}).open('a').write('call\\n'); "
            f"print(json.dumps({{'passed': sys.argv[1:], 'failed': []}}))"
        )

        def fake_sheet(plates, output, **kwargs):
            output.write_bytes(b"sheet")
            return output

        with patch.object(pipeline, "build_pool_overview_sheet", side_effect=fake_sheet):
            report = pipeline.audit_pool(self.source, self.out, self.ledger, min_images=1,
                                         sfw_gate_cmd=counting_gate, backend=backend)
        self.assertEqual(report["verdict"], "GO")
        self.assertEqual(len(calls_log.read_text().splitlines()), 1)


@unittest.skipUnless(Image is not None, "requires optional Pillow")
class LiveSheetPipelineTests(TempPool):
    def test_parallel_screen_deep_resume_audit_and_freeze(self):
        names = ("a-promote.png", "b-reject.png", "c-keep.png", "d-keep.png", "e-keep.png")
        paths = [self.image(name, color=(30 * i, 40, 100)) for i, name in enumerate(names, 1)]
        anchor = self.image("anchor.png")
        anchor_dir = self.root / "anchors"
        anchor_dir.mkdir()
        anchor = anchor.rename(anchor_dir / anchor.name)
        barrier = threading.Barrier(2)
        started = threading.Event()
        lock = threading.Lock()
        calls = []

        class Judge(MockVisionBackend):
            def evaluate(self, prompt, images, schema, **kwargs):
                response = super().evaluate(prompt, images, schema, **kwargs)
                deep = "Deep audit:" in prompt
                with lock:
                    calls.append((schema, deep, kwargs))
                    grid_call = len(calls)
                if schema == schemas.GRID_SCREEN_SCHEMA:
                    with Image.open(images[0]) as sheet:
                        sheet.load()
                        if deep:
                            if sheet.width != 1024 or len(images) != 2:
                                raise AssertionError("deep crop or anchor attachment missing")
                            with Image.open(images[1]) as anchors:
                                if anchors.height <= 512:
                                    raise AssertionError("anchor header missing")
                    if not deep and grid_call <= 2:
                        barrier.wait(timeout=10)
                        started.set()
                    for cell in response["cells"]:
                        if "promote" in cell["label"] or "reject" in cell["label"]:
                            cell["verdict"] = ("BORDERLINE" if not deep else
                                               "REJECT" if "reject" in cell["label"] else "KEEP")
                return response

        options = dict(anchors=[anchor_dir], workers=2, grid_size=2, skip_pixels=True, sfw_gate_cmd=PASS_GATE)
        backend = Judge()
        screened = pipeline.screen(self.source, self.out, self.ledger, backend=backend, **options)
        self.assertTrue(started.is_set())
        self.assertEqual(screened["stats"]["verdicts"], {"BORDERLINE": 2, "KEEP": 3})
        self.assertEqual(len(calls), 3)
        resumed = pipeline.screen(self.source, self.out, Ledger(self.ledger.path),
                                  backend=backend, deep_borderline=True, **options)
        rubric = resumed["rubric_hash"]
        self.assertEqual(rubric, screened["rubric_hash"])
        self.assertEqual(resumed["stats"]["cached"], 5)
        self.assertEqual(resumed["stats"]["screened"], 0)
        self.assertEqual(resumed["stats"]["deep_audited"], 2)
        self.assertEqual(resumed["stats"]["verdicts"], {"KEEP": 4, "REJECT": 1})
        self.assertEqual(len(calls), 4)
        self.assertEqual(calls[-1][2]["effort"], "xhigh")
        pipeline.screen(self.source, self.out, self.ledger, backend=backend, deep_borderline=True, **options)
        self.assertEqual(len(calls), 4)
        excluded_sha = sha256_file(paths[1])
        self.keep(paths[1], rubric)
        self.assertEqual(self.ledger.effective_verdict(excluded_sha, rubric), "REJECT")
        report = pipeline.audit_pool(self.source, self.out, self.ledger, rubric_hash=rubric,
                                     sfw_gate_cmd=PASS_GATE, min_images=4, backend=backend)
        self.assertEqual(report["verdict"], "GO")
        self.assertEqual(report["metrics"]["count"], 4)
        self.assertEqual(calls[-1][2]["model"], "gpt-6.2-astra")
        frozen = pipeline.freeze(self.source, self.out, self.ledger, rubric_hash=rubric)
        self.assertEqual({file["sha256"] for file in frozen["files"]},
                         {sha256_file(path) for path in paths} - {excluded_sha})
        self.assertTrue((self.out / "POOL_AUDIT_REPORT.json").is_file())
        self.assertTrue((self.out / "CURATION_MANIFEST.json").is_file())
        self.assertTrue((self.out / "sheets" / "screen_001.png").is_file())
        self.assertTrue((self.out / "sheets" / "deep_001.png").is_file())
        self.assertTrue((self.out / "sheets" / "pool_overview.png").is_file())
        self.assertEqual(len((self.out / "SHA256SUMS.txt").read_text().splitlines()), 4)

    def test_scout_packs_contact_sheet_and_persists_copy(self):
        for i in range(6):
            self.image(f"sample-{i:02}.png", (128, 128), (20 * i, 60, 120))
        backend = Mock(wraps=MockVisionBackend())
        result = pipeline.scout(self.source, self.out, sfw_gate_cmd=PASS_GATE, backend=backend)
        self.assertEqual(result["verdict"], "GO")
        self.assertEqual(len(backend.evaluate.call_args.args[1]), 1)
        saved = self.out / "sheets" / "scout_sheet.png"
        self.assertTrue(saved.is_file())
        self.assertEqual(result["sheet"], str(saved))

    def test_run_freezes_only_after_go_for_exact_audited_pool(self):
        self.image("one.png", color=(100, 60, 20))
        self.image("two.png", color=(20, 60, 100))
        backend = MockVisionBackend()
        options = dict(skip_pixels=True, sfw_gate_cmd=PASS_GATE, screen_options={"backend": backend})
        below = pipeline.run(self.source, self.out, self.ledger,
                             audit_options={"backend": backend, "min_images": 3}, **options)
        self.assertEqual(below["verdict"], "ABORT")
        self.assertFalse((self.out / "dataset").exists())
        good = pipeline.run(self.source, self.out, self.ledger,
                            audit_options={"backend": backend, "min_images": 2}, **options)
        self.assertEqual(good["verdict"], "GO")
        self.assertEqual(good["frozen_count"], 2)
        self.assertTrue((self.out / "prefilter_manifest.json").is_file())
        audit = json.loads((self.out / "POOL_AUDIT_REPORT.json").read_text())
        frozen = json.loads((self.out / "CURATION_MANIFEST.json").read_text())
        self.assertCountEqual(audit["image_sha256s"], [row["sha256"] for row in frozen["files"]])
