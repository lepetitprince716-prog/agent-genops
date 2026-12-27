from __future__ import annotations

import base64
import io
import json
import math
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any

from ..hub import Answer, Call, Next, Repair, Trouble, clip_of, operation, path_of, saving, settings, sheets, texts, unseen, watching
from ..models import DownloadStopped, fetch_file, told_size
from .places import DRAWN, PAPERS, SHEET_EDGE, SHOWN, Place, place_of, places, things, wanted_dpi

PROFILE = "coated_fogra39"
ENLARGE, FACES = "enlarge", "face_and_hands"
_BLEED_ALSO = 1.02
_SMOOTH_DPI = 200
_ROUGH_EDGE = 7
_WHOLE = 0.98
"""A sliver along the edge is no cut that anybody has to hear of."""
_LOSS = 12
"""What a part of the picture costs that leaves out all it is about, in the coin of `compose.js`."""
_LANGUAGES = {"hans": "zh-Hans", "hant": "zh-Hant", "ja": "ja", "ko": "ko"}
_ONE_METRE = 0.0254 * 60 * 180 / math.pi
"""Dots per inch that a good eye just tells apart from a metre away: one minute of arc."""
CLIPS = ("mine", "mp4", "gif", "webp")
"""What a clip is saved as. The first keeps its words and settings inside."""
_saved: list[Path] = []


@operation(writes=True, offline=True)
def save_as(
    call: Call,
    sheet: Annotated[str, "Empty: the last one."] = "",
    version: Annotated[str, "Empty: the one on top."] = "",
    place: Annotated[str, "mine keeps words and settings inside, the others do not. web: whole, to post or send. Cut: 16:9, phone, banner, a4, 30x40cm. layers: a PSD. A clip: gif, webp."] = "mine",
    folder: Annotated[str, "Only one the person names: its full path. Else Pictures."] = "",
    number: Annotated[int, "One of several pictures."] = 0,
    cut_is_right: bool = False,
) -> Answer:
    """Save one file where the person finds it, prepared for its place."""
    from ..cards import on_top, selling

    paper = sheets.read(call, sheet)
    wanted = paper.version(version) if version else on_top(paper)
    clip = None if number else clip_of(call, wanted)
    goes = _known("mine" if clip and place in CLIPS else place)
    source = clip or path_of(call, paper.id, wanted.id, number)
    chosen = folder or settings.read(call).get("saving", {}).get("folder", "")
    target = Path(chosen).expanduser() if chosen else saving.pictures_folder()
    if not target.is_absolute():
        raise Trouble("folder_unclear", given=folder)
    again = {"sheet": paper.id, "version": wanted.id, "place": place, "number": number}
    try:
        target.mkdir(parents=not chosen, exist_ok=True)
        if clip:
            (ending, body), told = _film(clip, place), {}
        elif goes.kind == "mine":
            ending, body, told = ".png", source.read_bytes() if source.suffix.lower() == ".png" else _png(source), {}
        else:
            from ..poster import one_browser

            with one_browser():
                if call.door == "chat" and not cut_is_right and goes.target and (first := _before_it_is_cut(call, paper, wanted, number, goes)):
                    return Answer(first, Next("save_as", {**{name: value for name, value in again.items() if value}, **({"folder": folder} if folder else {}), "cut_is_right": True}, call.say("export.next.if_right")))
                ending, body, told = _made(call, paper, wanted, number, goes, again)
        saved = saving.write_new(target, _name(call, paper, wanted, number, goes), ending, body)
    except OSError as error:
        elsewhere = saving.pictures_folder() if target != saving.pictures_folder() else call.places.output / "saved"
        raise Trouble("cannot_save", Repair("save_as", {**again, "folder": str(elsewhere)}), folder=str(target), detail=error.strerror or type(error).__name__) from None
    on_the_page = {"clip" if clip else "place": place} if clip or goes.id in SHOWN or goes.kind in ("paper", *DRAWN) else {}
    settings.change(call, "saving", **on_the_page, **({"folder": str(target)} if folder and call.door == "page" else {}))
    _saved.append(saved)
    bigger = {"card": ENLARGE, "sheet": paper.id, "settings": {"picture": wanted.id}} if told.get("soft") and _can_enlarge() else None
    following = _bigger(call, paper, wanted, bigger) if bigger and call.door == "chat" else None if watching.in_front() else Next("open_desk", {"sheet": paper.id}, call.say("hub.next.show_person"))
    if call.door == "page":
        return Answer({"file": str(saved), **told})
    told |= {"may_it_be_sold": selling.of(call, paper, wanted)}
    if call.door != "chat":
        return Answer({"file": str(saved), **told})
    return Answer({"saved": saved.name, "file": str(saved), **told, **watching.address(call), "tell_the_person": call.say("export.tell", name=saved.name, folder=_called(call, target))}, following)


def _called(call: Call, folder: Path) -> str:
    """What the person sees written on it."""
    return call.say("export.pictures_folder") if folder == saving.pictures_folder() else folder.name or str(folder)


