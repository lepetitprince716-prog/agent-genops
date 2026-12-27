"""Runs a training in the OneTrainer of the folder it is started from: `run_onetrainer.py CONFIG STOP STEPS SAVE_EVERY`.

OneTrainer counts looks at the pictures and cannot be spoken to from outside. This ends it at a step, lets it save at steps, and listens for a file.
It is ours, runs in OneTrainer's own Python and only calls what stands there.
"""
import inspect
import json
import os
import sys
import time
from pathlib import Path


class Pace:
    """A step is one change of the weights, which may take several batches. What was spent on saving does not count."""

    def __init__(self, steps, every, gather, stop, commands):
        self.steps, self.every, self.gather, self.stop, self.commands = steps, every, gather, stop, commands
        self.last, self.took, self.trains = None, [], False

    def progress(self, now, *_):
        batches, moment = now.global_step, time.monotonic()
        self.trains = bool(batches)
        if not batches or batches % self.gather or self.last and self.last[0] == batches:
            return
        step = batches // self.gather
        if self.last and step == self.last[0] // self.gather + 1 and not self.last[2]:
            self.took = [*self.took[-9:], moment - self.last[1]]
        pace = f", {sum(self.took) / len(self.took):.2f}s/it" if self.took else ""
        print(f"\nstyle: {step * 100 // self.steps}%| | {step}/{self.steps} [{time.strftime('%H:%M:%S')}{pace}]", flush=True)
        saves = step < self.steps and step % self.every == 0
        self.last = batches, moment, saves
        if step >= self.steps or self.stop.exists():
            self.commands.stop()
        elif saves:
            self.commands.backup()
            self.commands.save()

    def status(self, words):
        print(f"\n{words}", flush=True)
        # It speaks before every batch too, and a step is not left half gathered.
        if not self.trains and self.stop.exists():
            self.commands.stop()


def exact(make, batches):
    """The slope of the learning rate follows the steps that will be made, not the looks that are allowed."""
    takes = inspect.signature(make).parameters

    def scheduler(*args, **words):
        if {"num_epochs", "approximate_epoch_length"} <= set(words) & set(takes):
            words |= {"num_epochs": 1, "approximate_epoch_length": batches}
        return make(*args, **words)

    return scheduler


def main():
    config, stop, steps, every = Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4])
    root = Path.cwd()
    # What this file's own folder holds must not be found in place of OneTrainer's modules.
    sys.path[:1] = [str(root), str(root / "scripts")]
    from util.import_util import script_imports

    script_imports()
    from modules.util import create
    from modules.util.callbacks.TrainCallbacks import TrainCallbacks
    from modules.util.commands.TrainCommands import TrainCommands
    from modules.util.config.TrainConfig import TrainConfig

    told = json.loads(config.read_text(encoding="utf-8"))
    # A copy that knows neither word would leave the style where nobody looks, so it ends here.
    last = Path(told.get("output_model_destination") or f"{told['final_output_dir']}/style.safetensors")
    settings = TrainConfig.default_values().from_dict(told)
    commands = TrainCommands()
    gather = max(1, told.get("gradient_accumulation_steps", 1))
    pace = Pace(steps, every, gather, stop, commands)
    create.create_lr_scheduler = exact(create.create_lr_scheduler, steps * gather)
    trainer = create.create_trainer(settings, TrainCallbacks(on_update_train_progress=pace.progress, on_update_status=pace.status), commands)
    trainer.start()
    trainer.train()
    trainer.end()
    if pace.last and pace.last[0] >= steps * gather and last.is_file():
        print("\nstyle is finished", flush=True)
    else:
        print("\nstyle was stopped", flush=True)
        if not stop.exists():
            return 1
    return 0


if __name__ == "__main__":
    code = main()
    sys.stdout.flush()
    # Its helpers may keep threads that never end.
    os._exit(code)
