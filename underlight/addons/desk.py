from __future__ import annotations

from typing import Annotated, Any

from ..hub import Answer, Call, Trouble, events, jobs, near, operation, places, settings, sheets
from . import loading, outside
from .finding import AddOn, found

_ADDON = "Its id, from list_addons."


@operation(doors=("page",))
def list_addons(call: Call) -> Answer:
    """What can be added that draws on somebody else's computer and costs money there."""
    return Answer({"addons": [_told(call, addon) for addon in found().values()]})


@operation(doors=("page",), writes=True)
def switch_addon(call: Call, addon: Annotated[str, _ADDON], on: Annotated[bool, "On or off."]) -> Answer:
    """Switch an add-on on or off. Nothing has to be started again."""
    its = _find(addon)
    if on:
        loading.turn_on(its)
    elif loading.is_on(its.id):
        if going := next((job for job in jobs.everywhere() if job.away), None):
            raise Trouble("addon_busy", sheet=sheets.read(call, going.sheet).title)
        loading.turn_off(its.id)
    wanted = [id for id in _wanted(call) if id != its.id] + ([its.id] if on else [])
    settings.change(call, "addons", on=wanted)
    events.tell("addons")
    return Answer(_told(call, its))


@operation(doors=("page",), writes=True)
def forget_addon(call: Call, addon: Annotated[str, _ADDON]) -> Answer:
    """Take away everything an add-on keeps for itself on this computer, such as a key. Works while it is off too."""
    its = _find(addon)
    outside.forget(call, its.id)
    events.tell("addons")
    return Answer(_told(call, its))


def open_door(server: Any) -> None:
    from aiohttp import web

    from ..hub import http_door

    here = places.inside()
    loading.begin(_wanted(Call("en", "page", here, None)))

    @server.routes.get("/underlight/addon/{addon}/{path:.+}")
    @http_door.ours
    async def part(request: web.Request) -> web.StreamResponse:
        its = loading.folder_of(request.match_info["addon"])
        page = its and (its.folder / "page").resolve()
        path = page and (page / request.match_info["path"]).resolve()
        if not path or not path.is_relative_to(page) or not path.is_file():
            raise web.HTTPNotFound()
        kind = {".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml"}.get(path.suffix)
        if kind is None:
            raise web.HTTPNotFound()
        return web.FileResponse(path, headers={"Content-Type": kind, "Cache-Control": "no-cache"})


def _wanted(call: Call) -> list[str]:
    chosen = settings.read(call).get("addons", {}).get("on", [])
    return [id for id in chosen if isinstance(id, str)] if isinstance(chosen, list) else []


def _find(addon: str) -> AddOn:
    here = found()
    if addon not in here:
        raise Trouble("unknown_addon", given=addon, nearest=", ".join(near(addon, here)) or "-")
    return here[addon]


def _told(call: Call, addon: AddOn) -> dict[str, Any]:
    try:
        words = addon.words(call.language)
    except (OSError, ValueError):
        words = {}  # switching it on says what is wrong with them

    def its(name: str, instead: str = "") -> str:
        return words.get(f"addon.{addon.id}.{name}", instead)

    return {
        "id": addon.id, "on": loading.is_on(addon.id), "cards": loading.cards_of(addon.id), "name": its("name", addon.id), "line": its("line"),
        "keeps": its("keeps") if outside.keeps(call, addon.id) else "", "terms": addon.about.get("terms", ""),
        **({"more": {"say": its("more", addon.about["more"]), "page": addon.about["more"]}} if "more" in addon.about else {}),
    }