def _before_it_is_cut(call: Call, paper: sheets.Sheet, version: sheets.Version, number: int, goes: Place) -> dict[str, Any] | None:
    """Files that turned out wrong stay in the person's folder, so an AI sees a cut before there is one."""
    picture, layout = _laid_out(call, paper, version, number, goes)
    facts = _what_became(call, paper, version, number, goes, picture, layout)
    return {"saved": "nothing yet", **facts, "you_see": "how the file would look"} if "pictures" in facts else None


def _bigger(call: Call, paper: sheets.Sheet, version: sheets.Version, given: dict[str, Any]) -> Next:
    if small := _small_faces(call, paper.id, version.id):
        return Next("make", {**given, "card": FACES}, call.say("export.next.faces_first", count=small))
    return Next("make", given, call.say("export.next.bigger"))


def _small_faces(call: Call, sheet: str, version: str) -> int:
    from ..cards import shelf

    if FACES not in shelf.cards():
        return 0
    from ..finish import small_faces

    return small_faces(call, sheet, version)


@operation(doors=("page",), writes=True)
def show_save(
    call: Call,
    sheet: Annotated[str, "Which sheet."],
    version: Annotated[str, "Which version."] = "",
    place: Annotated[str, "Where it goes. Empty tells the places and which was used last."] = "",
    number: Annotated[int, "One of several pictures."] = 0,
    at: Annotated[list[float], "Where the person put the frame: along and down, each from 0 to 1."] = [],  # noqa: B006
) -> Answer:
    """What will be saved, before it is saved: the picture with the part that goes out, its size, and how sharp it is there. Without a place only what there is to choose from, at once."""
    known = settings.read(call).get("saving", {})
    goes = place_of(place or known.get("place", "")) or places()["mine"]
    paper = sheets.read(call, sheet)
    wanted = paper.version(version)
    if goes.id in DRAWN and not _own(call, wanted, goes.id):
        goes = places()["mine"]
    folder = Path(known["folder"]) if known.get("folder") else saving.pictures_folder()
    told: dict[str, Any] = {
        "colours": wanted.card == "flat_colours", "apart": wanted.card == "into_layers", "place": goes.id, "kind": goes.kind, "places": [_shape(places()[name]) for name in (*SHOWN, *(name for name in DRAWN if _own(call, wanted, name)))], "folder": str(folder), "folder_name": _called(call, folder),
        "enlarge": ENLARGE if _can_enlarge() else "", "things": things(), "way": goes.way, "round": bool(goes.target and goes.target.shape == "circle"),
    }
    if place and goes.id in DRAWN:
        lines = _own(call, wanted, "clear")
        seen = _jpeg(_small(_on_white(_opened(str(lines), lines.stat().st_mtime_ns, lines.stat().st_size))), 88)
        return Answer({**told, "picture": "data:image/jpeg;base64," + base64.b64encode(seen).decode(), "window": None, "only_places": False})
    if not place or goes.target is None:
        return Answer({**told, **_as_it_is(call, paper, wanted, number, goes), "picture": "", "window": None, "only_places": not place})
    if at:
        _keep_place(call, _key(paper, wanted, number, goes), at)
    from ..poster import one_browser

    with one_browser():
        picture, layout = _laid_out(call, paper, wanted, number, goes)
        return Answer({**told, **_sharp(goes, picture, layout), "lettered": layout.composition is not None, "left": round(layout.left(), 2), **_seen(call, picture, layout, goes)})


def _as_it_is(call: Call, paper: sheets.Sheet, version: sheets.Version, number: int, goes: Place) -> dict[str, Any]:
    """The size and the kind of a file that is not cut."""
    from PIL import Image

    if goes.kind not in ("mine", "web"):
        return {}
    try:
        with Image.open(path_of(call, paper.id, version.id, number)) as image:
            clear = goes.kind == "mine" or "A" in image.getbands() and image.getchannel("A").getextrema()[0] < 255
            return {"pixels": image.size, "format": "PNG" if clear else "JPG"}
    except OSError:
        return {}


@operation(doors=("page",), writes=True)
def show_saved(call: Call, file: Annotated[str, "A file that was saved just now."]) -> Answer:
    """Open the folder on this computer's screen with the saved file marked."""
    path = next((known for known in _saved if str(known) == file and known.is_file()), None)
    if path is None:
        raise Trouble("saved_file_gone", name=Path(file).name)
    saving.show_marked(path)
    return Answer({"file": str(path)})


def _film(clip: Path, place: str) -> tuple[str, bytes]:
    from ..moving import film

    made = {"mine": lambda: clip.read_bytes(), "gif": lambda: film.as_gif(clip), "webp": lambda: film.as_webp(clip)}.get(place, lambda: film.without_words(clip))
    kind = {"mine": clip.suffix, "gif": ".gif", "webp": ".webp"}.get(place, ".mp4")
    return kind, made()


def can_be_shown(file: Path) -> None:
    """`show_saved` opens only the folder of what was saved here."""
    _saved.append(file)


def _known(place: str) -> Place:
    goes = place_of(place)
    if goes is None:
        raise Trouble("not_a_choice", argument="place", given=place, choices=", ".join([*places(), "16:9", "30x40cm", "4x6in", "round 5cm", "a3 photo", "a4 sheet"]))
    return goes


