from .clothes import ClothesNotNamed, bare, children, dressed, named, to_be_dressed_by_hand
from .arriving import BY, NODE, PLAIN, as_drawn, unread
from .english import unsure
from .reading import is_foreign, is_mostly_english, language, perhaps_foreign, surely_foreign
from .signs import unwritten


def nodes() -> list:
    from .node import InEnglish

    return [InEnglish]


__all__ = ["BY", "NODE", "PLAIN", "ClothesNotNamed", "as_drawn", "bare", "children", "dressed", "is_foreign", "is_mostly_english", "language", "named", "nodes", "perhaps_foreign", "surely_foreign", "to_be_dressed_by_hand", "unread", "unsure", "unwritten"]
