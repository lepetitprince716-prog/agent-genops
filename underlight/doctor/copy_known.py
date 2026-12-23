"""Bring what the toolbox knows of ComfyUI's messages into the doctor, which has to work without it: `python underlight/doctor/copy_known.py`."""
import json
import sys
from pathlib import Path

PACK = Path(__file__).resolve().parents[1]
SOURCE = PACK.parent / "comfyui" / "skills" / "comfyui" / "data" / "errors.json"
sys.path.insert(0, str(PACK.parent))


def copied() -> str:
    from underlight.doctor.known_messages import SENTENCE

    patterns = {entry["id"]: entry["match"] for entry in json.loads(SOURCE.read_text("utf-8"))["errors"]}
    return json.dumps({name: patterns[name] for name in sorted(SENTENCE, key=list(patterns).index)}, indent=1) + "\n"


if __name__ == "__main__":
    PACK.joinpath("doctor", "known_messages.json").write_text(copied(), encoding="utf-8", newline="\n")
