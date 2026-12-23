from .arriving import BY, NODE, PLAIN, unread
from .reading import is_foreign, is_mostly_english, language, perhaps_foreign, surely_foreign
from .signs import unwritten
from .unsure import unsure


def nodes() -> list:
    from .node import InEnglish

    return [InEnglish]


__all__ = ["BY", "NODE", "PLAIN", "is_foreign", "is_mostly_english", "language", "nodes", "perhaps_foreign", "surely_foreign", "unread", "unsure", "unwritten"]
