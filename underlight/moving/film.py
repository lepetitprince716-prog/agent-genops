"""Reads a clip that was made: single pictures of it, a strip for whoever cannot watch, and what people post."""
from __future__ import annotations

import io
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..hub import pictures as media

if TYPE_CHECKING:
    from PIL.Image import Image

POSTED = 640
"""The longer side of a GIF or an animated WebP. Most places people post to shrink anything larger."""


@dataclass(frozen=True)
class Facts:
    frames: int
    rate: float
    width: int
    height: int

    @property
    def seconds(self) -> float:
        return round(self.frames / self.rate, 2)


def facts(path: Path) -> Facts:
    with media.opened_media(path) as opened:
        film = opened.streams.video[0]
        count = film.frames or sum(1 for _ in opened.decode(film))
        return Facts(count, float(film.average_rate or 16), film.codec_context.width, film.codec_context.height)


def pictures(path: Path) -> Iterator[Image]:
    with media.opened_media(path) as opened:
        for frame in opened.decode(opened.streams.video[0]):
            yield _seen(frame)


def _seen(frame: Any) -> Image:
    """Turned the way its camera was held."""
    return frame.to_image().rotate(getattr(frame, "rotation", 0), expand=True)


def picture(path: Path, number: int) -> Image:
    """One picture of the clip, counted from 0; -1 is the last. A number beyond the end is the last."""
    count = facts(path).frames
    wanted = count - 1 if number < 0 else min(number, count - 1)
    last = None
    for place, last in enumerate(pictures(path)):
        if place == wanted:
            break
    return last


def strip(path: Path, count: int = 6) -> tuple[list[Image], list[str]]:
    """Moments of the clip from the first to the last, each with its second."""
    its = facts(path)
    wanted = sorted({round(place * (its.frames - 1) / (count - 1)) for place in range(count)})
    found = [image for place, image in enumerate(pictures(path)) if place in wanted]
    return found, [f"{place / its.rate:.1f} s" for place in wanted]


def upright(path: Path, near: int) -> Image:
    """The first picture one can begin at before this one, at once also in a long film."""
    with media.opened_media(path) as opened:
        film = opened.streams.video[0]
        if near and film.duration and film.frames:
            opened.seek((film.start_time or 0) + film.duration * near // film.frames, stream=film)
        frame = next(opened.decode(film), None)
        if frame is None:
            raise ValueError("there is no picture in this clip")
        return _seen(frame)


def without_words(path: Path) -> bytes:
    """The same film, its sound too, without the graph and the words that are kept in our own, and with its table in front, so that it plays while it loads."""
    import av

    with tempfile.TemporaryDirectory() as folder:
        clean = Path(folder, "clip.mp4")
        with media.opened_media(path) as opened, av.open(str(clean), "w", options={"movflags": "faststart"}) as written:
            copied = {stream.index: written.add_stream_from_template(stream) for stream in (opened.streams.video[0], *opened.streams.audio)}
            for packet in opened.demux(*(opened.streams[index] for index in copied)):
                if packet.dts is not None:
                    packet.stream = copied[packet.stream.index]
                    written.mux(packet)
        return clean.read_bytes()


def as_webp(path: Path) -> bytes:
    its, out = facts(path), io.BytesIO()
    first, *rest = _small(path)
    first.save(out, "WEBP", save_all=True, append_images=rest, duration=round(1000 / its.rate), loop=0, quality=80, method=4)
    return out.getvalue()


def as_gif(path: Path) -> bytes:
    """One palette for the whole clip, so that no colour flickers from one picture to the next."""
    import av
    import av.filter

    its, out, tick = facts(path), io.BytesIO(), Fraction(1, 100)
    small = [*_small(path)]
    graph = av.filter.Graph()
    source = graph.add_buffer(width=small[0].width, height=small[0].height, format="rgb24", time_base=tick)
    split, palette, use, sink = graph.add("split"), graph.add("palettegen", "stats_mode=full"), graph.add("paletteuse", "dither=bayer:bayer_scale=4"), graph.add("buffersink")
    for one, other, out_of, into in ((source, split, 0, 0), (split, palette, 0, 0), (split, use, 1, 0), (palette, use, 0, 1), (use, sink, 0, 0)):
        one.link_to(other, out_of, into)
    graph.configure()
    for place, image in enumerate(small):
        frame = av.VideoFrame.from_image(image)
        frame.pts, frame.time_base = round(place * 100 / its.rate), tick
        source.push(frame)
    source.push(None)
    with av.open(out, "w", format="gif", options={"loop": "0"}) as written:
        stream = written.add_stream("gif", rate=round(its.rate))
        stream.width, stream.height, stream.pix_fmt = small[0].width, small[0].height, "pal8"
        stream.time_base = stream.codec_context.time_base = tick
        for frame in _pulled(sink):
            frame.pict_type = 0
            written.mux(stream.encode(frame))
        written.mux(stream.encode(None))
    return out.getvalue()


def _pulled(sink: Any) -> Iterator[Any]:
    import av.error

    while True:
        try:
            yield sink.pull()
        except (av.error.BlockingIOError, av.error.EOFError):
            return


def _small(path: Path) -> Iterator[Image]:
    for image in pictures(path):
        image.thumbnail((POSTED, POSTED))
        yield image
