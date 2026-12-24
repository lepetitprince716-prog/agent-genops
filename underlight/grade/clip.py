"""A clip in other colours: every frame by the same table and at the same moment, and its sound untouched.

The rule itself takes a tenth of a second for a small frame, minutes for a short film. Worked out once as a table, ffmpeg lays it on a frame in a thousandth."""
from __future__ import annotations

import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, BinaryIO

import numpy as np

from . import cube
from .work import Grade

if TYPE_CHECKING:
    import av

_FINE = 12
"""Almost without loss, as every clip here is written."""
_FULL = "gbrp16le"
_PLAYED = ("yuv420p", "yuv422p", "yuv444p", "yuv420p10le", "yuv422p10le", "yuv444p10le")


@dataclass(frozen=True)
class Done:
    frames: int
    rate: float
    cover: np.ndarray


def graded(source: Path | str | BinaryIO, target: Path, grade: Grade, texts: dict[str, str] | None = None, moved: Any = None) -> Done:
    """`moved` hears how many frames are done, of how many."""
    import av

    with tempfile.TemporaryDirectory() as folder, av.open(str(source) if isinstance(source, Path) else source) as opened, av.open(str(target), "w", options={"movflags": "faststart+use_metadata_tags"}) as written:
        film = opened.streams.video[0]
        film.thread_type = "AUTO"
        for name, text in (texts or {}).items():
            written.metadata[name] = text
        expected = film.frames or 0
        table = Path(folder) / "grade.cube"
        table.write_text(cube.written(cube.of(grade.of), "grade"), encoding="ascii")
        sounds = {sound.index: written.add_stream_from_template(sound) for sound in opened.streams.audio}
        out, laid, count, cover = None, None, 0, None
        early: list[av.Packet] = []
        for packet in opened.demux(film, *opened.streams.audio):
            if packet.stream.type == "audio":
                if packet.dts is not None:
                    packet.stream = sounds[packet.stream.index]
                    # the file begins with the first packet, and has to know both its picture and its sound by then
                    written.mux(packet) if out else early.append(packet)
                continue
            for frame in packet.decode():
                upright = _upright(frame)
                if out is None:
                    out, laid = _stream(written, film, frame, upright), None if grade.rests else _Table(table, upright)
                    written.mux(early)
                colours = laid.on(upright) if laid else upright
                if cover is None or count == expected // 2:
                    cover = colours.to_ndarray(format="rgb24")
                written.mux(out.encode(_packed(colours, frame, out.pix_fmt)))
                count += 1
                if moved:
                    moved(count, max(expected, count))
        if out is None or cover is None:
            raise ValueError("there is no picture in this clip")
        written.mux(out.encode(None))
        return Done(count, float(film.average_rate or 16), cover)


class _Table:
    def __init__(self, file: Path, first: av.VideoFrame) -> None:
        from av.filter import Graph

        self._graph = Graph()
        came = self._graph.add_buffer(width=first.width, height=first.height, format=first.format.name, time_base=first.time_base)
        laid, goes = self._graph.add("lut3d", file=str(file), interp="tetrahedral"), self._graph.add("buffersink")
        came.link_to(laid)
        laid.link_to(goes)
        self._graph.configure()

    def on(self, frame: av.VideoFrame) -> av.VideoFrame:
        self._graph.push(frame)
        return self._graph.pull()


def _stream(written: Any, film: Any, first: av.VideoFrame, upright: av.VideoFrame) -> Any:
    out = written.add_stream("libx264", rate=film.average_rate, options={"crf": str(_FINE), "preset": "medium"})
    out.width, out.height, out.pix_fmt = upright.width, upright.height, _kind(first.format.name, upright)
    out.time_base = out.codec_context.time_base = film.time_base
    ours, theirs = out.codec_context, film.codec_context
    for name in ("color_primaries", "color_trc", "colorspace", "color_range"):
        setattr(ours, name, getattr(theirs, name))
    if theirs.sample_aspect_ratio:
        ours.sample_aspect_ratio = theirs.sample_aspect_ratio
    return out


def _kind(name: str, upright: av.VideoFrame) -> str:
    """The same fineness of colour, or the one every player shows. A side with an odd number of points needs all of them."""
    if upright.width % 2 or upright.height % 2:
        return "yuv444p10le" if "10" in name else "yuv444p"
    return name if name in _PLAYED else "yuv420p10le" if "10" in name or "12" in name else "yuv420p"


def _upright(frame: av.VideoFrame) -> av.VideoFrame:
    """Its red, green and blue in 16 bits. A phone writes its films lying down and says how far to turn them."""
    import av

    turns = round(getattr(frame, "rotation", 0) / 90) % 4
    if not turns:
        made = frame.reformat(format=_FULL, src_colorspace=_way(frame), dst_colorspace=_way(frame))
    else:
        colours = frame.reformat(format="rgb48le", src_colorspace=_way(frame), dst_colorspace=_way(frame)).to_ndarray()
        made = av.VideoFrame.from_ndarray(np.ascontiguousarray(np.rot90(colours, turns)), format="rgb48le").reformat(format=_FULL)
    made.pts, made.time_base = frame.pts, frame.time_base
    return made


def _way(frame: av.VideoFrame) -> int:
    """How its colours are packed. A clip that does not say is read and written in the older way, so nothing shifts."""
    return frame.colorspace if frame.colorspace in (1, 5, 6, 7) else 5


def _packed(colours: av.VideoFrame, like: av.VideoFrame, kind: str) -> av.VideoFrame:
    made = colours.reformat(format=kind, src_colorspace=_way(like), dst_colorspace=_way(like), dst_color_range=like.color_range or 1)
    made.pts, made.time_base = like.pts, like.time_base
    made.colorspace, made.color_range = like.colorspace, like.color_range
    return made
