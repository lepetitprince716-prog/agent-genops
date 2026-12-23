from . import desk


def nodes() -> list:
    from .nodes import Detail, FindParts, KeepLarger, PutAllBack, ToSize

    return [Detail, FindParts, KeepLarger, PutAllBack, ToSize]


def faces(colours, call=None) -> list | None:
    """Every face in red, green and blue from 0 to 1, from left to right, each as left, top, right, bottom in shares of the picture. None when the files that find them are not here."""
    from . import parts
    from .broken import Damaged

    if call is None:
        from .nodes import network
    else:
        network = desk.networks(call).__getitem__
    try:
        return [one.box for one in parts.find(colours, ("face",), network)]
    except (Damaged, FileNotFoundError, KeyError):
        return None


__all__ = ["desk", "faces", "nodes"]