def _own(call: Call, version: sheets.Version, name: str) -> Path | None:
    files = (call.places.output / piece.file for piece in version.pieces if piece.file.endswith(DRAWN[name]))
    return next((file for file in files if file.is_file()), None)


def _shape(place: Place) -> dict[str, Any]:
    wide, high = (place.target.width, place.target.height) if place.target else (0, 0)
    return {"id": place.id, "kind": place.kind, "wide": wide, "high": high}


def _can_enlarge() -> bool:
    from ..cards import shelf

    return ENLARGE in shelf.cards()


def _name(call: Call, paper: sheets.Sheet, version: sheets.Version, number: int, goes: Place) -> str:
    """A poster is called after its title, and a picture after the idea its sheet began with: the last small change says nothing of what is on it. Others are not told the idea, only what the file is for."""
    composition, before = _composition(version, number), version
    while goes.clean and not composition and before.source:
        # A poster that was made larger is still called after its title.
        before = paper.version(before.source)
        composition = _composition(before, 1)
    title = next((block["words"] for block in composition["blocks"] if block["role"] == "title"), "") if composition else ""
    if not goes.clean:
        return saving.name_from(title or _own_scene(version) or paper.title or version.idea)
    if goes.kind == "web":
        return saving.name_from(title or call.say("export.layer.picture"))
    # The place is named in the language of the title, because an AI's own door may speak another one.
    language = _LANGUAGES.get(composition["script"], call.language) if composition else call.language
    return saving.name_from(f"{title or call.say('export.layer.picture')} {texts.say(language, f'export.place.{goes.id}') if goes.id in SHOWN else goes.target.en}")


def _own_scene(version: sheets.Version) -> str:
    """The same person somewhere else is a picture of its own, and its words tell all of it."""
    from ..cards import shelf

    known = shelf.cards().get(version.card)
    return version.idea if known and "cast" in known.takes.values() else ""


def _composition(version: sheets.Version, number: int) -> dict[str, Any] | None:
    from ..poster import CARD

    shown = version.settings.get("poster", {}).get("shown", []) if version.card == CARD else []
    return shown[max(number, 1) - 1] if len(shown) >= max(number, 1) else None


def _key(paper: sheets.Sheet, version: sheets.Version, number: int, goes: Place) -> str:
    return f"{paper.id}/{version.id}/{number}/{goes.id}"


def _keep_place(call: Call, key: str, at: list[float]) -> None:
    cuts = settings.read(call).get("saving", {}).get("cuts", {})
    cuts.pop(key, None)
    settings.change(call, "saving", cuts=dict([*cuts.items(), (key, [round(min(max(float(side), 0), 1), 4) for side in at[:2]])][-60:]))


def _picture(call: Call, paper: sheets.Sheet, version: sheets.Version, number: int, composition: Mapping[str, Any] | None) -> Any:
    """The picture as eight-bit sRGB. With words on it that we set, the picture below them."""
    from ..poster import before_letters

    bare = before_letters(paper, version) if composition else version
    path = path_of(call, paper.id, bare.id, 0 if composition else number)
    changed = path.stat()
    return _opened(str(path), changed.st_mtime_ns, changed.st_size)


@lru_cache(maxsize=2)
def _opened(path: str, _changed: int, _size: int) -> Any:
    import numpy as np
    from PIL import Image, ImageCms

    from ..circle import pixels
    from .files import srgb_profile

    read = pixels.read(Path(path))
    values = read.values
    if values.dtype != np.uint8:
        values = np.rint(values.astype(np.float32) / read.most * 255).astype(np.uint8)
    grey = values.shape[2] < 3
    if grey:
        values = np.concatenate([np.repeat(values[..., :1], 3, axis=2), values[..., 1:]], axis=2)
    if read.profile:
        try:
            profile = ImageCms.ImageCmsProfile(io.BytesIO(read.profile))
            space = profile.profile.xcolor_space.strip()
            if (space == "RGB" or space == "GRAY" and grey) and "sRGB" not in ImageCms.getProfileDescription(profile):
                seen = Image.fromarray(values[..., 0] if space == "GRAY" else values[..., :3])
                colours = ImageCms.profileToProfile(seen, profile, ImageCms.ImageCmsProfile(io.BytesIO(srgb_profile())), renderingIntent=ImageCms.Intent.RELATIVE_COLORIMETRIC, outputMode="RGB")
                values = np.concatenate([np.asarray(colours), values[..., 3:]], axis=2)
        except (OSError, ImageCms.PyCMSError):
            pass
    values.flags.writeable = False
    return values


