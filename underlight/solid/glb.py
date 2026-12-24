"""GLB files, read and written with numpy alone. Nothing in a file is run."""
from __future__ import annotations

import io
import json
import struct
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import numpy as np

from ..hub import parsing

_KIND = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
_WIDE = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


class NotRead(ValueError):
    """The file is no GLB, or holds nothing that could be shown. `why` names a text of ours, where there is one for the reason."""

    def __init__(self, said: str, why: str = "") -> None:
        super().__init__(said)
        self.why = why


@dataclass(frozen=True)
class Bone:
    """`before` is the number of the bone it hangs on, -1 for the first. `turn` is x, y, z, w."""

    name: str
    before: int
    place: tuple[float, float, float]
    turn: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 1.0)


@dataclass(frozen=True)
class Solid:
    """One thing: metres, y up, looking along z. `skins` are pictures as arrays: `colour`, `bumps` for the way small creases look, `shine` with
    roughness in green and metal in blue. `rests` turns a place into the space of each bone, row by row. `shown` is how it stood in the picture it
    was made from: `turn` and `up` of whoever looks at it, `ground` the colour behind it."""

    points: np.ndarray
    faces: np.ndarray
    looks: np.ndarray | None = None
    spots: np.ndarray | None = None
    skins: dict[str, np.ndarray] = field(default_factory=dict)
    bones: tuple[Bone, ...] = ()
    held_by: np.ndarray | None = None
    held: np.ndarray | None = None
    rests: np.ndarray | None = None
    shown: dict[str, Any] = field(default_factory=dict)

    @property
    def size(self) -> np.ndarray:
        return self.points.max(0) - self.points.min(0)


def write(solid: Solid, path: Path, name: str = "thing") -> None:
    path.write_bytes(told(solid, name))


def told(solid: Solid, name: str) -> bytes:
    data, views, accessors = bytearray(), [], []

    def view(raw: bytes, target: int = 0) -> int:
        data.extend(b"\0" * (-len(data) % 4))
        views.append({"buffer": 0, "byteOffset": len(data), "byteLength": len(raw), **({"target": target} if target else {})})
        data.extend(raw)
        return len(views) - 1

    def values(array: np.ndarray, kind: str, component: int, target: int = 34962, ends: bool = False) -> int:
        array = np.ascontiguousarray(array, _KIND[component])
        accessors.append({"bufferView": view(array.tobytes(), target), "componentType": component, "count": len(array), "type": kind, **({"min": array.min(0).tolist(), "max": array.max(0).tolist()} if ends else {})})
        return len(accessors) - 1

    attributes = {"POSITION": values(solid.points, "VEC3", 5126, ends=True)}
    if solid.looks is not None:
        attributes["NORMAL"] = values(solid.looks, "VEC3", 5126)
    if solid.spots is not None:
        attributes["TEXCOORD_0"] = values(solid.spots, "VEC2", 5126)
    if solid.bones:
        attributes |= {"JOINTS_0": values(solid.held_by, "VEC4", 5123), "WEIGHTS_0": values(solid.held, "VEC4", 5126)}
    faces = values(solid.faces.reshape(-1), "SCALAR", 5125, 34963)
    pictures = {which: {"bufferView": view(_packed(picture)), "mimeType": "image/jpeg", "name": which} for which, picture in solid.skins.items()}
    numbers = {which: {"index": number} for number, which in enumerate(pictures)}
    surface = {"metallicFactor": 1.0 if "shine" in numbers else 0.0, "roughnessFactor": 1.0 if "shine" in numbers else 0.8}
    surface |= {"baseColorTexture": numbers["colour"]} if "colour" in numbers else {}
    surface |= {"metallicRoughnessTexture": numbers["shine"]} if "shine" in numbers else {}
    nodes: list[dict[str, Any]] = [{"name": name, "mesh": 0}]
    roots, more = [0], {}
    if solid.bones:
        nodes[0]["skin"] = 0
        for bone in solid.bones:
            nodes.append({"name": bone.name, "translation": [*map(float, bone.place)], **({"rotation": [*map(float, bone.turn)]} if bone.turn != (0.0, 0.0, 0.0, 1.0) else {})})
        for number, bone in enumerate(solid.bones):
            if bone.before < 0:
                roots.append(number + 1)
            else:
                nodes[bone.before + 1].setdefault("children", []).append(number + 1)
        more["skins"] = [{"joints": [*range(1, len(nodes))], "inverseBindMatrices": values(solid.rests.transpose(0, 2, 1).reshape(-1, 16), "MAT4", 5126, 0)}]
    document = {
        "asset": {"version": "2.0", "generator": "Underlight", **({"extras": {"shown": solid.shown}} if solid.shown else {})}, "scene": 0, "scenes": [{"name": name, "nodes": roots}], "nodes": nodes, **more,
        "meshes": [{"name": name, "primitives": [{"attributes": attributes, "indices": faces, "material": 0}]}],
        "materials": [{"name": f"{name} skin", "pbrMetallicRoughness": surface, **({"normalTexture": numbers["bumps"]} if "bumps" in numbers else {})}],
        **({"textures": [{"source": number, "sampler": 0} for number in range(len(pictures))], "samplers": [{"magFilter": 9729, "minFilter": 9987, "wrapS": 33071, "wrapT": 33071}], "images": [*pictures.values()]} if pictures else {}),
        "accessors": accessors, "bufferViews": views,
    }
    data.extend(b"\0" * (-len(data) % 4))
    document["buffers"] = [{"byteLength": len(data)}]
    return _whole(document, bytes(data))


