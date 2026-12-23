from . import desk


def nodes() -> list:
    from .nodes import Detail, FindParts, KeepLarger, PutAllBack, ToSize
    from .skin import SkinBack

    return [Detail, FindParts, KeepLarger, PutAllBack, SkinBack, ToSize]


def faces(colours, call=None) -> list | None:
    """Every face in red, green and blue from 0 to 1, from left to right, each as left, top, right, bottom in shares of the picture. None when the files that find them are not here."""
    found = people_in(colours, call, ("face",))
    return None if found is None else [box for _, box in found]


def people_in(colours, call=None, wanted=("face", "hand")) -> list | None:
    """The same for faces and hands: each with the name of the part before its box. Where only the file for hands is missing, the faces."""
    from . import parts
    from .broken import Damaged

    if call is None:
        from .nodes import network
    else:
        network = desk.networks(call).__getitem__
    found = None
    for part in wanted:
        try:
            found = (found or []) + [(one.part, one.box) for one in parts.find(colours, (part,), network)]
        except (Damaged, FileNotFoundError, KeyError):
            continue
    return found


small_faces = desk.small_faces
photographed = desk.photographed

__all__ = ["desk", "faces", "nodes", "people_in", "photographed", "small_faces"]
