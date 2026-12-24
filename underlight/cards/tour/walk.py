"""Every card once on the desk that runs now, through the chat, the page and ComfyUI's editor.

    python -m underlight.cards.tour [card ...]      or, from inside ComfyUI: python custom_nodes/<this pack>/cards/tour

Leaves one line for each visit in tour.jsonl and everything to look at in index.html. Broken off, it goes on where it was.
"""
from __future__ import annotations

import argparse
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from ...hub import Comfy, places
from . import given, notes, report, same, seen
from .browser import Browser
from .chat import ChatDoor, Drawn
from .desk import Desk, Failed, PersonDraws
from .editor import EditorDoor
from .page import PageDoor, would_run

STAND_IN = "UnderlightStandIn"
DOORS = ("chat", "page", "editor")


def main() -> int:
    asked = _asked()
    start = places.last_start()
    if not start or not Comfy(start.url).has_underlight():
        print("No desk is running. Start ComfyUI first.")
        return 2
    desk = Desk(start, (asked.out or start.places.output / "underlight" / "tour").resolve())
    desk.out.mkdir(parents=True, exist_ok=True)
    desk.put_away()
    try:
        with desk:
            return _walk(desk, asked)
    except PersonDraws:
        print("Somebody is drawing, so the tour stops here. The same call goes on where it was.")
        return 3
    except KeyboardInterrupt:
        print("Broken off. The same call goes on where it was.")
        return 3
    finally:
        desk.put_away()
        print(report.write(desk.out, desk.cards(), notes.read(desk.out)))


def _asked() -> argparse.Namespace:
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("cards", nargs="*", help="only these")
    ask.add_argument("--all", action="store_true", help="every choice whose models are here, not only the one that is offered first")
    ask.add_argument("--anew", action="store_true", help="also what was visited before")
    ask.add_argument("--doors", nargs="+", choices=DOORS, default=DOORS, help="the page and the editor send their job as far as the queue, where it is compared with the one of the chat, which draws")
    ask.add_argument("--each", action="store_true", help="the page and the editor draw too")
    ask.add_argument("--browser", default="", help="the browser for the page and the editor, when none is found by itself")
    ask.add_argument("--out", type=Path, help="where the notes and pictures go; else output/underlight/tour in ComfyUI")
    return ask.parse_args()


def _walk(desk: Desk, asked: argparse.Namespace) -> int:
    cards = desk.cards()
    if unknown := set(asked.cards) - {card["id"] for card in cards}:
        print(f"no such card: {', '.join(sorted(unknown))}. There are {', '.join(card['id'] for card in cards)}")
        return 2
    chosen = [card for card in cards if card["id"] in (asked.cards or [card["id"]]) and given.has(card["id"])]
    before = {} if asked.anew else notes.read(desk.out)
    stood_in = bool(desk.comfy.get(f"/object_info/{STAND_IN}"))
    doors = {"chat", *asked.doors}
    red, chat, browser = 0, ChatDoor(desk), Browser(asked.browser) if len(doors) > 1 else None
    try:
        for card, model in _visits(chosen, asked.all):
            name = model["id"] if model else ""
            # The page and the editor are tried with the choice that is offered first.
            wanted = [door for door in DOORS if door in doors and (door == "chat" or name in ("", card["model"]) and not (door == "editor" and given.of(card["id"]).do))]
            if all(before.get((card["id"], name, door), {}).get("state") == "done" for door in wanted):
                continue
            desk.heed()
            # A model may have come or gone since the walk began.
            model = model and next(one for now in desk.cards() if now["id"] == card["id"] for one in now["models"] if one["id"] == name)
            head = {"card": card["id"], "choice": name, "draws": card.get("opens") or card["id"], "on": desk.card, "on_gb": desk.card_gb, "when": time.strftime("%Y-%m-%d %H:%M"), **({"stood_in": True} if stood_in else {})}
            if model and model["lacks"]:
                told = [{"door": "chat", "state": "missing", "lacks": model["fetch"] or model["lacks"]}]
            else:
                told = _visit(desk, chat, browser, card, name, wanted, asked.each)
            for note in told:
                note = {**head, **note}
                notes.write(desk.out, note)
                red += note["state"] == "failed" or not note.get("same", True)
                print(_line(note), flush=True)
            desk.put_away()
    finally:
        chat.close()
        if browser:
            browser.close()
    return 1 if red else 0