def _on_white(picture: Any) -> Any:
    import numpy as np

    if picture.shape[2] == 3:
        return picture
    cover = picture[..., 3:].astype(np.uint16)
    return ((picture[..., :3] * cover + 255 * (255 - cover) + 127) // 255).astype(np.uint8)


def _laid_out(call: Call, paper: sheets.Sheet, version: sheets.Version, number: int, goes: Place) -> tuple[Any, Any]:
    from .cut import cut, whole, with_faces

    composition = _composition(version, number)
    picture = _on_white(_picture(call, paper, version, number, composition))
    height, width = picture.shape[:2]
    layout = whole(width, height, composition)
    if goes.target is None or goes.way == "sheet":
        return picture, layout
    wide, high = goes.target.size_for(*(round(side) for side in layout.size))
    at = settings.read(call).get("saving", {}).get("cuts", {}).get(_key(paper, version, number, goes))
    about = _about(picture)
    ink = _ink(call, composition, picture) if composition else []
    return picture, cut(
        layout, wide / high, with_faces(about.weight, _faces(call, picture)), ink=ink, at=tuple(at) if at else None, spare_paper=about.paper, printed=about.printed,
        set_anew=lambda windows, papered: _set_anew(call, picture, composition, windows, papered, wide / high, chosen=bool(at)),
    )


@dataclass(frozen=True)
class _About:
    """What a picture is about. `weight` says where, `figure` is that part alone, `printed` the part inside the bare edge of a print, in shares."""

    picture: Any
    weight: Any
    figure: Any
    paper: str
    printed: tuple[float, float, float, float]


_abouts: dict[int, _About] = {}
_seen_faces: dict[int, tuple[Any, tuple[tuple[float, float, float, float], ...]]] = {}


def _faces(call: Call, picture: Any) -> tuple[tuple[float, float, float, float], ...]:
    """Where the faces are, in shares, or nothing while what finds them is not here."""
    known = _seen_faces.get(id(picture))
    if known is None or known[0] is not picture:
        try:
            from ..finish import faces
            found = tuple(map(tuple, faces(_small(picture).astype("float32") / 255, call) or ()))
        except ImportError:  # without torch
            found = ()
        _seen_faces.clear()
        known = _seen_faces[id(picture)] = picture, found
    return known[1]




def _about(picture: Any) -> _About:
    import numpy as np

    from ..poster import scene

    known = _abouts.get(id(picture))
    if known is None:
        read = scene.read_scene(_small(picture).astype(np.float32) / 255)
        grid = read["grid"]
        figure, rough = (np.array(grid[name]).reshape(grid["rows"], grid["columns"]) for name in ("figure", "rough"))
        # Smoke stands out as well, but what the picture is about has hard edges and seldom lies along the border.
        down, along = (np.minimum(2 * np.sin(np.pi * (np.arange(count) + 0.5) / count), 1) for count in figure.shape)
        weight = figure ** 2 * (0.1 + rough / max(float(rough.max()), 1e-6)) * down[:, None] * along + 1e-5
        # The edge of a print is rough, so a cut inside it stays a little away from it. The frame is told in tenths: closer than one to the end there is no edge.
        ends = (0, 1000), (0, read["tall"]), (1000, 1000), (read["tall"], read["tall"])
        printed = tuple((end if abs(side - end) < 0.1 else side - _ROUGH_EDGE if end else side + _ROUGH_EDGE) / long for side, (end, long) in zip(read["frame"], ends))
        known = _About(picture, weight, figure, read["inks"]["paper"], printed)
        _abouts.clear()
        _abouts[id(picture)] = known
    return known


def _small(picture: Any, side: int = 1200) -> Any:
    import numpy as np
    from PIL import Image

    if max(picture.shape[:2]) <= side:
        return picture
    image = Image.fromarray(picture)
    image.thumbnail((side, side))
    return np.asarray(image)


_inks: dict[str, list[tuple[float, float, float, float]]] = {}


def _ink(call: Call, composition: Mapping[str, Any], picture: Any) -> list[tuple[float, float, float, float]]:
    """Where the ink of the words lies. The browser is asked once for each poster."""
    key = json.dumps(composition, sort_keys=True)
    if key not in _inks:
        _inks[key] = [_reach(one, 1) for one in _letters(call, composition, 1, picture)]
        if len(_inks) > 32:
            _inks.pop(next(iter(_inks)))
    return _inks[key]


def _reach(letters: Any, scale: float) -> tuple[float, float, float, float]:
    import numpy as np

    rows, columns = np.nonzero(letters.cover.max(axis=1) > 40)[0], np.nonzero(letters.cover.max(axis=0) > 40)[0]
    if not len(rows):
        return letters.x / scale, letters.y / scale, letters.x / scale, letters.y / scale
    return (letters.x + columns[0]) / scale, (letters.y + rows[0]) / scale, (letters.x + columns[-1] + 1) / scale, (letters.y + rows[-1] + 1) / scale


def _letters(call: Call, composition: Mapping[str, Any], scale: float, picture: Any, part: tuple[float, float, float, float] = (0, 0, 1, 1)) -> list[Any]:
    import numpy as np

    from ..poster import BrowserNotFound, flat_figure, getting, letters

    getting.here(call, composition["script"], {block["voice"] for block in composition["blocks"]})
    figure = None
    if any(block.get("behind") for block in composition["blocks"]):
        figure = flat_figure(_part(_small(picture, 2000), part).astype(np.float32) / 255)
    try:
        return letters(composition, getting.folder(call), scale, figure=figure)
    except BrowserNotFound:
        raise Trouble("browser_missing") from None


def _part(picture: Any, part: tuple[float, float, float, float]) -> Any:
    height, width = picture.shape[:2]
    left, top, right, bottom = part
    return picture[round(top * height):round(bottom * height), round(left * width):round(right * width)]


_Box = tuple[float, float, float, float]


def _set_anew(call: Call, picture: Any, composition: Mapping[str, Any], windows: Mapping[_Box, float], papered: Mapping[_Box, float], aspect: float, chosen: bool = False) -> tuple[_Box, dict[str, Any]] | None:
    """The words on the best of the parts that may go out, or on coloured paper beside or below the picture. `chosen` says that the person picked the part.
    A poster that stands on paper already keeps its colour, and the picture stays whole on it."""
    from .cut import LYING, in_the_corner

    asked = json.dumps([[block["role"], block["words"]] for block in composition["blocks"]], ensure_ascii=False)
    parts = [(window, (0.0, 0.0), _LOSS * lost) for window, lost in windows.items()]
    on_paper, corners, cornered, strip = [], [], in_the_corner(composition), composition["look"] == "spine"
    for part, lost in papered.items() if not chosen else ():
        tall = 1000 * (part[3] - part[1]) * picture.shape[0] / ((part[2] - part[0]) * picture.shape[1])
        beside, below = (tall * aspect, tall), (1000, 1000 / aspect)
        if (cornered or strip) and lost == 0:
            corners = [(part, (wide, wide / aspect), 0.0) for wide in (1330, 1400, 1480, 1560) if 1.2 * tall < wide / aspect < 1.85 * tall]
        fits = [sheet for sheet in ((beside, below) if aspect > LYING else (below, beside)) if sheet[0] * sheet[1] > 1.14 * 1000 * tall]
        if fits and (composition["paper"] or fits[0] == (beside if aspect > LYING else below)):
            on_paper.append((part, fits[0], _LOSS * lost))
    if cornered:
        on_paper = corners + on_paper
    kept = [one for one in on_paper if one[2] == 0] if composition["paper"] else []
    for tries in filter(None, (kept if cornered else kept[:1], on_paper if composition["paper"] else [], corners, parts + on_paper)):
        found = _anew(call.places.data / "fonts", _Kept(picture), asked, composition["look"], composition["voice"], composition["script"], composition["paper"], tuple(tries))
        if found:
            return found[0], _with_its_inks(found[1], composition)
    return None


def _with_its_inks(made: dict[str, Any], was: Mapping[str, Any]) -> dict[str, Any]:
    """On the same paper every line keeps its colour too."""
    inks = {block["role"]: block["ink"] for block in was["blocks"]} if was["paper"] and made["paper"] == was["paper"] else {}
    return {**made, "blocks": [{**block, "ink": inks.get(block["role"], block["ink"])} for block in made["blocks"]]}


class _Kept:
    """An array that a cache can hold on to. Two are the same when they are the same array."""

    def __init__(self, array: Any) -> None:
        self.array = array

    def __hash__(self) -> int:
        return id(self.array)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, _Kept) and self.array is other.array


