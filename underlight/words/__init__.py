from . import telling as _telling  # noqa: F401  offers its operation
from .arriving import BY, NODE, PLAIN
from .reading import is_foreign, is_mostly_english, language


def nodes() -> list:
    from .node import InEnglish

    return [InEnglish]


__all__ = ["BY", "NODE", "PLAIN", "is_foreign", "is_mostly_english", "language", "nodes"]
