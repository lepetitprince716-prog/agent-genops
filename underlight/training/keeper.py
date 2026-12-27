"""Stays with one training from start to end, apart from ComfyUI: starts the trainer, watches the card, steps aside and goes on."""
from __future__ import annotations

import importlib.util
import os
import shutil
import signal
import subprocess
import sys
import time
from dataclasses import asdict, replace
from datetime import datetime
from pathlib import Path
from typing import Any

if __name__ == "__main__":
    # The pack without its operations: only what is needed here, so that this process stays small.
    pack = Path(__file__).resolve().parents[1]
    for name, folder in (("underlight", pack), ("underlight.training", pack / "training")):
        spec = importlib.util.spec_from_loader(name, None, is_package=True)
        module = sys.modules[name] = importlib.util.module_from_spec(spec)
        module.__path__ = [str(folder)]
    __package__ = "underlight.training"

from ..hub import Comfy, Refused, Repair, Trouble  # guards: run as a file of its own, it first has to say what package it is in
from . import card, measured, recipes, state, trainers
from .files import Lock, read_json, write_json
from .trainers import Plan, Seen, about, handing, hearing

_TICK = 0.2 if card.practising() else 1.0
_QUIET_FOR = 5 if card.practising() else 120
_TO_SAVE = 150
# Somebody waits for the card, and a trainer that only stops after a look at all pictures may take long.
_TO_SAVE_ASIDE = 30
# Below this Windows only keeps odds and ends in main memory.
_SPILLED = 1536
_HELD = 4000
# Who says that it failed has a moment to write down why and to go.
_TO_GO = 30
_REPAIRS = {
    "training_not_a_number": "train_again", "training_word_unknown": "train_ways", "training_base_unreadable": "train_ways",
    "training_python_broken": "train_ways", "training_no_pictures_found": "train_check",
}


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
    def __init__(self, place: Path, url: str, data: Path) -> None:
        self.place, self.comfy, self.data = place, Comfy(url) if url else None, data
        self.plan = Plan(**read_json(place / "run" / "plan.json"))
        self.about = about.read(self.plan.about)
        # A trainer that is handed the whole length and counts from zero does not know when it is done.
        self.ends_it = bool(self.about.goes_on and self.about.goes_on.counts_from == "zero" and self.about.goes_on.hands == "whole")
        self.card = card.lock(data)
        self._answered = 0.0
        self.tries = place.parts[-2:] == state.TRY.parts

    def stay(self) -> None:
        while True:
            self._have_the_card()
            why, who = self._one_part()
            if why in ("done", "failed"):
                return
            if why == "eased":
                continue
            run = state.load(self.place).run
            state.change_run(self.place, state="paused" if why == "person" else "waiting", why=why, who=who, step=run.resume_step, lost=max(0, run.step - run.resume_step))
            if why == "person":
                return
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
        guest = card.biggest_guest()
        state.change_run(self.place, part=part, resume=resume, resume_step=step, step=step, lost=0)
        why = who = ""
        log = hearing.log_of(self.place, part)
        for command in trainers.commands(self.plan, self.place, part, resume, step):
            code, why, who = self._run(command, part, step, log)
            if why or code:
                break
        # Free before the end is told: whoever begins anew at once would hear that another program has it.
        self.card.leave()
        final = trainers.seen(self.plan, self.place, part)
        self._note(final)
        run = state.load(self.place).run
        # An exit code alone is no proof: the file of the last step has to be there.
        if (why == "enough" or final.ended == "finished" or not why and not code) and run.versions and run.versions[-1].step >= self.plan.total:
            state.change_run(self.place, state="done", why="", who="", step=self.plan.total)
            self._remember(run)
            return "done", ""
        if why in ("person", "drawing", "game"):
            return why, who
        # Linux ends the largest program without a word when main memory is full, and this is the code of it.
        trouble, again = self._trouble(final, log, spilled=why == "spilled", killed=code == -9 and not why), self._once_more()
        if trouble.code == "training_out_of_memory" and not run.versions and not run.resume:
            if guest[1] > _HELD:
                trouble = Trouble("training_card_held", again, who=guest[0], taken=round(guest[1] / 1024, 1))
            elif self._ease(run):
                return "eased", ""
            elif given_up := state.given_up(run.eased):
                # With other programs closed the same training may fit all the same.
                trouble = Trouble("training_out_of_memory_anyway", Repair("train_ways", again.given), again, **trouble.facts, eased=given_up)
        state.change_run(self.place, state="failed", trouble=trouble.told("en"), failed_at=run.step)
        return "failed", ""

    def _run(self, command: trainers.Command, part: int, begins: int, log: Path) -> tuple[int, str, str]:
        """One program until it ends, or until something is reason enough to end it."""
        state.change_run(self.place, why="preparing" if command.does == "prepare" else "")
        with open(log, "ab") as out:
            process = subprocess.Popen(command.words, cwd=command.folder, env=trainers.environment(**command.environment), stdin=subprocess.DEVNULL, stdout=out, stderr=out, **_apart())
            with _Tied(process) as tied:
                watch, pace, looked, why, who, full, failed = card.Watch(tied.pids), Pace(), 0.0, "", "", 0, 0.0
                while process.poll() is None and not why:
                    time.sleep(_TICK)
                    seen = trainers.seen(self.plan, self.place, part)
                    self._note(replace(seen, seconds_per_step=seen.seconds_per_step or pace.at(seen.step, time.monotonic())))
                    failed = (failed or time.monotonic()) if seen.ended == "failed" else 0.0
                    if self.ends_it and begins and seen.step >= self.plan.total and self._may_end(seen, part):
                        why = "enough"
                    elif seen.error == "not a number" or failed and time.monotonic() - failed > _TO_GO:
                        why = "broken"
                    elif (order := self._order()) in ("pause", "aside"):
                        why = "person" if order == "pause" else "drawing"
                    elif self._drawing():
                        why = "drawing"
                    elif time.monotonic() - looked > 8:
                        looked = time.monotonic()
                        held = card.held(tied.pids())
                        full = full + 1 if seen.step >= begins + 3 and held.spilled > _SPILLED + self._put_there() else 0
                        if held.on_card > (run := state.load(self.place).run).mib:
                            run = state.change_run(self.place, mib=held.on_card).run
                        if full > 1 and not run.versions and not run.resume:
                            why = "spilled"
                        elif who := watch.newcomer():
                            why = "game"
                if why:
                    self._let_go(tied, part, why)
                process.wait()
                return process.returncode, why, who

    def _may_end(self, seen: Seen, part: int) -> bool:
        """The file of the last step is there, or the trainer saves it when it is asked to stop."""
        return bool(seen.versions) and seen.versions[-1][0] >= self.plan.total or trainers.ask_to_stop(self.plan, self.place, part)

    def _let_go(self, tied: _Tied, part: int, why: str) -> None:
        if why not in ("broken", "spilled") and trainers.ask_to_stop(self.plan, self.place, part):
            slow = self.about.stops and self.about.stops.waits == "epoch"
            run = state.load(self.place).run
            try:
                tied.process.wait(_TO_SAVE if not slow else _TO_SAVE_ASIDE if why != "person" else _TO_SAVE + self.plan.look * run.seconds_per_step)
                return
            except subprocess.TimeoutExpired:
                pass
        tied.end()

    def _put_there(self) -> float:
        """Megabytes of the model that wait in main memory because the plan says so, or the trainer by itself: they may show in the same figure."""
        hands = trainers.connect(self.about)
        if hasattr(hands, "put_there"):
            return hands.put_there(self.plan)
        blocks = recipes.bases().get(self.plan.base, {}).get("blocks")
        sizes = [Path(file).stat().st_size for file in self.plan.files.values() if Path(file).is_file()]
        return max(sizes, default=0) / 2**20 * self.plan.values.get("blocks_out", 0) / blocks if blocks else 0

    def _ease(self, run: state.Run) -> bool:
        """One step down the ladder. What this copy does not know, or what would change nothing, is passed over."""
        for rung, change in enumerate(self.plan.ladder[run.rung:], run.rung + 1):
            now = self.plan.values
            if "batch" in change:
                # As many pictures count for one step as before, so the length stays the same.
                change = {**change, "gather": now.get("gather", 1) * now.get("batch", 1) // change["batch"]}
            less = [name for name, value in change.items() if name != "gather" and (value > now.get(name, 0) if name == "blocks_out" else value < now.get(name, 0) if name in ("batch", "resolution") else value != now.get(name))]
            if less and all(handing.takes(trainers.begin(self.plan, self.place, run.part), name, change[name]) for name in less):
                self.plan = replace(self.plan, values={**now, **change})
                write_json(self.place / "run" / "plan.json", asdict(self.plan))
                # Pictures prepared for another size would be taken for the right ones.
                shutil.rmtree(self.place / "run" / "prepared", ignore_errors=True)
                state.change_run(self.place, eased=(*run.eased, change), rung=rung, step=0, mib=0, seconds_per_step=0)
                return True
        return False

    def _remember(self, run: state.Run) -> None:
        if run.seconds_per_step and not run.rehearsal:
            measured.remember(self.data / "training", {
                "trainer": self.plan.trainer, "version": self.plan.version, "house": self.plan.house, "base": self.plan.base, "card": run.card, "gb": run.card_gb, **measured.shape(self.plan.values),
                "steps": run.step, "seconds": run.seconds_per_step, "mib": run.mib, "whole": not self.tries, "date": f"{datetime.now().astimezone():%Y-%m-%d}",
            })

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
        watch, quiet_since = card.Watch(), time.monotonic()
        while time.monotonic() - quiet_since < _QUIET_FOR:
            time.sleep(_TICK)
            order = self._order()
            if order in ("pause", "go"):
                return order == "go"
            if order == "aside" or self._drawing() or (why == "game" and watch.still_there(who)):
                quiet_since = time.monotonic()
        return True

    def _once_more(self) -> Repair:
        return Repair("train_try" if self.tries else "train_run", {"training": state.load(self.place).id})

    def _trouble(self, seen: Seen, log: Path, spilled: bool, killed: bool) -> Trouble:
        kind, line, last = hearing.wrong(f"{hearing.tail(log)}\n{seen.error}")
        kind = "training_out_of_memory" if spilled else "training_main_memory_full" if killed else kind
        again, run = self._once_more(), state.load(self.place).run
        ways_out = [Repair(_REPAIRS[kind], again.given)] if kind in _REPAIRS else [again]
        if kind in ("training_failed", "training_silent") and not run.learnt:
            ways_out.append(Repair("train_ways", again.given))
            if run.step == run.failed_at:
                kind, ways_out = f"{kind}_again", ways_out[::-1]
        return Trouble(kind, *ways_out, name=self.plan.name, detail=line, last=last, log=str(log))


def _apart() -> dict[str, Any]:
    """On Windows it waits until it is tied, elsewhere it leads a group of its own."""
    return {"creationflags": subprocess.CREATE_NO_WINDOW | 0x4} if os.name == "nt" else {"start_new_session": True}


class _Tied:
    """If this process ends, however it ends, the trainer and all it began end too and the card is free."""

    def __init__(self, process: subprocess.Popen) -> None:
        self.process, self.job = process, None

    def __enter__(self) -> _Tied:
        if os.name == "nt":
            from ..poster import Job

            self.job = Job()
            self.job.adopt(self.process)
        return self

    def __exit__(self, *_: object) -> None:
        if self.job:
            self.job.close()
        elif self.process.poll() is None:
            self.end()

    def pids(self) -> set[int]:
        if self.job:
            return card.in_job(self.job._handle)
        return {int(path.name) for path in Path("/proc").glob("[0-9]*") if _group(int(path.name)) == self.process.pid}

    def end(self) -> None:
        if self.job:
            self.job.kill()
        else:
            try:
                os.killpg(self.process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass


def _group(pid: int) -> int:
    try:
        return os.getpgid(pid)
    except OSError:
        return 0


if __name__ == "__main__":
    here = Path(sys.argv[1])
    alone = Lock(here / "keeper.lock")
    if alone.take(3):
        Keeper(here, sys.argv[2], Path(sys.argv[3])).stay()
