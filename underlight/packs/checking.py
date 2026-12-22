"""What the doctor asks this part: is a node pack here that lets strangers in?"""
from __future__ import annotations

from collections.abc import Iterator

from ..doctor import Wrong, check
from ..doctor.around import Around
from ..hub import Repair, Trouble
from . import theirs


@check("pack_holes")
def pack_holes(around: Around) -> Iterator[Wrong]:
    for folder in around.packs.values():
        if not folder.is_dir():
            continue
        pack = theirs.known(folder)
        if hole := theirs.hole_in(pack.id, pack.version):
            yield Wrong(Trouble("pack_harmful" if hole.lets == "steal" else "pack_hole", Repair("list_packs"), pack=hole.name), "stops" if hole.lets == "steal" else "watch", folder.name)
