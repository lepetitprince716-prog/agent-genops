from __future__ import annotations

import base64
import io
import json
import os
import re
import shutil
import struct
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any

from ..hub import Answer, Call, Next, Repair, Trouble, operation
from . import state
from .files import write_json
from .layers import LONGEST_HEADER

if TYPE_CHECKING:
    from PIL import Image

_FOLDER = "underlight"


@operation(writes=True, offline=True)
def train_keep(
    call: Call,
    training: Annotated[str, "Which training. Leave empty for the one last worked on."] = "",
    version: Annotated[str, "Which version, for example v4. Leave empty for the one the person liked best."] = "",
    strength: Annotated[float, "How strongly it works when nobody says otherwise. 0 takes the usual one."] = 0,
    name: Annotated[str, "What the style is called in the styles drawer. Leave empty for the name of the training."] = "",
    picture: Annotated[bool, "Put one picture from the comparison into the file, so that the style is recognised. It is never one of the person's own pictures."] = True,
    cover: Annotated[str, "Which row of the comparison that picture comes from. Leave empty for one the person said yes to."] = "",
) -> Answer:
    """Last step: put one version into ComfyUI's styles folder, ready to draw with. The file says its name, its trigger word, its base and its licence, and nothing about the person's pictures, folders or descriptions."""
    job = state.read(call, training)
    if job.run is None or not job.run.versions:
        raise Trouble("training_not_finished", Repair("train_status", {"training": job.id}), name=job.name)
    if not version and not (job.comparison and job.comparison.answered):
        raise Trouble("training_not_compared", Repair("train_compare", {"training": job.id}), name=job.name)
    from .comparing import verdict
    from .running import rehearsed

    chosen = job.version(version or verdict(job.comparison)[0])
    place, title = state.folder(call, job.id), (name or job.name).strip()[:60]
    if job.run.rehearsal:
        return Answer({"training": job.id, "name": title, "kept": False, **rehearsed(call, job), "say": call.say("training.rehearsal.kept", name=title)})
    strength = strength or _judged_strength(job, chosen.id) or job.recipe["strength"]
    folder = _drawer(call)
    face = _face(place, job, chosen.id, cover) if picture else None
    file = _free(folder, title, job)
    try:
        folder.mkdir(parents=True, exist_ok=True)
        write_clean(place / chosen.file, file, _notes(job, title, strength, face))
        # The note other programs look for beside a style: its word and its strength.
        write_json(file.with_suffix(".json"), {"description": title, "sd version": job.recipe["base"], "activation text": job.trigger, "preferred weight": strength})
        if face:
            file.with_suffix(".preview.jpg").write_bytes(_jpeg(face, 640))
    except OSError as error:
        if shutil.disk_usage(next(there for there in (folder, *folder.parents) if there.exists())).free < 1e9:
            raise Trouble("training_disk_full", needs="1") from error
        raise Trouble("training_not_written", folder=str(folder), detail=str(error)[:200]) from error
    inside = f"{_FOLDER}/{file.name}"
    job = state.change(place, lambda now: replace(now, chosen=chosen.id, kept={"file": inside, "version": chosen.id, "strength": strength, "name": title}))
    told = {
        "training": job.id, "name": title, "file": inside, "folder": str(folder), "trigger": job.trigger, "strength": strength,
        "say": call.say("training.kept", name=title), "licence": call.say(f"training.terms.{job.recipe['base']}"),
    }
    return Answer(told, _draw_with(call, job, inside, strength))


def _draw_with(call: Call, job: state.Training, file: str, strength: float) -> Next | None:
    drawn = job.recipe["draws_with"]
    if "card" not in drawn:
        return None
    return Next("make", {"idea": "...", "card": drawn["card"], "model": drawn["choice"], "settings": {"styles": [{"name": file.replace("/", os.sep), "strength": strength}]}}, call.say("training.next.draw", trigger=job.trigger or "-"))


def _judged_strength(job: state.Training, version: str) -> float:
    sheet = job.strengths
    if not sheet or not sheet.answered or sheet.columns[0]["version"] != version:
        return 0
    votes = sheet.votes()
    return float(max(votes, key=lambda column: (votes[column], -abs(float(column) - job.recipe["strength"]))))