@lru_cache(maxsize=16)
def _anew(fonts: Path, picture: _Kept, asked: str, look: str, voice: str, script: str, paper: str, parts: tuple[tuple[_Box, tuple[float, float], float], ...]) -> tuple[_Box, dict[str, Any]] | None:
    import numpy as np
    from PIL import Image

    from ..poster import compositions, propose_for, read_scene

    words: dict[str, str] = {role: "" for role in ("title", "line", "when", "where", "by")}
    for role, said in json.loads(asked):
        words[role] = f"{words[role]}\n{said}" if words[role] else said
    figure, small, tries = Image.fromarray(_about(picture.array).figure.astype(np.float32)), _small(picture.array, 1600), []
    for part, sheet, cost in parts:
        seen = _part(small, part).astype(np.float32) / 255
        box = [min(max(share, 0), 1) * figure.size[n % 2] for n, share in enumerate(part)]
        own = np.asarray(figure.resize((seen.shape[1], seen.shape[0]), Image.Resampling.BILINEAR, box=box))
        tries.append({"scene": read_scene(seen, figure=own), "sheet": sheet if sheet[0] else None, "like": look, "cost": cost})
    found = propose_for(tries, words, fonts, voice=voice, paper=paper, language=_LANGUAGES.get(script, "en"))
    return (parts[found[0]][0], compositions.read([found[1]])[0]) if found else None


def _sharp(goes: Place, picture: Any, layout: Any) -> dict[str, Any]:
    if goes.kind == "shape":
        return {"size": list(_own_pixels(picture, layout)), "unit": "px", "set_anew": layout.set_anew, "soft": False}
    wide, high = goes.target.size_for(*(round(side) for side in layout.size))
    if goes.way == "sheet":
        return _on_sheet(goes, picture, layout, wide, high)
    pixels = picture.shape[1] * layout.share()
    if goes.kind == "screen":
        return {"size": [int(wide), int(high)], "unit": "px", "set_anew": layout.set_anew, "soft": bool(pixels < wide * 0.8), "times": round(wide / pixels, 1)}
    dpi, needed = pixels / (wide / 25.4), wanted_dpi(goes.target)
    ratio = high / wide
    fine = [name for name in PAPERS if pixels / (sorted((places()[name].target.width, places()[name].target.height), reverse=ratio < 1)[0] / 25.4) >= wanted_dpi(places()[name].target)]
    long = pixels / 220 * 2.54
    return {
        "size": [wide, high], "unit": "mm", "set_anew": layout.set_anew, "dots": round(dpi), "soft": bool(dpi < needed * 0.95), "times": round(needed / dpi, 1),
        "clear_m": math.ceil(_ONE_METRE / dpi * 10) / 10, "sharp_paper": fine[-1] if fine else "", "sharp_cm": [round(long, 1), round(long * ratio, 1)],
    }