def named(raw: bytes, name: str) -> bytes:
    """One of our own files under another name, everything else in its own bits."""
    document, data = _parts(raw)
    document["nodes"][0]["name"] = document["meshes"][0]["name"] = document["scenes"][0]["name"] = name
    document["materials"][0]["name"] = f"{name} skin"
    return _whole(document, data)


def _whole(document: dict[str, Any], data: bytes) -> bytes:
    words = json.dumps(document, ensure_ascii=False, separators=(",", ":")).encode()
    words += b" " * (-len(words) % 4)
    return struct.pack("<4sII", b"glTF", 2, 28 + len(words) + len(data)) + struct.pack("<I4s", len(words), b"JSON") + words + struct.pack("<I4s", len(data), b"BIN\0") + data


def _packed(picture: np.ndarray) -> bytes:
    from PIL import Image

    out = io.BytesIO()
    Image.fromarray(picture).save(out, "JPEG", quality=94, subsampling=0)
    return out.getvalue()


def read(source: Path | bytes, pictures: bool = True) -> Solid:
    """Everything in the file as one thing with one skin."""
    try:
        raw = source if isinstance(source, bytes) else source.read_bytes()
        document, data = _parts(raw)
        return _Reading(document, data).solid(pictures)
    except NotRead:
        raise
    except Exception as error:  # noqa: BLE001 - Pillow alone raises several kinds for a broken or a huge picture
        raise NotRead(f"{type(error).__name__}: {error}") from None


def _parts(raw: bytes) -> tuple[dict[str, Any], bytes]:
    if raw[:4] != b"glTF":
        raise NotRead("no GLB")
    at, document, data = 12, None, b""
    while at + 8 <= len(raw):
        long, kind = struct.unpack_from("<I4s", raw, at)
        if at + 8 + long > len(raw):
            raise NotRead("cut short")
        if kind == b"JSON":
            document = parsing.parsed(raw[at + 8 : at + 8 + long])
        elif kind[:3] == b"BIN":
            data = raw[at + 8 : at + 8 + long]
        at += 8 + long
    if document is None or not document.get("meshes"):
        raise NotRead("nothing in it")
    if packed := {"KHR_draco_mesh_compression", "EXT_meshopt_compression"} & {*document.get("extensionsRequired", ())}:
        raise NotRead(f"compressed with {', '.join(sorted(packed))}", "solid.why.compressed")
    if any(buffer.get("uri") for buffer in document.get("buffers", ())):
        raise NotRead("its data lies in another file", "solid.why.elsewhere")
    return document, data


