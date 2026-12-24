from __future__ import annotations

import hashlib
import threading
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any

from ..cards import Taken, drawing, kind, loadable, not_here, on_top, shelf, timing
from ..hub import Answer, Call, Next, Repair, Trouble, events, jobs, operation, path_of, sheets
from ..models import index, missing, size_to_fetch, suits
from ..poster import CARD as LETTERING, before_letters, getting
from . import broken
from .broken import Damaged

if TYPE_CHECKING:
    import numpy as np
    from PIL import Image

    from .places import Place

CARD, ENLARGE = "face_and_hands", "enlarge"
MOST_PIXELS = 70_000_000
"""A picture of this size takes 2 GB of the computer's memory while it is worked on."""
SMALL_FACE, LARGE_FACE = 90, 170
"""Pixels across. Of 20 faces below 100 clear made 18 better, of 12 from 170 on it made 7 better, 3 were the same and 2 worse."""
"""Pixels across. A smaller one has no more than a few for each eye, and enlarging makes up the rest."""
_FRAMES = {"face": (255, 216, 74), "hand": (90, 220, 255), "eye": (255, 140, 200)}
_one_at_a_time = threading.Lock()


@operation()
def find_parts(
    call: Call,
    sheet: Annotated[str, "Empty: your last one."] = "",
    version: Annotated[str, "Empty: the one on top."] = "",
) -> Answer:
    """Find the faces and hands of a picture, numbered from left to right, before they are made clear or drawn anew. Look at them, and leave out what is good already."""
    paper = sheets.read(call, sheet)
    found = paper.version(version) if version else on_top(paper)
    picture = _opened(call, paper.id, before_letters(paper, found).id)
    seen = _seen(call, picture)
    from . import places

    chosen = [place for place in seen if place.part == "face"]
    told = {
        "sheet": paper.id, "version": found.id,
        "places": [_told(number, place, picture.width) for number, place in enumerate(seen, 1)],
        "ways": ways_of(call, CARD, "", picture.size),
    }
    if call.door == "page":
        return Answer(told)
    if large := [str(place["number"]) for place in told["places"] if "large" in place]:
        told["large"] = call.say("finish.large", numbers=", ".join(large))
    told |= {"you_see": call.say("finish.you_see" if seen else "finish.none"), "pictures": [{"path": _shown(picture, seen)}]}
    return Answer(told, Next("make", {"card": CARD, "sheet": paper.id, "settings": {"picture": found.id, "places": [place.told() for place in chosen or seen]}}, call.say("finish.next.make")) if seen else None)


def _told(number: int, place: Place, width: int) -> dict[str, Any]:
    pixels = round((place.box[2] - place.box[0]) * width)
    return {"number": number, **place.told(), "pixels": pixels, **({"large": True} if place.part == "face" and pixels >= LARGE_FACE else {})}


def _in_words(call: Call, given: Any) -> str:
    from . import places

    chosen = [place.part for place in places.read(given)]
    counts = [(part, chosen.count(part)) for part in ("face", "hand", "eye")]
    return call.say("finish.and").join(call.say(f"finish.{part}{'' if count == 1 else 's'}", count=count) for part, count in counts if count)


def _back(found: dict[str, Any]) -> list[dict[str, Any]] | None:
    from . import places

    try:
        return [place.told() for place in places.read(found["places"])]
    except (KeyError, TypeError, ValueError):
        return None


@kind("places", in_picture=True, back=_back, words=_in_words)
def _places(call: Call, paper: sheets.Sheet, name: str, given: Any) -> Taken:
    """The places somebody chose, or every face there is."""
    from . import places

    if given:
        try:
            chosen = places.read(given)
        except ValueError as wrong:
            raise Trouble("wrong_places", Repair("find_parts", {"sheet": paper.id}), why=str(wrong)) from None
    else:
        chosen = [place for place in _seen(call, _opened(call, paper.id, paper.now)) if place.part == "face"]
    if not chosen:
        raise Trouble("no_parts", Repair("mark_place", {"sheet": paper.id}))
    return Taken({name: [place.told() for place in chosen]}, {name: places.written(chosen)})


@kind("beneath")
def _beneath(call: Call, paper: sheets.Sheet, name: str, given: Any) -> Taken:
    """The picture on top. Of a poster it is the one under the words, and what is kept is the poster, so that its words are set anew on what comes out."""
    whole = paper.version(str(given)) if given else on_top(paper)
    bare = before_letters(paper, whole)
    if whole.card != LETTERING:
        return Taken({name: whole.id}, {name: loadable(call, paper.id, whole.id)}, whole.id, (whole.width, whole.height))
    if not given and bare.card == CARD and bare.source:  # another try begins where the last one did
        bare = paper.version(bare.source)
    _can_be_set(call, whole)
    return Taken({name: whole.id}, {name: loadable(call, paper.id, bare.id)}, bare.id, (bare.width, bare.height))


