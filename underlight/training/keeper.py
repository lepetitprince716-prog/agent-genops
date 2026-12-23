"""Stays with one training from start to end, apart from ComfyUI: starts the trainer, watches the card, steps aside and goes on."""
from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
import time
from dataclasses import replace
from datetime import datetime
from pathlib import Path

if __name__ == "__main__":
    # The pack without its operations: only what is needed here, so that this process stays small.
    pack = Path(__file__).resolve().parents[1]
    for name, folder in (("underlight", pack), ("underlight.training", pack / "training")):
        spec = importlib.util.spec_from_loader(name, None, is_package=True)
        module = sys.modules[name] = importlib.util.module_from_spec(spec)
        module.__path__ = [str(folder)]
    __package__ = "underlight.training"

from ..hub import Repair, Trouble
from ..hub.comfy import Comfy, Refused
from . import card, measured, state, trainers
from .files import Lock, read_json
from .trainers import Plan, Seen, about

_TICK = 1.0
_QUIET_FOR = 5 if card.practising() else 120
_TO_SAVE = 150


class Pace:
    """Seconds a step by our own clock, test pictures and saving included. The trainer leaves its speed empty when its steps are short."""

    def __init__(self) -> None:
        self.first: tuple[int, float] | None = None

    def at(self, step: int, now: float) -> float:
        if self.first is None and step:
            self.first = (step, now)
        if self.first is None or now - self.first[1] < 20 or step - self.first[0] < 5:
            return 0
        return (now - self.first[1]) / (step - self.first[0])


