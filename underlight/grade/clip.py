"""A clip in other colours: every frame by the same rule and at the same moment, and its sound untouched."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np

from .work import Grade

if TYPE_CHECKING:
    import av

_FINE = 12
"""Almost without loss, as every clip here is written."""
_PLAYED = ("yuv420p", "yuv422p", "yuv444p", "yuv420p10le", "yuv422p10le", "yuv444p10le")


@dataclass(frozen=True)
class Done:
    frames: int
    rate: float
    cover: np.ndarray


def graded(source: Path, target: Path, grade: Grade, texts: dict[str, str] | None = None, moved: Any = None) -> Done:
    """`moved` hears how many frames are done, of how many."""
    import av

    with av.open(str(source)) as opened, av.open(str(target), "w", options={"movflags": "faststart+use_metadata_tags"}) as written:
        film = opened.streams.video[0]
        film.thread_type = "AUTO"
        for name, text in (texts or {}).items():
            written.metadata[name] = text
        expected = film.frames or 0
        sounds = {sound.index: written.add_stream_from_template(sound) for sound in opened.streams.audio}
        out, count, cover = None, 0, None
        for packet in opened.demux(film, *opened.streams.audio):
            if packet.stream.type == "audio":
                if packet.dts is not None:
                    packet.stream = sounds[packet.stream.index]
                    written.mux(packet)
                continue
            for frame in packet.decode():
                turned = _upright(frame)
                colours = grade.on(turned.astype(np.float32) / 65535)
                if out is None:
                    out = _stream(written, film, frame, colours.shape)
                if cover is None or count == expected // 2:
                    cover = np.rint(colours * 255).astype(np.uint8)
                written.mux(out.encode(_frame(colours, frame, out.pix_fmt)))
                count += 1
                if moved:
                    moved(count, max(expected, count))
        if out is None or cover is None:
            raise ValueError("there is no picture in this clip")
        written.mux(out.encode(None))
        return Done(count, float(film.average_rate or 16), cover)


def _stream(written: Any, film: Any, first: av.VideoFrame, shape: tuple[int, ...]) -> Any:
    out = written.add_stream("libx264", rate=film.average_rate, options={"crf": str(_FINE), "preset": "medium"})
    out.width, out.height, out.pix_fmt = shape[1], shape[0], _kind(first.format.name, shape)
    out.time_base = out.codec_context.time_base = film.time_base
    ours, theirs = out.codec_context, film.codec_context
    for name in ("color_primaries", "color_trc", "colorspace", "color_range"):
        setattr(ours, name, getattr(theirs, name))
    if theirs.sample_aspect_ratio:
        ours.sample_aspect_ratio = theirs.sample_aspect_ratio
    return out


def _kind(name: str, shape: tuple[int, ...]) -> str:
    """The same fineness of colour, or the one every player shows. A side with an odd number of points needs all of them."""
    if shape[0] % 2 or shape[1] % 2:
        return "yuv444p10le" if "10" in name else "yuv444p"
    return name if name in _PLAYED else "yuv420p10le" if "10" in name or "12" in name else "yuv420p"


def _upright(frame: av.VideoFrame) -> np.ndarray:
    """A phone writes its films lying down and says how far to turn them."""
    colours = frame.reformat(format="rgb48le", src_colorspace=_way(frame), dst_colorspace=_way(frame)).to_ndarray()
    return np.ascontiguousarray(np.rot90(colours, round(getattr(frame, "rotation", 0) / 90) % 4))


def _way(frame: av.VideoFrame) -> int:
    """How its colours are packed. A clip that does not say is read and written in the older way, so nothing shifts."""
    return frame.colorspace if frame.colorspace in (1, 5, 6, 7) else 5


def _frame(colours: np.ndarray, like: av.VideoFrame, kind: str) -> av.VideoFrame:
    import av

    whole = av.VideoFrame.from_ndarray(np.rint(np.clip(colours, 0, 1) * 65535).astype(np.uint16), format="rgb48le")
    made = whole.reformat(format=kind, src_colorspace=_way(like), dst_colorspace=_way(like), dst_color_range=like.color_range or 1)
    made.pts, made.time_base = like.pts, like.time_base
    made.colorspace, made.color_range = like.colorspace, like.color_range
    return made