def _can_be_set(call: Call, poster: sheets.Version) -> None:
    for one in poster.settings["poster"]["shown"]:
        getting.here(call, one["script"], {block["voice"] for block in one["blocks"]})


@kind("larger")
def _larger(call: Call, paper: sheets.Sheet, name: str, given: Any) -> Taken:
    """A picture to enlarge: the version on top, or the one that was enlarged when it lies there already.
    Words set on it do not grow with it. What is kept is then the poster, so that its words are set anew on the larger picture."""
    version, poster = paper.version(str(given)) if given else on_top(paper), None
    while version.card in (ENLARGE, LETTERING) and version.source:
        poster = poster or (version if version.card == LETTERING else None)
        version = paper.version(version.source)
    if poster:
        _can_be_set(call, poster)
    if version.width * version.height * 4 > MOST_PIXELS:
        raise Trouble("large_enough", size=f"{version.width} x {version.height}")
    return Taken({name: (poster or version).id}, {name: loadable(call, paper.id, version.id)}, version.id, (version.width, version.height), choice=_material(call, paper.id, version.id))


def _poster_of(call: Call, sheet: str, version: str) -> sheets.Version | None:
    """The poster that this picture was made larger or clearer for."""
    paper = sheets.read(call, sheet)
    made = paper.version(version)
    poster = next((other for other in paper.versions if other.id == made.settings.get("picture")), None) if made.card in (ENLARGE, CARD) else None
    return poster if poster and poster.card == LETTERING else None


@jobs.follows
def sets_letters_again(call: Call, sheet: str, version: str) -> bool:
    return _poster_of(call, sheet, version) is not None


@jobs.after
def set_letters_again(call: Call, sheet: str, version: str) -> None:
    """Letters are drawn from their outlines and never mended or enlarged as a picture. So they are sharp at any size, and can still be changed."""
    if (poster := _poster_of(call, sheet, version)) is None:
        return
    try:
        drawing.draw(call, {"idea": poster.idea, "card": LETTERING, "sheet": sheet, "settings": {"picture": version, "poster": poster.settings["poster"]}}, ())
    except Trouble as trouble:
        told = trouble.told(call.language)
        sheets.change(call, sheet, version, trouble=told)
        events.tell("trouble", trouble=told)
    finally:
        jobs.expect(sheet, False)


def _material(call: Call, sheet: str, version: str) -> str:
    """Whether lines and flat colour are enlarged, or something with grain: a photo, paint, paper. The picture tells it itself, once the network that knows photos is here."""
    from . import parts

    lying = networks(call)
    if parts.MANNER not in lying:
        return ""
    colours = _colours(_opened(call, sheet, version))
    try:
        with _one_at_a_time:
            return "photo" if parts.is_grainy(colours) or parts.manner(colours, lying.__getitem__) == "photo" else "drawing"
    except Damaged as damaged:  # the next one who looks for a face is told; enlarging can do without
        broken.trouble(call, damaged.path)
        return ""


def _seen(call: Call, picture: Image.Image) -> list[Place]:
    from . import parts, places

    lying = networks(call)
    if len(lying) < len(parts.NAMES):
        if broken_one := next((name for name in parts.NAMES if name not in lying and broken.put_aside(call, name)), ""):
            raise broken.told(call, broken_one)
        card = shelf.card(CARD)
        choice = suits(call, card.choices)
        raise not_here(call, choice, missing(call, choice.model))
    colours = _colours(picture)
    try:
        with _one_at_a_time:
            return places.of(parts.find(colours, ("face", "hand"), lying.__getitem__))
    except Damaged as damaged:
        raise broken.trouble(call, damaged.path) from None


def networks(call: Call) -> dict[str, Path]:
    from . import parts

    known = index(call, ("detection",))["detection"]
    return {name: known[name.lower()][0][0] for name in parts.NAMES if name.lower() in known}


@operation(doors=("page",))
def ways_to_enlarge(call: Call, sheet: Annotated[str, "Which sheet."], version: Annotated[str, "Which version."]) -> Answer:
    """The picture that would be enlarged, and the models that can, with the time each takes here or what it would still have to fetch."""
    paper = sheets.read(call, sheet)
    taken = _larger(call, paper, "picture", version)
    faces = _faces(call, paper, taken.source)
    small = _small(paper, paper.version(taken.source), faces)
    largest = max(faces, key=lambda place: place.box[2] - place.box[0], default=None)
    whole = paper.version(taken.kept["picture"])
    return Answer({
        "version": whole.id, "source": taken.source, "width": whole.width, "height": whole.height, "most": MOST_PIXELS, "small_faces": small,
        "look_at": _eye(largest.box) if largest else _liveliest(call, paper.id, taken.source),
        "ways": ways_of(call, ENLARGE, taken.choice, taken.size),
    })


def _eye(face: tuple[float, float, float, float]) -> list[float]:
    """About where one eye lies: lashes and iris show best whether a picture became sharper."""
    left, top, right, bottom = face
    return [left + 0.28 * (right - left), top + 0.4 * (bottom - top)]