class Keeper:
    def __init__(self, place: Path, url: str) -> None:
        self.place, self.comfy = place, Comfy(url) if url else None
        self.plan = Plan(**read_json(place / "run" / "plan.json"))
        told = about.read(self.plan.about)
        # A trainer that is handed the whole length and counts from zero does not know when it is done.
        self.ends_it = bool(told.goes_on and told.goes_on.counts_from == "zero" and told.goes_on.hands == "whole")
        self.card = card.lock(place.parents[1])
        python = Path(self.plan.python)
        self.ours = python.parents[min(3, len(python.parents) - 1)]
        self._answered = 0.0

    def stay(self) -> None:
        while True:
            self._have_the_card()
            why, who = self._one_part()
            self.card.leave()
            if why in ("done", "failed", "person"):
                return
            state.change_run(self.place, state="waiting", why=why, who=who)
            if not self._until_quiet(why, who):
                state.change_run(self.place, state="paused", why="person")
                return

    def _have_the_card(self) -> None:
        if not self.card.take(5):
            state.change_run(self.place, state="waiting", why="training", who="")
            while not self.card.take(2):
                if self._order() == "pause":
                    state.change_run(self.place, state="paused", why="person")
                    raise SystemExit
        state.change_run(self.place, state="starting", why="", who="")
        if self.comfy and not card.practising() and not self._drawing():
            try:
                self.comfy.post("/free", {"unload_models": True, "free_memory": True})
            except (OSError, ValueError, Refused):
                return
            until = time.monotonic() + 20
            while time.monotonic() < until and (memory := card.memory()) and memory.free < 0.8 * memory.total:
                time.sleep(1)

    def _one_part(self) -> tuple[str, str]:
        before = state.load(self.place).run
        last = trainers.seen(self.plan, self.place, before.part) if before.part else Seen()
        resume, step = (last.resume, last.resume_step) if last.resume else (before.resume, before.resume_step)
        part = before.part + 1
        state.change_run(self.place, part=part, resume=resume, resume_step=step, step=step)
        command, = trainers.commands(self.plan, self.place, part, resume, step)
        folder = self.place / "run" / f"part{part}"
        with open(folder / "log.txt", "wb") as log:
            process = subprocess.Popen(command.words, cwd=command.folder, env=trainers.environment(**command.environment), stdin=subprocess.DEVNULL, stdout=log, stderr=log, creationflags=_with_us())
            with _Tied(process):
                watch, pace, looked, why, who = card.Watch(self.ours), Pace(), 0.0, "", ""
                while process.poll() is None and not why:
                    time.sleep(_TICK)
                    seen = trainers.seen(self.plan, self.place, part)
                    self._note(replace(seen, seconds_per_step=seen.seconds_per_step or pace.at(seen.step, time.monotonic())))
                    if self.ends_it and step and seen.step >= self.plan.total:
                        why = "enough"
                    elif (order := self._order()) in ("pause", "aside"):
                        why = "person" if order == "pause" else "drawing"
                    elif self._drawing():
                        why = "drawing"
                    elif time.monotonic() - looked > 8:
                        looked = time.monotonic()
                        if who := watch.newcomer():
                            why = "game"
                if why:
                    self._let_go(process, part)
                process.wait()
        final = trainers.seen(self.plan, self.place, part)
        self._note(final)
        run = state.load(self.place).run
        if (why == "enough" or final.ended == "finished") and final.step >= self.plan.total and run.versions and run.versions[-1].step >= self.plan.total:
            state.change_run(self.place, state="done", why="", who="", step=self.plan.total)
            self._remember(run)
            return "done", ""
        if why == "person":
            state.change_run(self.place, state="paused", why="person", step=run.resume_step)
        if why and why != "enough":
            return why, who
        trouble = self._reason(final, folder / "log.txt")
        state.change_run(self.place, state="failed", trouble=trouble.told("en"))
        return "failed", ""

    def _remember(self, run: state.Run) -> None:
        if run.seconds_per_step and not run.rehearsal:
            measured.remember(self.place.parents[0], {
                "trainer": self.plan.trainer, "version": self.plan.version, "house": self.plan.house, "base": self.plan.base, "card": run.card, "gb": run.card_gb, **measured.shape(self.plan.values),
                "steps": run.step, "seconds": run.seconds_per_step, "mib": run.mib, "whole": True, "date": f"{datetime.now():%Y-%m-%d}",
            })

    def _let_go(self, process: subprocess.Popen, part: int) -> None:
        if trainers.ask_to_stop(self.plan, self.place, part):
            try:
                process.wait(_TO_SAVE)
                return
            except subprocess.TimeoutExpired:
                pass
        process.kill()

    def _note(self, seen: Seen) -> None:
        now = state.load(self.place).run
        known = {version.id: version for version in now.versions}
        for step, path in seen.versions:
            # Pausing saves one more in between. Of two that stand for the same place, the one nearer to it is compared.
            place = int(step / self.plan.save_every + 0.5)
            there = known.get(f"v{place}")
            if place and (there is None or abs(step - place * self.plan.save_every) <= abs(there.step - place * self.plan.save_every)):
                known[f"v{place}"] = state.Version(f"v{place}", step, self._inside(path))
        samples = {sample.step: sample.file for sample in now.samples} | {step: self._inside(path) for step, path in seen.samples}
        fresh = {
            "versions": tuple(sorted(known.values(), key=lambda version: version.step)),
            "state": "training" if seen.phase == "training" else now.state,
            "step": max(seen.step, now.resume_step),
            "seconds_per_step": round(seen.seconds_per_step, 3) or now.seconds_per_step,
            "loss": round(seen.loss, 4) or now.loss,
            "samples": tuple(state.Sample(step, path) for step, path in sorted(samples.items())),
            **({"resume": seen.resume, "resume_step": seen.resume_step} if seen.resume else {}),
        }
        if any(getattr(now, name) != value for name, value in fresh.items()):
            state.change_run(self.place, **fresh)

    def _inside(self, path: str) -> str:
        return Path(path).relative_to(self.place).as_posix()

    def _order(self) -> str:
        order = read_json(self.place / "run" / "order.json") or {}
        if order.get("at", 0) <= self._answered:
            return ""
        self._answered = order["at"]
        return order["do"]

    def _drawing(self) -> bool:
        if self.comfy is None:
            return False
        try:
            return self.comfy.get("/prompt", timeout=2)["exec_info"]["queue_remaining"] > 0
        except (OSError, ValueError, KeyError, Refused):
            return False

    def _until_quiet(self, why: str, who: str) -> bool:
        watch, quiet_since = card.Watch(self.ours), time.monotonic()
        while time.monotonic() - quiet_since < _QUIET_FOR:
            time.sleep(_TICK)
            order = self._order()
            if order in ("pause", "go"):
                return order == "go"
            if order == "aside" or self._drawing() or (why == "game" and watch.still_there(who)):
                quiet_since = time.monotonic()
        return True

    def _reason(self, seen: Seen, log: Path) -> Trouble:
        said = log.read_text(encoding="utf-8", errors="replace")[-20000:]
        again = Repair("train_run", {"training": self.place.name})
        if "out of memory" in said.lower() or "out of memory" in seen.error.lower():
            return Trouble("training_out_of_memory", again)
        lines = [line.strip() for line in said.replace("\r", "\n").splitlines() if line.strip()]
        return Trouble("training_failed", again, detail=(seen.error or (lines[-1] if lines else "-"))[:300], log=str(log))


def _with_us() -> int:
    return subprocess.CREATE_NO_WINDOW | 0x4 if os.name == "nt" else 0


class _Tied:
    """If this process ends, however it ends, the trainer ends too and the card is free."""

    def __init__(self, process: subprocess.Popen) -> None:
        self.process, self.job = process, None

    def __enter__(self) -> None:
        if os.name == "nt":
            from ..poster import Job

            self.job = Job()
            self.job.adopt(self.process)

    def __exit__(self, *_: object) -> None:
        if self.job:
            self.job.close()
        elif self.process.poll() is None:
            self.process.kill()


if __name__ == "__main__":
    here = Path(sys.argv[1])
    alone = Lock(here / "keeper.lock")
    if alone.take(3):
        Keeper(here, sys.argv[2]).stay()
