import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]


class OfflineTests(unittest.TestCase):
    def test_cli(self):
        subprocess.run(["bun", "test", "tests/mj.test.ts"], cwd=ROOT, check=True)

    def test_sheet_picks_verify(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inbox = root / "inbox"
            inbox.mkdir()
            image = inbox / "sun.png"
            Image.new("RGB", (24, 36), "gold").save(image)
            sheets = root / "sheets"
            sheets.mkdir()

            def run(name, *args, ok=True):
                result = subprocess.run([sys.executable, "-B", ROOT / "scripts" / (name + ".py"), *args],
                                        cwd=root, text=True, capture_output=True)
                self.assertEqual(result.returncode == 0, ok, result.stdout + result.stderr)
                return result.stdout

            run("sheet", "grid", sheets / "S01.jpg", "--inputs", image)
            index = json.loads((sheets / "S01.index.json").read_text())
            self.assertEqual(index["schema"], "mj-sheet-index-v1")
            self.assertEqual(index["tiles"][0]["n"], 1)
            (root / "picks.md").write_text("inbox/sun.png\n")
            run("picks", "resolve", root)
            self.assertEqual(len((root / "resolved/picks.jsonl").read_text().splitlines()), 1)
            row = dict(name="sun", status="submitted", job_id="sample", mode="relaxed", prompt="Sun --relax")
            (root / "jobs.jsonl").write_text(json.dumps(row) + "\n")
            run("verify", root)
            Image.new("RGB", (24, 36), "red").save(image)
            run("verify", root, ok=False)
            self.assertIn("sha256", (root / "VERIFY.json").read_text().lower())