def _visit(desk: Desk, chat: ChatDoor, browser: Browser | None, card: dict[str, Any], choice: str, doors: list[str], each: bool) -> Iterator[dict[str, Any]]:
    """The page goes first, while nothing has been drawn on the sheet that both begin with."""
    gets = given.of(card["id"])
    name = "-".join(filter(None, (card["id"], choice)))
    try:
        ground = chat.prepare(gets)
    except Failed as failed:
        yield {"door": "chat", **_failed(failed)}
        return
    order = {} if gets.do else chat.order(card, choice, gets, *ground)
    page: dict[str, Any] = {}
    if browser and "page" in doors:
        page = {"door": "page", "state": "done"}
        try:
            page |= PageDoor(desk, browser).visit(card, gets, ground[2], name, each)
            if (begins := page["sent"].get("model")) and begins != choice:
                page["begins_with"] = begins
            if not gets.do:
                page["job"] = would_run(desk, page["sent"], order, ground[0])
        except Failed as failed:
            page |= _failed(failed)
    note = _by_chat(desk, chat, card, name, gets, ground, order)
    yield {"door": "chat", **note}
    mine = same.kept(desk, note["sheet"], note["version"]) if note["state"] == "done" and not gets.do else None
    if page:
        job = page.pop("job", None)
        yield page | (same.told(desk, mine, job) if mine and job else {})
    if browser and mine and "editor" in doors:
        try:
            on_top = same.kept(desk, note["sheet"], desk.sheet(note["sheet"])["now"])
            its = EditorDoor(desk, browser).visit(note["sheet"], name, each)
            yield {"door": "editor", "state": "done", **same.told(desk, on_top, its), **{key: value for key, value in its.items() if key != "graph"}}
        except Failed as failed:
            yield {"door": "editor", **_failed(failed)}


def _failed(failed: Failed) -> dict[str, Any]:
    # A node pack that is not there is no fault. Like a model, it is named and not fetched.
    return {"state": "missing" if failed.wants("add_pack") else "failed", "trouble": failed.trouble}


def _visits(cards: list[dict[str, Any]], every: bool) -> Iterator[tuple[dict[str, Any], dict[str, Any] | None]]:
    for card in cards:
        models = [model for model in card["models"] if every or model["id"] == card["model"]]
        yield from ((card, model) for model in models or [None])


def _by_chat(desk: Desk, chat: ChatDoor, card: dict[str, Any], name: str, gets: given.Given, ground: tuple[str, dict[str, Any], dict[str, str]], order: dict[str, Any]) -> dict[str, Any]:
    note: dict[str, Any] = {"idea": gets.make.get("idea", ""), "words": gets.make.get("prompt", ""), "brought": list(gets.brings)}
    try:
        if gets.do:
            drawn = chat.save(gets, ground[2])
            return {**note, "state": "done", "first": drawn.seconds, "order": drawn.order, **_looked_at(desk, drawn, name, gets)}
        drawn = chat.draw(order)
        note |= {"first": drawn.seconds, "card_gb": drawn.card_gb, "order": drawn.order, "sheet": drawn.sheet, "version": drawn.version["id"], **_looked_at(desk, drawn, name, gets)}
        if any(setting["kind"] == "seed" for setting in card["settings"]):
            again = chat.draw({**drawn.order, "sheet": drawn.sheet})
        else:  # without a seed the same order is the same picture, which ComfyUI does not draw twice
            again = chat.draw(chat.order(card, order.get("model", ""), gets, *chat.prepare(gets)))
        return {**note, "state": "done", "next": again.seconds, "next_card_gb": again.card_gb, "next_pictures": desk.pieces(again.version, f"{name}-next")}
    except Failed as failed:
        return {**note, **_failed(failed)}


def _looked_at(desk: Desk, drawn: Drawn, name: str, gets: given.Given) -> dict[str, Any]:
    version = drawn.version
    files = [_beside(desk, Path(drawn.file))] if drawn.file else desk.pieces(version, name)
    lying = given.CARDS / gets.brings[0] if gets.brings else None
    results = [seen.facts(desk.out / file, lying) for file in files]
    settings = version["settings"]
    asked = {"asked": [settings["width"], settings["height"]]} if {"width", "height"} <= settings.keys() else {}
    return {"pictures": files, "seen": results, **asked, "wrong": sorted({fault for one in results for fault in ("empty", "same_as_input", "stands_still") if one.get(fault)})}


def _beside(desk: Desk, file: Path) -> str:
    return file.relative_to(desk.out).as_posix()


def _line(note: dict[str, Any]) -> str:
    what = " ".join(filter(None, (note["card"], note["choice"], note["door"] if note["door"] != "chat" else "")))
    if note["state"] == "missing":
        return f"-     {what}: {report.lacks(note)}"
    if note["state"] == "failed":
        return f"FAIL  {what}: {note['trouble'].get('say') or note['trouble']['code']}"
    if "same" in note or "first" not in note:
        return f"ok    {what}" if note.get("same", True) else f"OTHER {what}: {'; '.join(note['differs'])[:300]}"
    times = f"{note['first']} s" + (f", then {note['next']} s" if "next" in note else "")
    return f"{'LOOK ' if note['wrong'] else 'ok   '} {what}: {times}{', ' + ', '.join(note['wrong']) if note['wrong'] else ''}"


if __name__ == "__main__":
    sys.exit(main())