class _Reading:
    def __init__(self, document: dict[str, Any], data: bytes) -> None:
        self.document, self.data = document, data
        self.hangs = {child: number for number, node in enumerate(document.get("nodes", [])) for child in node.get("children", [])}

    def values(self, number: int) -> np.ndarray:
        told = self.document["accessors"][number]
        view = self.document["bufferViews"][told["bufferView"]]
        kind, wide = np.dtype(_KIND[told["componentType"]]).newbyteorder("<"), _WIDE[told["type"]]
        start, step = view.get("byteOffset", 0) + told.get("byteOffset", 0), view.get("byteStride") or kind.itemsize * wide
        # as_strided looks wherever it is sent, also outside the file
        if told["count"] < 1 or step < kind.itemsize * wide:
            raise NotRead("an empty or impossible list of numbers")
        rows = np.lib.stride_tricks.as_strided(np.frombuffer(self.data, np.uint8, (told["count"] - 1) * step + kind.itemsize * wide, start), (told["count"], kind.itemsize * wide), (step, 1))
        found = np.frombuffer(rows.tobytes(), kind).reshape(told["count"], wide)
        if told.get("normalized"):
            found = np.maximum(found / np.iinfo(kind).max, -1).astype(np.float32)
        return found.astype(found.dtype.newbyteorder("="))

    def solid(self, pictures: bool) -> Solid:
        nodes = self.document.get("nodes", [])
        stands = [np.eye(4)] * len(nodes)
        parts, order = [], [(number, np.eye(4)) for number in self._roots()]
        seen: set[int] = set()
        while order:
            number, above = order.pop()
            if number in seen:
                raise NotRead("a part of it hangs on itself")
            seen.add(number)
            node = nodes[number]
            stands[number] = above @ _matrix(node)
            if "mesh" in node:
                skin = self.document["skins"][node["skin"]] if "skin" in node else None
                parts += [(part, number, skin) for part in self.document["meshes"][node["mesh"]]["primitives"] if part.get("mode", 4) == 4]
            order += [(child, stands[number]) for child in node.get("children", [])]
        if not parts:
            raise NotRead("no surface in it")
        joints = [*dict.fromkeys(joint for *_, skin in parts if skin for joint in skin["joints"])]
        made = [self._part(part, np.eye(4) if skin else stands[number]) for part, number, skin in parts]
        if joints:
            made = [self._held(one, part, number, skin, joints, stands) for one, (part, number, skin) in zip(made, parts)]
        skins: dict[str, np.ndarray] = {}
        if pictures:
            worn = [part.get("material", -1) for part, *_ in parts]
            each = {material: self._pictures(material) for material in dict.fromkeys(worn)}
            made, skins = (made, each[worn[0]]) if len(each) == 1 else _on_one_skin(made, worn, each)
        solid = _joined(made)
        extras = self.document.get("asset", {}).get("extras")
        shown = extras.get("shown") if isinstance(extras, dict) else None
        return replace(self._with_bones(solid, joints, stands) if joints else solid, skins=skins, shown=shown if isinstance(shown, dict) else {})

    def _roots(self) -> list[int]:
        scenes = self.document.get("scenes")
        if scenes:
            return [*scenes[self.document.get("scene", 0)].get("nodes", [])]
        below = {child for node in self.document.get("nodes", []) for child in node.get("children", [])}
        return [number for number in range(len(self.document.get("nodes", []))) if number not in below]

    def _part(self, part: dict[str, Any], stand: np.ndarray) -> Solid:
        has = part["attributes"]
        points = self.values(has["POSITION"]).astype(np.float64)
        faces = self.values(part["indices"]).reshape(-1, 3).astype(np.int64) if "indices" in part else np.arange(len(points)).reshape(-1, 3)
        looks = self.values(has["NORMAL"]).astype(np.float64) if "NORMAL" in has else None
        if not faces.size or faces.min() < 0 or faces.max() >= len(points):
            raise NotRead("a surface names points that are not there")
        turned = np.linalg.inv(stand[:3, :3]).T
        if np.linalg.det(stand[:3, :3]) < 0:
            faces = faces[:, ::-1]
        return Solid(points @ stand[:3, :3].T + stand[:3, 3], faces, None if looks is None else _unit(looks @ turned.T), self.values(has["TEXCOORD_0"]).astype(np.float32) if "TEXCOORD_0" in has else None)

    def _held(self, solid: Solid, part: dict[str, Any], node: int, skin: dict[str, Any] | None, joints: list[int], stands: list[np.ndarray]) -> Solid:
        """The skin as it stands in the file, held by `joints`, the bones of all its skins. What has no bones goes with the one it hangs on, or with the first."""
        if not skin:
            bone = self._above(node, joints)
            bone = bone if bone >= 0 else next(number for number, joint in enumerate(joints) if self._above(joint, joints) < 0)
            return replace(solid, held_by=np.tile((bone, 0, 0, 0), (len(solid.points), 1)), held=np.tile(np.float32([1, 0, 0, 0]), (len(solid.points), 1)))
        own, has = skin["joints"], part["attributes"]
        held_by, held = self.values(has["JOINTS_0"]).astype(np.int64), self.values(has["WEIGHTS_0"]).astype(np.float32)
        solid, stood = replace(solid, held_by=held_by, held=held / np.maximum(held.sum(1, keepdims=True), 1e-9)), np.array([stands[joint] for joint in own])
        rests = self.values(skin["inverseBindMatrices"]).reshape(-1, 4, 4).transpose(0, 2, 1).astype(np.float64) if "inverseBindMatrices" in skin else np.linalg.inv(stood)
        if np.abs(stood @ rests - np.eye(4)).max() > 1e-5:
            solid = blended(solid, stood @ rests)
        return replace(solid, held_by=np.array([joints.index(joint) for joint in own])[held_by])

    def _with_bones(self, solid: Solid, joints: list[int], stands: list[np.ndarray]) -> Solid:
        """Bones hang on bones here and none has a scale. What a program put between two of them is worked into the lower one, and the way they stand in the file is how they rest."""
        stood = np.array([stands[joint] for joint in joints])
        for stand in stood:
            stand[:3, :3] = turned(turn_of(stand[:3, :3]))
        bones = []
        for number, joint in enumerate(joints):
            before = self._above(joint, joints)
            own = np.linalg.inv(stood[before]) @ stood[number] if before >= 0 else stood[number]
            bones.append(Bone(str(self.document["nodes"][joint].get("name") or f"bone_{joint}"), before, tuple(own[:3, 3].tolist()), turn_of(own[:3, :3])))
        return replace(solid, bones=tuple(bones), rests=np.linalg.inv(stood))

    def _above(self, node: int, joints: list[int]) -> int:
        """The place in `joints` of the bone it hangs on, -1 for none."""
        while (node := self.hangs.get(node, -1)) >= 0:
            if node in joints:
                return joints.index(node)
        return -1

    def _pictures(self, number: int) -> dict[str, np.ndarray]:
        from PIL import Image

        if number < 0:
            return {}
        material = self.document["materials"][number]
        surface = material.get("pbrMetallicRoughness", {})
        found = {}
        for which, told in (("colour", surface.get("baseColorTexture")), ("shine", surface.get("metallicRoughnessTexture")), ("bumps", material.get("normalTexture"))):
            source = self.document["textures"][told["index"]].get("source") if told else None
            if source is not None and "bufferView" in (image := self.document["images"][source]):
                view = self.document["bufferViews"][image["bufferView"]]
                start = view.get("byteOffset", 0)
                with Image.open(io.BytesIO(self.data[start : start + view["byteLength"]])) as opened:
                    found[which] = np.asarray(opened.convert("RGB"))
        if "colour" not in found and "baseColorFactor" in surface:
            found["colour"] = np.tile((np.clip(np.array(surface["baseColorFactor"][:3]), 0, 1) ** (1 / 2.2) * 255).round().astype(np.uint8), (4, 4, 1))
        return found