def _drawer(call: Call) -> Path:
    """The styles folder of the ComfyUI that runs, made if it is not there yet. Folders added from elsewhere belong to someone else and come last."""
    known = [folder for folder in call.places.models.get("loras", ()) if not folder.is_relative_to(call.places.output)]
    if not known:
        return call.places.comfy / "models" / "loras" / _FOLDER
    own = [folder for folder in known if folder.is_relative_to(call.places.user.parent)]
    return (own or known)[0] / _FOLDER


def _free(folder: Path, title: str, job: state.Training) -> Path:
    """Named after the style. Keeping the same training again replaces its file, another style of that name gets a number."""
    plain = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", title).strip(" .") or job.id
    if re.fullmatch(r"(?i)con|prn|aux|nul|com\d|lpt\d", plain):
        plain += " style"
    names = (f"{plain}{'' if n == 1 else f' {n}'}.safetensors" for n in range(1, 1000))
    mine = (job.kept or {}).get("file", "")
    return next(folder / name for name in names if not (folder / name).exists() or f"{_FOLDER}/{name}" == mine)


def _notes(job: state.Training, title: str, strength: float, face: Image.Image | None) -> dict[str, str]:
    base = job.recipe["base"]
    notes = {
        "modelspec.sai_model_spec": "1.0.0", "modelspec.title": title, "modelspec.architecture": f"{base}/lora", "ss_base_model_version": base,
        "modelspec.trigger_phrase": job.trigger, "modelspec.usage_hint": f"strength {strength:g}", "modelspec.license": job.recipe["licence"],
        "underlight.recipe": f"{job.recipe['id']} {job.recipe['version']}", "underlight.pictures": str(len(job.kept_pictures) or ""),
    }
    if face:
        notes["modelspec.thumbnail"] = "data:image/jpeg;base64," + base64.b64encode(_jpeg(face, 256)).decode()
    return {key: value for key, value in notes.items() if value}


def write_clean(source: Path, target: Path, notes: dict[str, str], names: dict[str, str] | None = None, alphas: dict[str, float] | None = None) -> None:
    """The same weights byte for byte under a header of our own, with other `names` for the layers and their `alphas` behind them if they are given. The trainer's header holds its date, its settings and the name of the run."""
    with open(source, "rb") as given:
        length, = struct.unpack("<Q", given.read(8))
        if not 2 <= length < LONGEST_HEADER:
            raise OSError("not a style file")
        tensors = json.loads(given.read(length))
        tensors.pop("__metadata__", None)
        tensors = {(names or {}).get(name, name): layer for name, layer in tensors.items()}
        alphas, end = alphas or {}, max((layer["data_offsets"][1] for layer in tensors.values()), default=0)
        tensors |= {name: {"dtype": "F32", "shape": [], "data_offsets": [end + 4 * number, end + 4 * number + 4]} for number, name in enumerate(alphas)}
        header = json.dumps({"__metadata__": notes, **tensors}, ensure_ascii=False, separators=(",", ":")).encode()
        header += b" " * (-len(header) % 8)
        draft = target.with_name(target.name + ".new")
        with open(draft, "wb") as out:
            out.write(struct.pack("<Q", len(header)) + header)
            shutil.copyfileobj(given, out, 1 << 22)
            out.write(b"".join(struct.pack("<f", alpha) for alpha in alphas.values()))
        os.replace(draft, target)


def _face(place: Path, job: state.Training, version: str, cover: str) -> Image.Image | None:
    """A picture this version drew, from a row the person said yes to if there is one."""
    from PIL import Image

    sheet = job.comparison
    if not sheet:
        return None
    liked = [row["id"] for row in sheet.rows if version in sheet.answers.get(row["id"], ())]
    for row in (cover, *liked, *(row["id"] for row in sheet.rows)):
        if cell := sheet.cells.get(f"{row}/{version}"):
            with Image.open(place / "sheet" / cell) as opened:
                return opened.convert("RGB")
    return None


def _jpeg(image: Image.Image, side: int) -> bytes:
    from PIL import Image

    small, out = image.copy(), io.BytesIO()
    small.thumbnail((side, side), Image.Resampling.LANCZOS)
    small.save(out, "JPEG", quality=85)
    return out.getvalue()
