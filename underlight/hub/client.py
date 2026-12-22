from __future__ import annotations

import json
from typing import Any

from . import operations, places, texts
from .call import Call, Door
from .comfy import Comfy


class Desk:
    """The desk as seen from another process: through ComfyUI while it runs, on our own while it is closed."""

    def __init__(self, door: Door, language: str = "en") -> None:
        self.door, self.language = door, texts.nearest(language)

    def do(self, name: str, given: dict[str, Any]) -> dict[str, Any]:
        comfy = self.running()
        if comfy is not None and name != "open_desk":
            return comfy.post(f"/underlight/do/{name}?language={self.language}", given, timeout=90, headers={"X-Underlight-Door": self.door})
        last = places.last_start()
        here = last.places if last else places.guessed()
        return operations.run(name, given, Call(self.language, self.door, here, comfy))

    def running(self) -> Comfy | None:
        last = places.last_start()
        if last is None:
            return None
        comfy = Comfy(last.url)
        try:
            comfy.get("/underlight/operations", timeout=3)
        except Exception:
            return None
        return comfy

    def picture(self, path: str) -> tuple[bytes, str]:
        comfy = self.running()
        return (comfy.bytes(path), "image/webp") if comfy else (b"", "")


def plain(answer: dict[str, Any]) -> str:
    """An answer as an AI reads it: the facts, then the one next step."""
    if not answer["ok"]:
        trouble = answer["trouble"]
        lines = [f"{trouble['code']}: {trouble['say']}"]
        lines += [f"REPAIR: {r['do']}({_given(r['with'])}) - {r['say']}" for r in trouble["repairs"]]
        return "\n".join(lines)
    lines = [json.dumps(answer["result"], ensure_ascii=False, indent=1)]
    if following := answer["next"]:
        lines.append(f"NEXT: {following['do']}({_given(following['with'])}) - {following['say']}")
    return "\n".join(lines)


def _given(given: dict[str, Any]) -> str:
    return ", ".join(f"{name}={json.dumps(value, ensure_ascii=False)}" for name, value in given.items())
