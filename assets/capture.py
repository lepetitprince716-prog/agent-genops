#!/usr/bin/env python3
"""Run the three tools whose output the README pictures show, and save it in inputs/.

The doctor run talks to the test suite's fake ComfyUI on 127.0.0.1:8188, so nothing else may listen
there. Skill paths in the output read ~/.agents/skills, where the README installs the skills.
`capture.py lint.txt pick-8-16.txt` refreshes only the named files; without doctor.txt no port is used.
"""
import contextlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SHOWN = "~/.agents/skills"
SKILLS = {"comfyui": "comfyui/skills/comfyui", "prompt-check": "prompt-qa/skills/prompt-check",
          "model-picker": "hardware/skills/model-picker"}
PROMPT = "masterpiece, best quality, 1girl, (red scarf:1.3), standing in the rain, no umbrella"
RUNS = {
    "doctor.txt": ("comfyui", ["comfy.py", "--url", "http://127.0.0.1:8188", "doctor", "--workflow", "illustrious.json"]),
    "lint.txt": ("prompt-check", ["prompt_lint.py", PROMPT, "--model", "qwen_image_fp8_e4m3fn.safetensors"]),
    "pick-8-16.txt": ("model-picker", ["pick.py", "--vram", "8", "--ram", "16", "--want", "anime"]),
}

sys.path[:0] = [str(ROOT / "comfyui/tests"), str(ROOT / "comfyui/skills/comfyui/scripts")]
import fake_comfy  # noqa: E402
from test_graph import sdxl  # noqa: E402


class On8188(fake_comfy.ThreadingHTTPServer):
    def __init__(self, _address, handler):
        super().__init__(("127.0.0.1", 8188), handler)


def shown(cmd):
    return "$ python3 " + " ".join(f'"{a}"' if " " in a else a for a in cmd)


def as_on_a_unix_system(text, skills):
    if os.name == "nt":
        text = re.sub(r'"?' + re.escape(str(skills)) + r'([\\\w.-]*)"?', lambda m: SHOWN + m[1].replace("\\", "/"), text)
        return text.replace("python ~", "python3 ~")
    return text.replace(str(skills), SHOWN)


def main():
    wanted = sys.argv[1:] or list(RUNS)
    fake_comfy.ThreadingHTTPServer = On8188
    with tempfile.TemporaryDirectory() as tmp, fake_comfy.FakeComfy() if "doctor.txt" in wanted else contextlib.nullcontext():
        skills = Path(tmp).resolve() / "skills"
        for name, rel in SKILLS.items():
            shutil.copytree(ROOT / rel, skills / name, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy(ROOT / "underlight/models/models.json", skills / "model-picker/data")
        graph = sdxl()
        graph["1"]["inputs"]["ckpt_name"] = "Illustrious-XL-v2.0.safetensors"
        (skills / "comfyui/scripts/illustrious.json").write_text(json.dumps(graph), encoding="utf-8")
        for out, (skill, cmd) in ((name, RUNS[name]) for name in wanted):
            scripts = skills / skill / "scripts"
            res = subprocess.run([sys.executable, "-B", *cmd], cwd=scripts, capture_output=True, text=True)
            assert res.stdout and not res.stderr.strip(), f"{out}: exit {res.returncode}\n{res.stderr}"
            text = as_on_a_unix_system(shown(cmd) + "\n" + res.stdout, skills)
            (HERE / "inputs" / out).write_text(text, encoding="utf-8", newline="\n")
            print(f"inputs/{out}: {len(text.splitlines())} lines, exit {res.returncode}")


if __name__ == "__main__":
    main()