def _own_pixels(picture: Any, layout: Any) -> tuple[int, int]:
    scale = picture.shape[1] / (layout.picture[2] - layout.picture[0])
    return round(layout.size[0] * scale), round(layout.size[1] * scale)


def _on_sheet(goes: Place, picture: Any, layout: Any, wide: float, high: float) -> dict[str, Any]:
    """The whole picture, as large as a copier can print it."""
    each = min((wide - 2 * SHEET_EDGE) / layout.size[0], (high - 2 * SHEET_EDGE) / layout.size[1])
    printed = [round(side * each, 1) for side in layout.size]
    dpi, needed = picture.shape[1] * layout.share() / (printed[0] / 25.4), wanted_dpi(goes.target)
    return {
        "size": [wide, high], "unit": "mm", "set_anew": False, "dots": round(dpi), "soft": bool(dpi < needed * 0.95), "times": round(needed / dpi, 1), "clear_m": math.ceil(_ONE_METRE / dpi * 10) / 10,
        "sharp_paper": "", "sharp_cm": [round(side / 10 * min(dpi / 220, 1), 1) for side in printed], "picture_mm": printed,
    }


def _with_letters(call: Call, picture: Any, layout: Any, size: tuple[int, int] | None = None) -> tuple[Any, float, list[Any]]:
    from .cut import ground

    seen, scale, _ = ground(picture, layout, size)
    if layout.composition is None:
        return seen, scale, []
    part = _window(layout) if layout.set_anew else (0, 0, 1, 1)
    return seen, scale, [_moved(one, layout, scale) for one in _letters(call, layout.composition, scale, picture, part)]


def _window(layout: Any) -> tuple[float, float, float, float]:
    left, top, right, bottom = layout.picture
    wide, high = right - left, bottom - top
    return -left / wide, -top / high, (layout.size[0] - left) / wide, (layout.size[1] - top) / high


def _moved(one: Any, layout: Any, scale: float) -> Any:
    from dataclasses import replace

    return replace(one, x=one.x - round(layout.frame[0] * scale), y=one.y - round(layout.frame[1] * scale))


def _flat(call: Call, picture: Any, layout: Any, size: tuple[int, int] | None) -> Any:
    from ..poster import lay_over

    seen, _, letters = _with_letters(call, picture, layout, size)
    for one in letters:
        lay_over(seen, one)
    return seen


def _seen(call: Call, picture: Any, layout: Any, goes: Place) -> dict[str, Any]:
    """A small picture of the whole, and which part of it goes out. When the words were set again or stand on more paper, only what goes out."""
    from dataclasses import replace

    from .cut import whole

    full = whole(picture.shape[1], picture.shape[0], layout.composition)
    inside = not layout.set_anew and all(a >= b - 1 if n < 2 else a <= b + 1 for n, (a, b) in enumerate(zip(layout.frame, full.frame)))
    shown = replace(full, picture=layout.picture) if inside else layout
    small = _view(call, picture, shown)
    pressed = goes.kind == "paper" and goes.way == "press"
    printed = pressed and (profile := _profile_here(call)) is not None
    if printed:
        small = _as_printed(small, profile)
    wide, high = full.size
    left, top, right, bottom = layout.frame
    return {
        "picture": "data:image/jpeg;base64," + base64.b64encode(_jpeg(small, 88)).decode(), "printed": printed, "fetches": told_size(_listed()["bytes"]) if pressed and not printed else "", "at": layout.at, "room": layout.room,
        "window": [left / wide, top / high, (right - left) / wide, (bottom - top) / high] if inside else None,
    }


def _view(call: Call, picture: Any, layout: Any) -> Any:
    share = 1100 / max(layout.size)
    return _flat(call, picture, layout, (max(1, round(layout.size[0] * share)), max(1, round(layout.size[1] * share))))


def _for_an_ai(call: Call, picture: Any, layout: Any) -> str:
    """Where an AI can see what was saved, when it is not simply the picture it knows. Nothing while ComfyUI is closed."""
    try:
        import folder_paths
    except ImportError:
        return ""
    import hashlib

    body = _jpeg(_view(call, picture, layout), 88)
    folder = Path(folder_paths.get_temp_directory())
    folder.mkdir(parents=True, exist_ok=True)
    name = f"underlight-saved-{hashlib.sha256(body).hexdigest()[:12]}.jpg"
    (folder / name).write_bytes(body)
    return f"/api/view?filename={name}&type=temp"


def _as_printed(picture: Any, profile: Path) -> Any:
    import numpy as np

    from .inks import proof

    return np.rint(proof(picture, profile).picture[..., :3] * 255).astype(np.uint8)


