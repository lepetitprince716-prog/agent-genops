"""The page to look at: what each card was given beside what came of it, and the seconds as `card.json` takes them."""
from __future__ import annotations

import json
import shutil
from html import escape
from pathlib import Path
from typing import Any

from . import notes
from .given import CARDS

_STYLE = """
body { margin: 0; padding: 40px; background: #1d1d1b; color: #eee; font: 17px/1.5 system-ui, sans-serif }
section { margin: 0 0 72px }
h2 { margin: 0 0 4px; font-size: 24px }
p { margin: 0 0 12px; max-width: 80ch }
a { color: inherit }
.red { color: #ff8b7a }
.row { display: flex; flex-wrap: wrap; gap: 20px; align-items: flex-start }
figure { margin: 0; flex: 1 1 560px; max-width: 1100px }
figure.given { flex: 0 1 420px }
img, video { width: 100%; display: block; background: #777 }
figcaption { margin-top: 6px }
pre { overflow: auto; font-size: 15px }
"""
_SHOWN = {".png", ".webp", ".jpg", ".jpeg", ".gif"}
_FILMS = {".mp4", ".webm"}


def write(out: Path, cards: list[dict[str, Any]], known: dict[tuple[str, str, str], dict[str, Any]]) -> Path:
    names = {card["id"]: card for card in cards}
    order = [*names]
    visits = sorted((note for note in known.values() if note["door"] == "chat"), key=lambda note: order.index(note["card"]) if note["card"] in names else len(order))
    others: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for note in known.values():
        if note["door"] != "chat":
            others.setdefault((note["card"], note["choice"]), []).append(note)
    done, red = sum(note["state"] == "done" for note in visits), sum(note["state"] == "failed" for note in known.values())
    missing = sum(note["state"] == "missing" for note in visits)
    others_sent = sum(not note.get("same", True) for note in known.values())
    title = f"{done} drawn, {red} failed, {missing} without their models" + f", {others_sent} sent as another job" * bool(others_sent)
    body = [_visit(out, names.get(note["card"], {}), note, others.get((note["card"], note["choice"]), [])) for note in visits]
    seconds = json.dumps(notes.for_cards(known.values()), indent=1)
    path = out / "index.html"
    path.write_text(f'<!doctype html><meta charset="utf-8"><title>{title}</title><style>{_STYLE}</style><h1>{title}</h1>{"".join(body)}<h2>For card.json</h2><pre>{escape(seconds)}</pre>', encoding="utf-8")
    return path


def _visit(out: Path, card: dict[str, Any], note: dict[str, Any], others: list[dict[str, Any]]) -> str:
    model = next((model["name"] for model in card.get("models", ()) if model["id"] == note["choice"]), note["choice"])
    said = [f"<h2>{escape(' · '.join(filter(None, (card.get('name', note['card']), model))))}</h2>"]
    if note["state"] == "missing":
        return f"<section>{said[0]}<p>{escape(lacks(note))}</p></section>"
    said.append(f"<p>{escape(note.get('idea', ''))}</p>")
    if note.get("words"):
        said.append(f'<p lang="en">{escape(note["words"])}</p>')
    said.append(f"<p>{escape(_told(note))}</p>" if "first" in note else "")
    said += [f'<p class="red">{escape(_WRONG[fault])}</p>' for fault in note.get("wrong", ())]
    said += [_trouble(one) for one in (note, *others) if one["state"] == "failed"]
    said += [f'<p{"" if one["same"] else " class=red"}>{escape(_beside(one))}</p>' for one in others if "same" in one]
    said += [f"<p>{escape('For this picture the page begins with another model: ' + one['begins_with'])}</p>" for one in others if one.get("begins_with")]
    figures = [_figure(_brought(out, file), "given", "Given") for file in note.get("brought", ())]
    if any(one["door"] == "page" for one in others):
        figures.append(_figure(f"pictures/{'-'.join(filter(None, (note['card'], note['choice'])))}-page.png", "given", "The page before its button is pressed"))
    figures += [_figure(file, "", "") for file in (*note.get("pictures", ()), *note.get("next_pictures", ()))]
    figures += [_figure(file, "", f"Drawn from the {one['door']}") for one in others for file in one.get("pictures", ())]
    return f'<section>{"".join(said)}<div class="row">{"".join(figures)}</div></section>'


def lacks(note: dict[str, Any]) -> str:
    if "lacks" not in note:
        return note["trouble"]["say"]
    size = f"{note['lacks'] / 1e9:.1f} GB" if note["lacks"] >= 1e9 else f"{note['lacks'] / 1e6:.0f} MB"
    return f"Not here yet: {size}"


_WRONG = {"empty": "There is nothing on it.", "same_as_input": "It is the picture that was given, unchanged.", "stands_still": "Nothing moves in it."}


def _told(note: dict[str, Any]) -> str:
    parts = [f"First {note['first']} s", f"next {note['next']} s" if "next" in note else "", f"up to {note['card_gb']} GB in use of {note['on_gb']}" if note.get("card_gb") else ""]
    asked, came = note.get("asked"), next((one["size"] for one in note.get("seen", ()) if "size" in one), None)
    parts.append(f"asked for {asked[0]} x {asked[1]}, came {came[0]} x {came[1]}" if asked and came and asked != came else f"{came[0]} x {came[1]}" if came else "")
    return ", ".join(filter(None, parts)) + f". {note['on']}" * bool(note["on"])


def _beside(note: dict[str, Any]) -> str:
    return f"The {note['door']} sends the same job." if note["same"] else f"The {note['door']} sends another job: " + "; ".join(note["differs"])


def _trouble(note: dict[str, Any]) -> str:
    return f'<p class="red">{escape(note["door"])}: {escape(note["trouble"].get("say") or note["trouble"]["code"])}</p><pre>{escape(json.dumps(note["trouble"], ensure_ascii=False, indent=1))}</pre>'


def _brought(out: Path, file: str) -> str:
    name = "pictures/given-" + file.replace("/", "-")
    (out / name).parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(CARDS / file, out / name)
    return name


def _figure(file: str, kind: str, says: str) -> str:
    its = Path(file).suffix
    address = escape(file, quote=True)
    shown = f'<img src="{address}" alt="" loading="lazy">' if its in _SHOWN else f'<video src="{address}" controls loop muted></video>' if its in _FILMS else f'<a href="{address}">{escape(Path(file).name)}</a>'
    return f'<figure class="{kind}">{shown}<figcaption>{escape(says)}</figcaption></figure>'
