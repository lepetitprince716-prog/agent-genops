from __future__ import annotations

from collections import Counter
from typing import Annotated, Any

from ..hub import Answer, Call, Next, Trouble, operation, settings
from ..machine import shown, summary
from .model_list import bundle, files
from .model_list import styles as styles_on
from .choosing import RUNS, fit, fit_said
from .folders import free, home, index, missing
from .ready import SPARE, Plan, begin, described, plan, told_size

LIKES = ("drawing", "photograph", "material", "painterly", "watercolour", "ink", "pencil", "flat", "print", "storybook", "retro", "lettering")
_FOR = {
    "krea2-turbo": {"photograph", "material"},
    "anima-turbo": {"drawing", "flat", "ink", "pencil"},
    "moss-turbo": {"painterly", "watercolour", "print", "storybook", "lettering", "retro"},
}
_INSTEAD = {"krea2-turbo": ("moss-turbo",), "moss-turbo": ("anima-turbo",), "anima-turbo": ()}
MOST_STYLES = 3


@operation(doors=("page",))
def propose_setup(call: Call, likes: Annotated[list[str], f"What the pictures the person picked show, one word per picture and trait: {', '.join(LIKES)}."] = []) -> Answer:
    """Read the computer and propose one base model and a few styles, with the reason for each and the total size."""
    votes = Counter(like for like in likes if like in LIKES)
    base, reason = _base(call, votes)
    chosen = _styles(call, base, votes)
    wanted = [base, *(style["id"] for style in chosen)]
    planned = plan(call, wanted)
    known = index(call, {file["folder"] for name in wanted for file in files(name)})
    folder = planned.folder if planned.items else home(call, files(base)[0]["folder"])
    result = {
        "computer": summary(call),
        "base": {**described(call, bundle(base), known), **_cost(planned, base), "why": reason, "runs": fit(call, base) in RUNS, "fits": fit_said(call, base)},
        "styles": [{**described(call, style, known), **_cost(planned, style["id"]), "why": _liked(call, set(style["likes"]) & set(votes)) or call.say("models.why.goes_with")} for style in chosen],
        "download_bytes": planned.download, "bytes_on_this_computer": planned.here, "folder": shown(folder), "free_bytes": free(folder), "spare_bytes": SPARE,
    }
    return Answer(result, Next("start_setup", {"base": base, "styles": [style["id"] for style in chosen]}))


@operation(doors=("page",), writes=True)
def start_setup(
    call: Call,
    base: Annotated[str, "The base model from propose_setup."],
    styles: Annotated[list[str], "The styles the person kept."] = [],
) -> Answer:
    """Get the base model and then the styles. The first picture can be drawn as soon as the base is in the task's `arrived`."""
    allowed = [style["id"] for style in styles_on(base)]
    for style in styles:
        if style not in allowed:
            raise Trouble("style_of_another_model", style=style, name=bundle(base).get("name", base), nearest=", ".join(allowed))
    wanted = [base, *styles]
    task = begin(call, wanted)
    settings.change(call, "models", base=base, styles=styles, wanted=wanted)
    if task is None:
        return Answer({"ready": True, "base": base}, Next("list_cards", {}, call.say("models.next.draw")))
    return Answer({"ready": False, "base": base, "task": task.id, "size": told_size(task.total)}, Next("wait", {"id": task.id}, call.say("models.next.wait")))


def _base(call: Call, votes: Counter[str]) -> tuple[str, str]:
    if not votes:
        return "anima-turbo", call.say("models.why.first")
    score = {model: sum(votes[like] for like in likes) for model, likes in _FOR.items()}
    first = max(score, key=lambda model: score[model])
    mixed = score[first] * 2 <= sum(score.values())
    if mixed:
        first = "moss-turbo"
    options = [_here_already(call, model) for model in (first, *_INSTEAD[first])]
    able = [model for model in options if fit(call, model) in RUNS and _has_room(call, model)] or ["anima-turbo"]
    base = next((model for model in able if fit(call, model) == "good"), able[0])
    if base != options[0]:
        return base, call.say("models.why.less_room" if fit(call, first) == "good" else "models.why.smaller", name=bundle(base)["name"])
    return base, call.say("models.why.all_round") if mixed else _liked(call, _FOR[first] & set(votes))


def _here_already(call: Call, model: str) -> str:
    """Somebody who has the model that does the same is not made to load this one."""
    other = bundle(model).get("instead", "")
    return other if other and missing(call, model) and not missing(call, other) else model


def _styles(call: Call, base: str, votes: Counter[str]) -> list[dict[str, Any]]:
    def liked(style: dict[str, Any]) -> int:
        return sum(votes[like] for like in style["likes"])

    open_to_all = [style for style in styles_on(base) if not any("login" in file for file in files(style["id"])) or not missing(call, style["id"])]
    ranked = sorted(open_to_all, key=liked, reverse=True)
    return [style for place, style in enumerate(ranked[:MOST_STYLES]) if place < MOST_STYLES - 1 or liked(style)]


def _has_room(call: Call, model: str) -> bool:
    planned = plan(call, [model])
    needed = sum(item.to_write for item in planned.items)
    return not needed or free(planned.folder) >= needed + SPARE


def _cost(planned: Plan, name: str) -> dict[str, int]:
    """What this one still has to download, and the room it takes. A file that another ComfyUI on this computer has costs neither."""
    own = [item for item in planned.items if item.file["id"] in bundle(name)["files"]]
    return {"bytes_to_download": sum(item.to_download for item in own), "bytes_to_write": sum(item.to_write for item in own)}


def _liked(call: Call, likes: set[str]) -> str:
    joint = "、" if call.language in ("zh-Hans", "zh-Hant", "ja") else ", "
    return call.say("models.why.liked", likes=joint.join(call.say(f"models.like.{like}") for like in LIKES if like in likes)) if likes else ""
