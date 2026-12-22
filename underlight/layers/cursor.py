from __future__ import annotations

import struct
from typing import Any

from .model import PsdError


class Cursor:
    """Reads forward inside a fixed byte range and never past its end."""

    def __init__(self, data: memoryview, start: int, end: int) -> None:
        self.data = data
        self.position = start
        self.end = end

    @property
    def left(self) -> int:
        return self.end - self.position

    def _advance(self, count: int) -> int:
        if count > self.left:
            raise PsdError("the file is cut short or damaged")
        start = self.position
        self.position += count
        return start

    def take(self, count: int) -> bytes:
        start = self._advance(count)
        return bytes(self.data[start : start + count])

    def unpack(self, layout: str) -> tuple[Any, ...]:
        return struct.unpack(layout, self.take(struct.calcsize(layout)))

    def u32(self) -> int:
        return self.unpack(">I")[0]

    def section(self, length: int) -> Cursor:
        start = self._advance(length)
        return Cursor(self.data, start, start + length)

    def pascal(self, multiple: int) -> bytes:
        size = self.take(1)[0]
        text = self.take(size)
        self.take(-(size + 1) % multiple)
        return text