def _made(call: Call, paper: sheets.Sheet, version: sheets.Version, number: int, goes: Place, again: dict[str, Any]) -> tuple[str, bytes, dict[str, Any]]:
    if goes.kind == "web":
        picture = _picture(call, paper, version, number, None)
        if picture.shape[2] == 4 and picture[..., 3].min() < 255:
            return ".png", _clean_png(picture), {}
        return ".jpg", _jpeg(_on_white(picture), 95), {}
    if goes.kind == "layers":
        from ..drawings import layers_file

        own = layers_file(call, version) or next((call.places.output / piece.file for piece in version.pieces if piece.file.lower().endswith(".psd")), None)
        return ".psd", own.read_bytes() if own and own.is_file() else _layered(call, paper, version, number), {}
    if goes.id in DRAWN:
        own = _own(call, version, goes.id)
        if own is None:
            raise Trouble("not_a_choice", argument="place", given=goes.id, choices=", ".join(name for name in places() if name not in DRAWN))
        return own.suffix, own.read_bytes(), {}
    picture, layout = _laid_out(call, paper, version, number, goes)
    told, facts = _sharp(goes, picture, layout), _what_became(call, paper, version, number, goes, picture, layout)
    if goes.kind == "shape":
        return ".jpg", _jpeg(_flat(call, picture, layout, None), 95), facts
    if goes.kind == "screen":
        return ".jpg", _jpeg(_flat(call, picture, layout, (int(goes.target.width), int(goes.target.height))), 95), facts
    if goes.way == "photo":
        dots = _dots(picture, layout, told["size"][0])
        return ".jpg", _jpeg(_flat(call, picture, layout, tuple(round(side / 25.4 * dots) for side in told["size"])), 95, dots), {**facts, "print": f"RGB, {dots} dots per inch, no bleed"}
    if goes.way == "sheet":
        return ".pdf", _sheet(call, picture, layout, told), {**facts, "print": f"RGB, the whole picture with {SHEET_EDGE} mm white around it. Print it at 100 %"}
    profile = _profile(call, min(call.patience, 40) - 5)
    if profile is None:
        raise Trouble("colours_unreachable", Repair("save_as", again), host="registry.color.org")
    body = _printed(call, picture, layout, goes, profile)
    return ".pdf", body, {**facts, "print": f"CMYK {_listed()['registered_as']}, {goes.target.bleed_mm:g} mm bleed, cut marks" + (", the round cut as a line in the spot colour CutContour" if goes.target.shape == "circle" else "")}


def _what_became(call: Call, paper: sheets.Sheet, version: sheets.Version, number: int, goes: Place, picture: Any, layout: Any) -> dict[str, Any]:
    told = _sharp(goes, picture, layout)
    facts: dict[str, Any] = {"size": f"{told['size'][0]:g} x {told['size'][1]:g} {told['unit']}"}
    if layout.set_anew:
        facts["words"] = "set again for this shape"
        if (was := _composition(version, number)) and was["paper"] != layout.paper:
            facts["paper"] = f"{layout.paper or 'none'} under the words instead of {was['paper'] or 'none'}"
    if layout.left() < _WHOLE:
        facts["cut"] = f"{layout.left():.0%} of the picture is on it"
    if call.door != "page" and (layout.set_anew or "cut" in facts) and (view := _for_an_ai(call, picture, layout)):
        facts |= {"you_see": "what was saved", "pictures": [{"path": view}]}
    if told["soft"]:
        facts["soft"] = f"needs {told['times']} times as many pixels" + (f"; sharp up to {told['sharp_cm'][0]} x {told['sharp_cm'][1]} cm" if goes.kind == "paper" else "")
    return facts


def _dots(picture: Any, layout: Any, wide: float) -> int:
    """Those the picture has, within what a printer makes use of."""
    return round(min(max(picture.shape[1] * layout.share() / (wide / 25.4), _SMOOTH_DPI), 600))


def _sheet(call: Call, picture: Any, layout: Any, told: dict[str, Any]) -> bytes:
    import numpy as np

    from .files import srgb_profile
    from .pdf import pdf_bytes

    dots = _dots(picture, layout, told["picture_mm"][0])
    page, inner = (tuple(round(side / 25.4 * dots) for side in sides) for sides in (told["size"], told["picture_mm"]))
    paper = np.full((page[1], page[0], 3), 255, np.uint8)
    left, top = (page[0] - inner[0]) // 2, (page[1] - inner[1]) // 2
    paper[top:top + inner[1], left:left + inner[0]] = _flat(call, picture, layout, inner)
    box = (0, 0, *page)
    return pdf_bytes(paper, dots, box, box, srgb_profile(), 95)