def blended(solid: Solid, moves: np.ndarray) -> Solid:
    """The skin after each bone was moved, every point by the share the bones have in it."""
    share = solid.held / np.maximum(solid.held.sum(1, keepdims=True), 1e-9)
    mixed = (moves[solid.held_by] * share[..., None, None]).sum(1)
    points = np.einsum("nij,nj->ni", mixed[:, :3, :3], solid.points) + mixed[:, :3, 3]
    return replace(solid, points=points, looks=None if solid.looks is None else _unit(np.einsum("nij,nj->ni", mixed[:, :3, :3], solid.looks)))


_BLANK = {"colour": (205, 205, 205), "bumps": (128, 128, 255), "shine": (0, 230, 0)}


def _on_one_skin(parts: list[Solid], worn: list[int], each: dict[int, dict[str, np.ndarray]]) -> tuple[list[Solid], dict[str, np.ndarray]]:
    """Several materials side by side in one set of pictures, the largest kept as it is."""
    from PIL import Image

    side = max((max(picture.shape[:2]) for pictures in each.values() for picture in pictures.values()), default=16)
    columns = int(np.ceil(np.sqrt(len(each))))
    side = min(side, 4096 // columns)
    skins = {}
    for which in dict.fromkeys(which for pictures in each.values() for which in pictures):
        whole = np.full((columns * side, columns * side, 3), _BLANK[which], np.uint8)
        for number, pictures in enumerate(each.values()):
            if which in pictures:
                row, column = divmod(number, columns)
                whole[row * side : (row + 1) * side, column * side : (column + 1) * side] = np.asarray(Image.fromarray(pictures[which]).resize((side, side), Image.LANCZOS))
        skins[which] = whole
    order = [*each]
    made = []
    for part, material in zip(parts, worn):
        row, column = divmod(order.index(material), columns)
        spots = np.full((len(part.points), 2), 0.5, np.float32) if part.spots is None else part.spots % 1.0 if (part.spots.min() < 0 or part.spots.max() > 1) else part.spots
        made.append(replace(part, spots=((np.clip(spots, 0.5 / side, 1 - 0.5 / side) + (column, row)) / columns).astype(np.float32)))
    return made, skins


def _joined(parts: list[Solid]) -> Solid:
    if len(parts) == 1:
        return parts[0]
    before = np.cumsum([0, *(len(part.points) for part in parts)])

    def all_of(name: str, wide: int) -> np.ndarray | None:
        each = [getattr(part, name) for part in parts]
        return None if all(one is None for one in each) else np.concatenate([np.zeros((len(part.points), wide), next(one for one in each if one is not None).dtype) if one is None else one for part, one in zip(parts, each)])

    looks = None if any(part.looks is None for part in parts) else all_of("looks", 3)
    return Solid(np.concatenate([part.points for part in parts]), np.concatenate([part.faces + first for part, first in zip(parts, before)]), looks, all_of("spots", 2), held_by=all_of("held_by", 4), held=all_of("held", 4))


def _matrix(node: dict[str, Any]) -> np.ndarray:
    if "matrix" in node:
        return np.array(node["matrix"], float).reshape(4, 4).T
    made = np.eye(4)
    made[:3, :3] = turned(node.get("rotation", (0, 0, 0, 1))) * np.array(node.get("scale", (1, 1, 1)), float)
    made[:3, 3] = node.get("translation", (0, 0, 0))
    return made


def turned(turn: Any) -> np.ndarray:
    x, y, z, w = np.array(turn, float) / (np.linalg.norm(turn) or 1)
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def turn_of(matrix: np.ndarray) -> tuple[float, float, float, float]:
    m = matrix / np.maximum(np.linalg.norm(matrix, axis=0), 1e-12)
    four = np.array([[m[0, 0] - m[1, 1] - m[2, 2], 0, 0, 0], [m[0, 1] + m[1, 0], m[1, 1] - m[0, 0] - m[2, 2], 0, 0], [m[0, 2] + m[2, 0], m[1, 2] + m[2, 1], m[2, 2] - m[0, 0] - m[1, 1], 0], [m[2, 1] - m[1, 2], m[0, 2] - m[2, 0], m[1, 0] - m[0, 1], m[0, 0] + m[1, 1] + m[2, 2]]])
    way = np.linalg.eigh(four)[1][:, -1]
    way = way if way[3] >= 0 else -way
    return tuple(way.tolist())


def _unit(ways: np.ndarray) -> np.ndarray:
    return ways / np.maximum(np.linalg.norm(ways, axis=1, keepdims=True), 1e-12)
