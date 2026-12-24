"""Runs in the trainer's own Python: prepares the pictures, trains, and adds what the trainer lacks, a way to save and end when asked."""
import json
import os
import sys
from pathlib import Path


def words(given: dict) -> list[str]:
    """A setting that is true is a word alone, one that is false is said with its own word for no."""
    return [word for name, value in given.items() for word in ([f"--{name}" if value else f"--no-{name}"] if isinstance(value, bool) else [f"--{name}", str(value)])]


def from_here(order: dict) -> dict:
    """All of it is named from the folder of this training: a comma in the path would part the prepared pictures in two, and a state is refused as soon as one of the names is another, as after a move."""
    here = Path(order["stop"]).parent
    note = Path(order["train"]["out"]) / "run_manifest.json"
    if note.is_file() and json.loads(note.read_text(encoding="utf-8")).get("recipe", {}).get("cache") == order["train"]["cache"]:
        # Its state was saved under the full names and is only taken with them.
        return order
    os.chdir(here)
    prepare, train = dict(order["prepare"]), dict(order["train"])
    prepare["cache"] = train["cache"] = os.path.relpath(train["cache"], here)
    train["out"] = os.path.relpath(train["out"], here)
    if os.path.splitdrive(train["dit"])[0] == os.path.splitdrive(here)[0]:
        train["dit"] = os.path.relpath(train["dit"], here)
    return {**order, "prepare": prepare, "train": train}


def main() -> None:
    order = from_here(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
    stop = Path(order["stop"])
    saved = stop.with_name("stop.saved")
    stop.unlink(missing_ok=True)
    if saved.exists():
        saved.replace(stop.with_name("stop.before"))
    from moss_core import cache, checkpoint, engine

    cache.main(words(order["prepare"]))
    args = engine.parse_args(words(order["train"]))

    class WhenAsked(int):
        def __rmod__(self, step: int) -> int:
            return 0 if stop.exists() else step % int(self)

    every, write = int(args.save_state_every), checkpoint.save_state

    def save_state(*given, args, **known):
        args.save_state_every = every
        write(*given, args=args, **known)
        if stop.exists() and known["step"] < args.steps:
            note = Path(args.out) / "run_manifest.json"
            manifest = json.loads(note.read_text(encoding="utf-8"))
            note.write_text(json.dumps({**manifest, "step": known["step"]}), encoding="utf-8")
            saved.write_text("")
            raise SystemExit(0)
        args.save_state_every = WhenAsked(every)

    checkpoint.save_state = save_state
    args.save_state_every = WhenAsked(every)
    engine.train(args)


if __name__ == "__main__":
    main()