def _printed(call: Call, picture: Any, layout: Any, goes: Place, profile: Path) -> bytes:
    import tempfile

    from .cut import ground
    from .press import Shape, press_pdf

    trim = goes.target.size_for(*(round(side) for side in layout.size))
    mm = trim[0] / layout.size[0]
    # A press shows few pixels as squares. Below this they are made finer first, softly.
    finer = tuple(round(side / 25.4 * _SMOOTH_DPI) for side in trim) if picture.shape[1] * layout.share() < trim[0] / 25.4 * _SMOOTH_DPI else None
    seen, _, edge = ground(picture, layout, finer, goes.target.bleed_mm / mm * _BLEED_ALSO)
    shapes = []
    if layout.composition:
        fine = min(600, 8000 / (max(trim) / 25.4)) / 25.4 * mm
        part = _window(layout) if layout.set_anew else (0, 0, 1, 1)
        rows = {block["words"]: max(row["size"] for row in block["rows"]) for block in layout.composition["blocks"] if block["rows"]}
        for one in _letters(call, layout.composition, fine, picture, part):
            x, y = one.x / fine - layout.frame[0], one.y / fine - layout.frame[1]
            shapes.append(Shape(one.cover, x * mm, y * mm, one.cover.shape[1] / fine * mm, one.cover.shape[0] / fine * mm, one.ink, rows.get(one.words, 100) * mm))
    with tempfile.TemporaryDirectory(dir=call.places.data) as folder:
        return press_pdf(Path(folder) / "page.pdf", seen, trim, goes.target.bleed_mm, profile, shapes, edge=edge, registered_as=_listed()["registered_as"], round_cut=goes.target.shape == "circle").read_bytes()


def _layered(call: Call, paper: sheets.Sheet, version: sheets.Version, number: int) -> bytes:
    """The picture and each line of words, each on a layer with a name. What the picture was before may show what was taken out of it, so it stays here."""
    import tempfile

    import numpy as np

    from ..layers import Layer, write_psd
    from .files import srgb_profile

    composition = _composition(version, number)
    picture = _picture(call, paper, version, number, composition)
    from .cut import whole

    layout = whole(picture.shape[1], picture.shape[0], composition)
    layers = []
    seen, _, letters = _with_letters(call, picture, layout)
    height, width = seen.shape[:2]
    if layout.paper:
        sheet = np.empty((height, width, 4), np.uint8)
        sheet[:] = [*(int(layout.paper[at:at + 2], 16) for at in (1, 3, 5)), 255]
        layers.append(Layer(call.say("export.layer.paper"), sheet))
        scale = picture.shape[1] / 1000
        layers.append(Layer(call.say("export.layer.picture"), _opaque(picture), round(layout.picture[0] * scale), round(layout.picture[1] * scale)))
    else:
        layers.append(Layer(call.say("export.layer.picture"), _opaque(picture)))
    for one in letters:
        ink = np.empty((*one.cover.shape, 4), np.uint8)
        ink[..., :3] = [int(one.ink[at:at + 2], 16) for at in (1, 3, 5)]
        ink[..., 3] = one.cover
        layers.append(Layer(" ".join(one.words.split())[:60], ink, one.x, one.y))
    with tempfile.TemporaryDirectory(dir=call.places.data) as folder:
        path = Path(folder) / "layers.psd"
        write_psd(path, (width, height), layers, icc=srgb_profile())
        return path.read_bytes()


def _opaque(picture: Any) -> Any:
    import numpy as np

    return unseen.without_hidden(picture) if picture.shape[2] == 4 else np.dstack([picture, np.full(picture.shape[:2], 255, np.uint8)])


def _listed() -> dict[str, Any]:
    known = json.loads(Path(__file__).with_name("profiles.json").read_text(encoding="utf-8"))["profiles"]
    return next(one for one in known if one["id"] == PROFILE)


def _profile_path(call: Call) -> Path:
    return call.places.data / "profiles" / _listed()["url"].rsplit("/", 1)[1]


def _profile_here(call: Call) -> Path | None:
    path = _profile_path(call)
    return path if path.is_file() and path.stat().st_size == _listed()["bytes"] else None


def _profile(call: Call, seconds: float) -> Path | None:
    """The printing profile, fetched when somebody first saves for a press. Nothing when it does not come in time."""
    from ..hub import tasks

    if here := _profile_here(call):
        return here
    one, path = _listed(), _profile_path(call)
    going = next((task for task in tasks.recent("profile") if task.state == "running"), None)
    going = going or tasks.start(call, "profile", lambda progress: _fetch(one, path, progress), total=one["bytes"], said={"text": "export.fetching"})
    return path if tasks.wait(going.id, seconds).state == "done" else None


def _fetch(one: dict[str, Any], path: Path, progress: Any) -> dict[str, Any]:
    try:
        fetch_file({"name": path.name, "bytes": one["bytes"], "sha256": one["sha256"], "sources": [{"host": "registry.color.org", "url": one["url"]}]}, path, lambda done, _doing: progress.at(done))
    except DownloadStopped:
        raise Trouble("colours_unreachable", host="registry.color.org") from None
    return {}


def _jpeg(picture: Any, quality: int, dots: int = 0) -> bytes:
    from PIL import Image

    from .files import srgb_profile

    out = io.BytesIO()
    Image.fromarray(picture).save(out, "JPEG", quality=quality, subsampling=0, optimize=True, icc_profile=srgb_profile(), **({"dpi": (dots, dots)} if dots else {}))
    return out.getvalue()


def _clean_png(picture: Any) -> bytes:
    from PIL import Image

    out = io.BytesIO()
    Image.fromarray(unseen.without_hidden(picture)).save(out, "PNG")
    return out.getvalue()


def _png(source: Path) -> bytes:
    from PIL import Image

    out = io.BytesIO()
    with Image.open(source) as image:
        image.save(out, "PNG")
    return out.getvalue()
