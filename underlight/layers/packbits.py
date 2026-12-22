from __future__ import annotations

import numpy as np

_CHUNK = 1 << 21
_FEW_ROWS = 48


class PackBitsError(ValueError):
    pass


def encode(plane: np.ndarray) -> tuple[np.ndarray, bytes]:
    """Compress a uint8 plane; returns the byte count of every row and the data."""
    height, width = plane.shape
    if height == 0 or width == 0:
        return np.zeros(height, np.int64), b""
    rows = max(1, _CHUNK // width)
    parts = [_encode_rows(plane[top : top + rows]) for top in range(0, height, rows)]
    return np.concatenate([counts for counts, _ in parts]), b"".join(data for _, data in parts)


def _encode_rows(plane: np.ndarray) -> tuple[np.ndarray, bytes]:
    height, width = plane.shape
    flat = plane.reshape(-1)
    breaks = np.empty(flat.size, bool)
    breaks[0] = True
    np.not_equal(flat[1:], flat[:-1], out=breaks[1:])
    breaks[::width] = True
    starts = np.flatnonzero(breaks)
    repeated = np.diff(starts, append=flat.size) >= 3

    opens = repeated.copy()
    opens[0] = True
    opens[1:] |= repeated[:-1] | (starts[1:] % width == 0)
    starts, repeated = starts[opens], repeated[opens]
    lengths = np.diff(starts, append=flat.size)

    pieces = (lengths + 127) // 128
    index = np.arange(pieces.sum()) - np.repeat(np.cumsum(pieces) - pieces, pieces)
    starts = np.repeat(starts, pieces) + 128 * index
    lengths = np.minimum(np.repeat(lengths, pieces) - 128 * index, 128)
    repeated = np.repeat(repeated, pieces)

    sizes = np.where(repeated, 2, lengths + 1)
    ends = np.cumsum(sizes)
    heads = ends - sizes
    out = np.empty(ends[-1], np.uint8)
    out[heads] = np.where(repeated, (257 - lengths) & 255, lengths - 1)
    out[heads[repeated] + 1] = flat[starts[repeated]]
    literal = np.ones(out.size, bool)
    literal[heads] = False
    literal[heads[repeated] + 1] = False
    out[literal] = flat[np.repeat(~repeated, lengths)]

    row_starts = np.flatnonzero(starts % width == 0)
    return np.add.reduceat(sizes, row_starts), out.tobytes()


def decode(data: np.ndarray, counts: np.ndarray, width: int) -> np.ndarray:
    """Decompress rows whose compressed sizes are `counts`; every row must be exact."""
    height = len(counts)
    ends = np.cumsum(counts, dtype=np.int64)
    if height and ends[-1] > data.size:
        raise PackBitsError("compressed rows run past the end of the data")
    if width and height and int(counts.min()) * 64 < width:
        raise PackBitsError("a compressed row is too short")
    result = np.empty((height, width), np.uint8)
    if width == 0:
        return result
    rows = max(1, _CHUNK // width)
    for top in range(0, height, rows):
        part = slice(top, top + rows)
        result[part] = _decode_rows(data, ends[part] - counts[part], ends[part], width)
    return result


def _decode_rows(
    data: np.ndarray, begin: np.ndarray, end: np.ndarray, width: int
) -> np.ndarray:
    height = len(begin)
    read = begin.astype(np.int64)
    write = np.arange(height, dtype=np.int64) * width
    limit = write + width
    found: list[tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]] = []
    # Walking many rows at once is fast; once few rows remain it costs more than a plain loop.
    while len(read) > _FEW_ROWS:
        head = data[read].astype(np.int64)
        literal = head < 128
        length = np.where(literal, head + 1, np.where(head == 128, 0, 257 - head))
        after = read + np.where(literal, length + 1, np.where(head == 128, 1, 2))
        if (after > end).any() or (write + length > limit).any():
            raise PackBitsError("a compressed row is damaged")
        found.append((write, read + 1, length, literal))
        write = write + length
        if ((after == end) & (write != limit)).any():
            raise PackBitsError("a compressed row has the wrong length")
        active = after < end
        read, write, end, limit = after[active], write[active], end[active], limit[active]
    found.append(_walk(data, read, end, write, limit))

    target, source, length, literal = (np.concatenate(column) for column in zip(*found))
    order = np.argsort(target, kind="stable")
    order = order[length[order] > 0]
    target, source, length, literal = (
        column[order] for column in (target, source, length, literal)
    )
    position = np.repeat(np.where(literal, source - target, source), length)
    position += np.arange(height * width) * np.repeat(literal, length)
    return data[position].reshape(height, width)


def _walk(
    data: np.ndarray, begin: np.ndarray, end: np.ndarray, write: np.ndarray, limit: np.ndarray
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    packets: list[tuple[int, int, int, bool]] = []
    for read, stop, target, full in zip(
        begin.tolist(), end.tolist(), write.tolist(), limit.tolist()
    ):
        row = data[read:stop].tobytes()
        cursor = 0
        while cursor < len(row):
            head = row[cursor]
            cursor += 1
            if head == 128:
                continue
            literal = head < 128
            length = head + 1 if literal else 257 - head
            packets.append((target, read + cursor, length, literal))
            target += length
            cursor += length if literal else 1
            if cursor > len(row) or target > full:
                raise PackBitsError("a compressed row is damaged")
        if target != full:
            raise PackBitsError("a compressed row has the wrong length")
    table = np.array(packets, np.int64).reshape(-1, 4)
    return table[:, 0], table[:, 1], table[:, 2], table[:, 3].astype(bool)