def _liveliest(call: Call, sheet: str, version: str) -> list[float]:
    """Where there is most to see in a picture without a face. An even sea or sky would show no difference."""
    import numpy as np

    try:
        picture = _opened(call, sheet, version).convert("L")
    except Trouble:
        return [0.5, 0.4]
    shares = 12
    small = np.asarray(picture.resize((shares * 32, shares * 32)), np.float32)
    turns = np.abs(np.diff(small, axis=0))[:, :-1] + np.abs(np.diff(small, axis=1))[:-1]
    turns = np.pad(turns, ((0, 1), (0, 1))).reshape(shares, 32, shares, 32).mean((1, 3))
    around = sum(np.roll(turns, (down, right), (0, 1)) for down in (-1, 0, 1) for right in (-1, 0, 1))[1:-1, 1:-1]
    if around.max() <= around.mean() * 1.05:
        return [0.5, 0.4]
    down, right = np.unravel_index(around.argmax(), around.shape)
    return [(int(right) + 1.5) / shares, (int(down) + 1.5) / shares]


def _faces(call: Call, paper: sheets.Sheet, version: str) -> list[Place]:
    try:
        return [place for place in _seen(call, _opened(call, paper.id, version)) if place.part == "face"]
    except Trouble:  # the networks are not here yet, and enlarging can do without
        return []


def small_faces(call: Call, sheet: str, version: str) -> int:
    """How many faces of this version are too small to be enlarged as they are. None are, once they were made clear, or while what finds them is not here."""
    paper = sheets.read(call, sheet)
    bare = before_letters(paper, paper.version(version))
    while bare.card == ENLARGE and bare.source:
        bare = before_letters(paper, paper.version(bare.source))
    try:
        return _small(paper, bare, _faces(call, paper, bare.id))
    except ImportError:  # without torch nothing is enlarged here either
        return 0


def _small(paper: sheets.Sheet, version: sheets.Version, faces: list[Place]) -> int:
    return 0 if _cleared(paper, version.id) else sum((place.box[2] - place.box[0]) * version.width < SMALL_FACE for place in faces)


def _cleared(paper: sheets.Sheet, version: str) -> bool:
    """Whether the faces were made clear on the way to this version."""
    its = paper.version(version)
    while its.card != CARD and its.source:
        its = paper.version(its.source)
    return its.card == CARD


def ways_of(call: Call, card_id: str, manner: str, size: tuple[int, int], **settings: Any) -> list[dict[str, Any]]:
    """The models of a card, which of them stands, and what each still has to fetch. `seconds` are those with these settings: of one place, or of the picture as large as it gets, when nobody says more."""
    card = shelf.card(card_id)
    stands = next((choice for choice in card.choices if choice.id == manner), None) or suits(call, card.choices)
    told = []
    for choice, known in zip(card.choices, shelf.told(call, card)["models"]):
        absent = missing(call, choice.model)
        seconds = 0 if absent else timing.expected(call, card, choice, {control.id: control.default for control in card.own_controls(choice)} | settings, size=size)
        its = {"id": choice.id, "name": known["name"], "fetch": size_to_fetch(call, choice.model) if absent else "", "stands": choice == stands, "seconds": seconds}
        told.append({**its, "dials": known.get("dials", [])} if call.door == "page" else {name: value for name, value in its.items() if value})
    return told


def _opened(call: Call, sheet: str, version: str) -> Image.Image:
    import numpy as np
    from PIL import Image, ImageOps

    with Image.open(path_of(call, sheet, version)) as opened:
        picture = ImageOps.exif_transpose(opened)
    if picture.mode.startswith("I"):  # sixteen bits of grey: Pillow makes white of all that is above 255
        picture = Image.fromarray(np.rint(np.asarray(picture, np.float32) / 257).astype(np.uint8))
    return picture.convert("RGB")


def _colours(picture: Image.Image) -> np.ndarray:
    import numpy as np

    return np.asarray(picture, np.float32) / 255


def _shown(picture: Image.Image, seen: list[Place]) -> str:
    """The picture with a frame and a number for every place, for an AI that has to choose."""
    import folder_paths
    from PIL import ImageDraw

    small = picture.copy()
    small.thumbnail((1280, 1280))
    pen, letters = ImageDraw.Draw(small), max(small.size) // 36
    for number, place in enumerate(seen, 1):
        left, top, right, bottom = (side * whole for side, whole in zip(place.box, small.size * 2))
        pen.rectangle((left, top, right, bottom), outline=_FRAMES[place.part], width=3)
        pen.text((left, max(0, top - letters * 1.2)), f"{number} {place.part}", fill=(255, 255, 255), font_size=letters, stroke_width=3, stroke_fill=(20, 30, 34))
    folder = Path(folder_paths.get_temp_directory())
    folder.mkdir(parents=True, exist_ok=True)
    name = f"underlight-parts-{hashlib.sha256(small.tobytes()).hexdigest()[:12]}.jpg"
    small.save(folder / name, quality=88)
    return f"/api/view?filename={name}&type=temp"
