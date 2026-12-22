def nodes() -> list:
    from .cutting import CutOutPlace, KeepTheRest, PutBack

    return [CutOutPlace, PutBack, KeepTheRest]


__all__ = ["nodes"]
