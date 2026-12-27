"""One training from the first picture to the comparison on the running ComfyUI, with the time every step took.

    python underlight/training/practice/walk.py http://127.0.0.1:8188 <folder> [name]

`<folder>` is a set made by `painting.py`, with its `<folder>.words.json` beside it. What is missing, the trainer and the models, is fetched first.
It can be broken off at any time: called again with the same name it goes on. It stops where a person has to look, and says where that is.
"""
from __future__ import annotations

import json
import sys
import time
import urllib.request
from pathlib import Path

ACTIVE = ("starting", "training", "waiting")


def main(desk: str, folder: Path, name: str) -> None:
    def do(operation: str, **given) -> dict:
        asked = urllib.request.Request(f"{desk}/underlight/do/{operation}?language=en", json.dumps(given).encode(), {"X-Underlight": "1", "Content-Type": "application/json"})
        with urllib.request.urlopen(asked, timeout=300) as answer:
            told = json.load(answer)
        if not told["ok"]:
            sys.exit(f"{operation}: {told['trouble']['say']}")
        return told["result"]

    def shown() -> dict:
        return do("open_training", training=training)

    def wait(until, say=lambda now: "") -> dict:
        last = ""
        while not until(now := shown()):
            if now["trouble"]:
                sys.exit(now["trouble"]["say"])
            if (line := say(now)) != last:
                print(f"  {time.strftime('%H:%M:%S')} {line}", flush=True)
                last = line
            time.sleep(2)
        return now

    def step(what: str) -> None:
        print(f"{time.strftime('%H:%M:%S')} {what}", flush=True)

    written = json.loads(folder.with_name(folder.name + ".words.json").read_text(encoding="utf-8"))
    training = next((job["training"] for job in do("list_trainings")["trainings"] if job["name"] == name), "")
    if not training:
        step("pictures")
        training = do("train_pictures", folder=str(folder), name=name)["training"]
    now = wait(lambda now: not now["busy"] or now["busy"]["kind"] != "training_pictures")
    if now.get("rehearsal"):
        print(now["rehearsal"])
    if now["stage"] == "check":
        do("train_check", training=training, done=True)
        do("train_let_see", training=training, yes=False)
    if now["stage"] in ("check", "describe"):
        step("descriptions")
        names = sorted(written)
        for picture in shown()["pictures"]:
            if not picture["words"]:
                do("change_words", training=training, number=picture["number"], text=written[names[picture["number"] - 1]])
    now = shown()
    for need in now["before"]["needs"] if now["before"] else []:
        step(f"fetch {need['bytes'] / 1e9:.1f} GB: {need['do']}")
        do(need["do"], **need["with"])
        wait(lambda now: not now["busy"], lambda now: f"{now['busy']['done'] / 1e9:.1f} of {now['busy']['total'] / 1e9:.1f} GB")
    now = shown()
    if now["stage"] == "train":
        step(now["before"]["say"])
        do("train_run", training=training)
        now = wait(lambda now: now["run"] and now["run"]["state"] not in ACTIVE, lambda now: now["run"] and f"{now['run']['say']} step {now['run']['step'] // 50 * 50}, {now['run']['seconds_per_step']:.2f} s a step, loss {now['run']['loss']:.4f}, {len(now['run']['samples'])} test pictures")
        if now["run"]["state"] != "done":
            sys.exit(now["run"]["say"])
    step(f"trained: {now['run']['step']} steps, {now['run']['seconds_per_step']:.2f} s each, versions {', '.join(v['id'] for v in now['run']['versions'])}")
    if now["stage"] == "compare":
        do("train_compare", training=training)
        wait(lambda now: now["comparison"] and now["comparison"]["drawn"] == now["comparison"]["whole"], lambda now: now["comparison"] and f"{now['comparison']['drawn']} of {now['comparison']['whole']} drawn")
    step("ready to be looked at")
    print(f"""
Open {desk}/underlight/training/#{training}

1. Train: does the picture on the right show thick ink lines and dotted shadows that the one on the left has not?
2. Compare: go through the six rows. The set has ink lines of even width, flat tints and dots; which versions have all three?
3. Compare: does a late version repeat a picture of the set instead of drawing what the row asks for?
4. Keep: put the best version into the drawer, then draw something with it that is in no picture of the set, a bicycle for example.
""")


if __name__ == "__main__":
    main(sys.argv[1].rstrip("/"), Path(sys.argv[2]).resolve(), sys.argv[3] if len(sys.argv) > 3 else "Ink and dots")
