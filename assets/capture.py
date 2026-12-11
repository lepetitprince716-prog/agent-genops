#!/usr/bin/env python3
"""Run the three tools whose output the README pictures show, and save it in inputs/.

The doctor run talks to the test suite's fake ComfyUI on 127.0.0.1:8188, so nothing else may listen
there. Skill paths in the output read ~/.agents/skills, where the README installs the skills.
"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SHOWN = "~/.agents/skills"
SKILLS = {"comfyui": "comfyui/skills/comfyui", "image-prompt": "prompt-qa/skills/image-prompt",
          "model-picker": "hardware/skills/model-picker"}
PROMPT = "masterpiece, best quality, 1girl, (red scarf:1.3), standing in the rain, no umbrella"
RUNS = {
    "doctor.txt": ("comfyui", ["comfy.py", "--url", "http://127.0.0.1:8188", "doctor", "--workflow", "illustrious.json"]),
    "lint.txt": ("image-prompt", ["prompt_lint.py", PROMPT, "--model", "qwen_image_fp8_e4m3fn.safetensors"]),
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


def main():
    fake_comfy.ThreadingHTTPServer = On8188
    with tempfile.TemporaryDirectory() as tmp, fake_comfy.FakeComfy():
        skills = Path(tmp).resolve() / "skills"
        for name, rel in SKILLS.items():
            shutil.copytree(ROOT / rel, skills / name, ignore=shutil.ignore_patterns("__pycache__"))
        graph = sdxl()
        graph["1"]["inputs"]["ckpt_name"] = "Illustrious-XL-v2.0.safetensors"
        (skills / "comfyui/scripts/illustrious.json").write_text(json.dumps(graph), encoding="utf-8")
        for out, (skill, cmd) in RUNS.items():
            scripts = skills / skill / "scripts"
            res = subprocess.run([sys.executable, "-B", *cmd], cwd=scripts, capture_output=True, text=True)
            assert res.stdout and not res.stderr.strip(), f"{out}: exit {res.returncode}\n{res.stderr}"
            text = (shown(cmd) + "\n" + res.stdout).replace(str(skills), SHOWN)
            (HERE / "inputs" / out).write_text(text, encoding="utf-8")
            print(f"inputs/{out}: {len(text.splitlines())} lines, exit {res.returncode}")


if __name__ == "__main__":
    main()
