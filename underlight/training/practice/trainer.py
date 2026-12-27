"""A trainer for trying the way without a graphics card: takes the settings of sd-scripts, writes the files and lines it writes, learns nothing."""
from __future__ import annotations

import json
import os
import struct
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np

sys.path.append(str(Path(__file__).parent))
from painting import paint

PACE = float(os.environ.get("UNDERLIGHT_PRACTICE_PACE", "0.02"))
HOLD = int(os.environ.get("UNDERLIGHT_PRACTICE_HOLD", "0"))


def read_toml(path: Path) -> dict:
    found = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        name, equals, value = line.partition(" = ")
        if equals:
            found[name] = json.loads(value)
    return found


def save_file(tensors: dict, path: Path, notes: dict) -> None:
    """A safetensors file, written by hand: a computer that only tries the way has no such package."""
    header, end = {"__metadata__": notes}, 0
    for name, value in tensors.items():
        header[name] = {"dtype": "F32", "shape": list(value.shape), "data_offsets": [end, end := end + value.nbytes]}
    packed = json.dumps(header).encode()
    path.write_bytes(struct.pack("<Q", len(packed)) + packed + b"".join(value.tobytes() for value in tensors.values()))


class Run:
    def __init__(self, settings: dict) -> None:
        self.s, self.out, self.name = settings, Path(settings["output_dir"]), settings["output_name"]
        self.folder = self.out / f"{self.name}_run"
        (self.folder / "commands" / "done").mkdir(parents=True)
        self.total, self.began = settings["max_train_steps"], time.time()
        # Copies from before 0.13 write no status and take no orders.
        self.old = bool(os.environ.get("UNDERLIGHT_PRACTICE_OLD"))
        self.id = f"{datetime.now().astimezone():%Y%m%d-%H%M%S}-{os.getpid()}"
        self.status = {"schema_version": 1, "run_id": self.id, "pid": os.getpid(), "state": "starting", "started_at": self.began, "updated_at": self.began,
                       "progress": {"global_step": 0, "max_train_steps": self.total, "epoch": 0, "num_train_epochs": 1}, "loss": {"current": None, "average": None},
                       "speed": {"steps_per_sec": None, "sec_per_step": None, "elapsed_sec": 0, "eta_sec": None}, "vram": [], "last_checkpoint": None, "last_state": None,
                       "last_sample": None, "last_command": None, "paused_since": None, "anomalies": {}, "error": None}

    def tell(self, **known) -> None:
        self.status.update(known, updated_at=time.time())
        if self.old:
            return
        draft = self.folder / "status.json.tmp"
        draft.write_text(json.dumps(self.status, indent=2), encoding="utf-8")
        for _ in range(50):
            try:
                os.replace(draft, self.folder / "status.json")
                return
            except PermissionError:
                time.sleep(0.02)

    def sample(self, step: int) -> None:
        shown = json.loads(Path(self.s["sample_prompts"]).read_text(encoding="utf-8"))[0]
        folder = self.out / "sample"
        folder.mkdir(exist_ok=True)
        learnt = min(1, step / self.total * 1.2)
        paint(shown["prompt"], shown["seed"], shown["width"], shown["height"], learnt).save(folder / f"{self.name}_{step:06d}_00_{datetime.now().astimezone():%Y%m%d%H%M%S}_{shown['seed']}.png")

    def event(self, kind: str, step: int, **known) -> None:
        with open(self.folder / "events.jsonl", "a", encoding="utf-8") as log:
            log.write(json.dumps({"ts": time.time(), "run_id": self.id, "event": kind, "step": step, "epoch": 1, **known}) + "\n")

    def save(self, step: int, name: str) -> str:
        path = self.out / name
        print(f"\nsaving checkpoint: {path}", flush=True)
        rng = np.random.default_rng(step)
        layer = "lora_unet_blocks_0_self_attn_q_proj"
        save_file({f"{layer}.lora_down.weight": rng.normal(size=(32, 64)).astype(np.float32), f"{layer}.lora_up.weight": rng.normal(size=(64, 32)).astype(np.float32),
                   f"{layer}.alpha": np.array(self.s["network_alpha"], dtype=np.float32)}, path, {"ss_output_name": self.name, "modelspec.title": "Rehearsal: nothing was learnt", "underlight.rehearsal": "true", "modelspec.date": f"{datetime.now().astimezone():%Y-%m-%dT%H:%M:%S}"})
        self.status["last_checkpoint"] = {"path": str(path), "step": step, "epoch": 1, "time": time.time()}
        self.event("checkpoint_saved", step, path=str(path))
        return str(path)

    def save_state(self, step: int) -> str:
        path = self.out / f"{self.name}-step{step:08d}-state"
        print(f"\nsaving state at step {step}", flush=True)
        path.mkdir()
        (path / "train_state.json").write_text(json.dumps({"current_epoch": 1, "current_step": step}), encoding="utf-8")
        (path / "random_states_0.pkl").write_bytes(b"")
        if self.status["last_state"]:
            old = Path(self.status["last_state"]["path"])
            (old / "train_state.json").replace(old / "removed.json")
        self.status["last_state"] = {"path": str(path), "step": step, "epoch": 1, "time": time.time()}
        self.event("state_saved", step, path=str(path))
        return str(path)

    def stop_asked(self, step: int) -> bool:
        if self.old:
            return False
        for command in sorted((self.folder / "commands").glob("*.json")):
            asked = json.loads(command.read_text(encoding="utf-8"))
            result = {"checkpoint": self.save(step, f"{self.name}-step{step:08d}.safetensors"), "state": self.save_state(step)}
            (command.parent / "done" / command.name).write_text(json.dumps({"run_id": self.id, "command": asked, "status": "ok", "step": step, "result": result}), encoding="utf-8")
            command.replace(command.with_suffix(".taken"))
            return True
        return False

    def holds(self, step: int) -> bool:
        return step == HOLD and self.out.name == "part1"

    def lacks_memory(self) -> None:
        """So many starts end the way a card that is too small ends them."""
        if int(self.out.name.removeprefix("part") or 0) <= int(os.environ.get("UNDERLIGHT_PRACTICE_FULL", "0")):
            print("torch.OutOfMemoryError: CUDA out of memory. Tried to allocate 20.00 MiB. GPU 0 has a total capacity of 8.00 GiB of which 0 bytes is free.", flush=True)
            self.tell(state="failed", error={"type": "OutOfMemoryError", "message": "CUDA out of memory."})
            sys.exit(1)

    def train(self) -> None:
        data = read_toml(Path(self.s["dataset_config"]))
        pictures = [p for p in Path(data["image_dir"]).iterdir() if p.suffix != ".txt"]
        assert pictures and all(p.with_suffix(".txt").stat().st_size for p in pictures), "a picture has no description"
        print(f"run control is enabled. run directory: {self.folder}", flush=True)
        self.event("run_start", 0, run_dir=str(self.folder), manifest="manifest.json")
        self.tell()
        time.sleep(min(1, 50 * PACE))
        length = self.total
        if self.s.get("resume"):
            # Like the real one: begins the look it was in again, counts from zero, and trains the looks that are left.
            assert "skip_until_initial_step" not in self.s, "would skip too much"
            look = max(1, len(pictures) // (data["batch_size"] * self.s["gradient_accumulation_steps"]))
            length -= json.loads((Path(self.s["resume"]) / "train_state.json").read_text(encoding="utf-8"))["current_step"] // look * look
        if self.s.get("sample_at_first"):
            self.sample(0)
        self.lacks_memory()
        began, told = time.time(), 0.0
        for step in range(1, length + 1):
            time.sleep(PACE)
            pace = (time.time() - began) / step
            loss = 0.03 + 0.05 / step
            print(f"\rsteps: {100 * step // self.total:3d}%|  | {step}/{self.total} [{int(time.time() - began):02d}s<, {pace:5.2f}s/it, avr_loss={loss:.4f}]", end="", flush=True)
            self.status.update(state="running", progress={**self.status["progress"], "global_step": step, "epoch": 1}, loss={"current": loss, "average": loss})
            self.status["speed"] = {"steps_per_sec": 1 / pace, "sec_per_step": pace, "elapsed_sec": time.time() - began, "eta_sec": (self.total - step) * pace}
            if step % self.s["save_every_n_steps"] == 0:
                self.save(step, f"{self.name}-step{step:08d}.safetensors")
                self.save_state(step)
                self.tell()
                if self.s.get("sample_prompts"):
                    self.sample(step)
            while time.time() - told > 0.5 or self.holds(step):
                told = time.time()
                self.tell()
                if self.stop_asked(step):
                    print(f"\ntraining is stopped by a command at step {step}", flush=True)
                    self.event("run_end", step, state="stopped", error=None)
                    self.tell(state="stopped")
                    return
                if not self.holds(step):
                    break
                time.sleep(0.1)
        self.save(length, f"{self.name}.safetensors")
        print("model saved.", flush=True)
        self.event("run_end", length, state="finished", error=None)
        self.tell(state="finished")


if __name__ == "__main__":
    if os.environ.get("UNDERLIGHT_PRACTICE_SILENT"):
        sys.exit(1)
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    assert sys.argv[1] == "--config_file"
    Run(read_toml(Path(sys.argv[2]))).train()
