"""The SVG of a canvas, drawn from the same geometry the checks read.

Boxes come from :mod:`cwc.canvas.envelope` (classic solid, Vue dashed), anchors from
:func:`cwc.canvas.envelope.slot_anchors` and link paths from :func:`cwc.canvas.reroutes.link_paths`
(each segment drawn as the cubic the frontend draws; a segment several links share is drawn once, by
the first link in table order); nothing here measures anything itself. The output is deterministic: elements follow the order of
the canvas tables, numbers are rounded to two decimals, and no clock or random value is used.

Structure, back to front (every element has a stable ``id`` or ``class`` so tests and reviewers
can select it): ``rect.background``; ``rect#first-screen``; ``g#groups`` with one
``g.group#group-<index>`` per group; ``g#links`` with one ``path.link#link-<id>`` per drawable
link (class ``rerouted`` when it runs through reroutes; it holds only the segments no earlier
link drew); ``g#reroutes``; ``g#nodes`` with
one ``g.node#node-<id>`` per node (class ``bypassed`` for mode 4, ``collapsed`` for a collapsed
node) holding ``rect.classic``, ``rect.vue``, ``text.title``, ``circle.slot`` and ``text.widget``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from ..canvas.envelope import BoxFacts, Point, Renderer, box_facts, classic_box, shows_preview, slot_anchors, title_text, vue_box
from ..canvas.geometry import TITLE_HEIGHT, Rect, bounding
from ..canvas.links import Spline
from ..canvas.model import Canvas, Node, NodeMode, id_order
from ..canvas.reroutes import LinkPath, Reroutes, SegmentKey, link_paths
from ..nodedefs.types import Behavior, NodeDef
from ..prompt.slots import DefLookup
from ..render.letters import FONT
from ..render.markup import attr as _attr
from ..render.markup import num as _n
from ..render.markup import pair as _p
from ..render.markup import text as _text
from ..subgraph import subgraph_definitions

FIRST_SCREEN = Rect(0, 0, 1600, 900)
MARGIN = 40
BACKGROUND = "#222222"  # the frontend's canvas clear colour
GROUP_COLOR = "#3f789e"  # the frontend's default group colour
TEXT = "#dddddd"
MUTED_TEXT = "#aaaaaa"
VALUE_TEXT = "#f0d98c"
NODE_FILL = "#353535"
NOTE_FILL = "#3a3122"
NOTE_STROKE = "#c8a858"
NOTE_HEADING = "#f5e3a4"
CLASSIC_STROKE = "#999999"
VUE_STROKE = "#66ccff"
LINK_STROKE = "#99aaaa"
SLOT_FILL = "#99cc99"
BYPASS_OPACITY = 0.4
GROUP_OPACITY = 0.2
TITLE_SIZE = 14  # as ComfyUI draws them: this picture shows whether its letters fit its boxes
WIDGET_SIZE = 12
NOTE_TEXT_SIZE = 12
NOTE_LINE_HEIGHT = 18
SLOT_RADIUS = 3.5
REROUTE_RADIUS = 4
DASH = "6 4"
_MAX_VALUE_CHARS = 30

_COLOR = re.compile(r"^(#[0-9a-fA-F]{3,8}|[a-zA-Z]{3,20})$")


@dataclass(frozen=True)
class Rendering:
    """The SVG text and what was drawn."""

    svg: str
    view_box: tuple[float, float, float, float]
    groups: int
    nodes: int
    links: int  # drawn
    links_unresolved: int  # an end node or a slot is missing: not drawn
    reroutes: int  # reroute points drawn


def render_svg(canvas: Canvas, defs: DefLookup, *, show_values: bool = False) -> str:
    """The SVG text for ``canvas``; deterministic, standard library only."""
    return render(canvas, defs, show_values=show_values).svg


def render(canvas: Canvas, defs: DefLookup, *, show_values: bool = False) -> Rendering:
    nodes = sorted(canvas.nodes, key=lambda node: id_order(node.key))
    subgraphs = subgraph_definitions(canvas)
    facts = {node.key: box_facts(node, defs.get(node.type)) for node in nodes}
    reroutes = Reroutes.read(canvas)
    shapes = link_shapes(link_paths(canvas, facts, Renderer.CLASSIC))

    extent: list[Rect] = [FIRST_SCREEN]
    groups = canvas.groups
    extent.extend(group.bounding for group in groups)
    for node in nodes:
        extent.append(classic_box(node, facts[node.key]))
        extent.append(vue_box(node, facts[node.key]))
    for _, segments, _ in shapes:
        extent.extend(_points_rect(segment.sample()) for segment in segments)
    extent.extend(Rect(x, y, 0, 0) for x, y in reroutes.points.values())
    box = bounding(extent).inflate(MARGIN, MARGIN, MARGIN, MARGIN)

    body = [
        f'<rect class="background" x="{_n(box.x)}" y="{_n(box.y)}" width="{_n(box.w)}" height="{_n(box.h)}" fill="{BACKGROUND}"/>',
        f'<rect id="first-screen" x="0" y="0" width="{_n(FIRST_SCREEN.w)}" height="{_n(FIRST_SCREEN.h)}" '
        f'fill="none" stroke="{MUTED_TEXT}" stroke-width="2" stroke-dasharray="{DASH}"/>',
        '<g id="groups">',
        *(_group(index, group.title, group.bounding, group.raw.get("color")) for index, group in enumerate(groups)),
        "</g>",
        f'<g id="links" fill="none" stroke="{LINK_STROKE}" stroke-width="2" stroke-linejoin="round">',
        *(_link(link_id, segments, rerouted) for link_id, segments, rerouted in shapes),
        "</g>",
        f'<g id="reroutes" fill="{LINK_STROKE}">',
        *(
            f'<circle class="reroute" id="reroute-{rid}" cx="{_n(x)}" cy="{_n(y)}" r="{REROUTE_RADIUS}"/>'
            for rid, (x, y) in reroutes.points.items()
        ),
        "</g>",
        '<g id="nodes">',
        *(_node(node, facts[node.key], defs, subgraphs, show_values=show_values) for node in nodes),
        "</g>",
    ]
    view = (box.x, box.y, box.w, box.h)
    head = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{_n(box.x)} {_n(box.y)} {_n(box.w)} {_n(box.h)}" '
        f'width="{_n(box.w)}" height="{_n(box.h)}" font-family="{_attr(FONT)}">'
    )
    svg = "\n".join([head, *body, "</svg>"]) + "\n"
    return Rendering(
        svg=svg,
        view_box=view,
        groups=len(groups),
        nodes=len(nodes),
        links=len(shapes),
        links_unresolved=len({link.id for link in canvas.links}) - len(shapes),
        reroutes=len(reroutes.points),
    )


# --- links ----------------------------------------------------------------------------


def link_shapes(paths: dict[int, LinkPath]) -> list[tuple[int, list[Spline], bool]]:
    """Each drawable link as ``(id, segments, rerouted)``: the segments it draws itself, in order. A
    reroute's segment belongs to the first link that reaches it, as in the frontend; a link id listed
    twice is one link."""
    out: list[tuple[int, list[Spline], bool]] = []
    drawn: set[SegmentKey] = set()
    for path in paths.values():
        own = [segment for key, segment in zip(path.keys, path.segments) if key not in drawn]
        drawn.update(path.keys)
        out.append((path.link_id, own, path.rerouted))
    return out


def _link(link_id: int, segments: list[Spline], rerouted: bool) -> str:
    parts: list[str] = []
    end: Point | None = None
    for segment in segments:
        if segment.p0 != end:
            parts.append(f"M {_p(segment.p0)}")
        parts.append(f"C {_p(segment.c1)} {_p(segment.c2)} {_p(segment.p3)}")
        end = segment.p3
    cls = "link rerouted" if rerouted else "link"
    return f'<path class="{cls}" id="link-{link_id}" d="{" ".join(parts)}"/>'


# --- groups and nodes -----------------------------------------------------------------


def _group(index: int, title: str, rect: Rect, color: Any) -> str:
    fill = color if isinstance(color, str) and _COLOR.match(color) else GROUP_COLOR
    return (
        f'<g class="group" id="group-{index}">'
        f'<rect x="{_n(rect.x)}" y="{_n(rect.y)}" width="{_n(rect.w)}" height="{_n(rect.h)}" '
        f'fill="{fill}" fill-opacity="{GROUP_OPACITY}" stroke="{fill}" stroke-width="2"/>'
        f'<text x="{_n(rect.x + 10)}" y="{_n(rect.y + TITLE_HEIGHT - 8)}" font-size="{TITLE_SIZE}" fill="{TEXT}">{_text(title)}</text>'
        "</g>"
    )


def _widget_value_map(node: Node, nodedef: NodeDef | None) -> dict[str, Any]:
    if isinstance(node.widgets_values_named, dict):
        return dict(node.widgets_values_named)
    if isinstance(node.widgets_values, list) and nodedef is not None:
        out: dict[str, Any] = {}
        for spec, val in zip(nodedef.widgets, node.widgets_values):
            if spec.name:
                out[spec.name] = val
        return out
    return {}


def _fmt_widget_value(val: Any) -> str | None:
    if val is None or isinstance(val, (dict, list)):
        return None
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, float):
        text = f"{val:.4f}".rstrip("0").rstrip(".")
        return "0" if text in ("-0", "") else text
    text = " ".join(str(val).split())
    if not text:
        return None
    if len(text) > _MAX_VALUE_CHARS:
        return text[: _MAX_VALUE_CHARS - 1] + "…"
    return text


def _wrap_note_lines(raw_text: str, width: float) -> list[tuple[str, bool]]:
    max_units = max(20, int((width - 28) / 7.2))
    out: list[tuple[str, bool]] = []
    for raw in raw_text.splitlines():
        s = raw.strip()
        if not s:
            out.append(("", False))
            continue
        is_head = s.startswith("#")
        clean = re.sub(r"^#+\s*", "", s).replace("**", "").replace("`", "")
        cur = ""
        units = 0
        for token in re.findall(r"\s+|\S+", clean):
            tok_u = sum(2 if ord(ch) > 0x2E7F else 1 for ch in token)
            if cur and units + tok_u > max_units:
                out.append((cur.rstrip(), is_head))
                cur = ""
                units = 0
                if token.isspace():
                    continue
            if tok_u > max_units:
                for ch in token:
                    ch_u = 2 if ord(ch) > 0x2E7F else 1
                    if cur and units + ch_u > max_units:
                        out.append((cur.rstrip(), is_head))
                        cur = ""
                        units = 0
                    cur += ch
                    units += ch_u
            else:
                cur += token
                units += tok_u
        if cur.strip():
            out.append((cur.rstrip(), is_head))
    return out


def _node(
    node: Node,
    facts: BoxFacts,
    defs: DefLookup,
    subgraphs: dict[str, dict[str, Any]] | None = None,
    *,
    show_values: bool = False,
) -> str:
    x, y = node.pos
    classic, vue = classic_box(node, facts), vue_box(node, facts)
    nodedef = defs.get(node.type)
    sg_def = (subgraphs or {}).get(node.type)
    is_note = nodedef is not None and nodedef.behavior is Behavior.NOTE
    classes = ["node"]
    if sg_def is not None:
        classes.append("subgraph")
    if is_note:
        classes.append("note")
    if node.collapsed:
        classes.append("collapsed")
    dim = node.mode in (NodeMode.BYPASS, NodeMode.NEVER)
    if node.mode == NodeMode.BYPASS:
        classes.append("bypassed")
    elif node.mode == NodeMode.NEVER:
        classes.append("muted")
    opacity = f' opacity="{BYPASS_OPACITY}"' if dim else ""
    fill = NOTE_FILL if is_note else NODE_FILL
    stroke = "#58a6ff" if sg_def is not None else (NOTE_STROKE if is_note else CLASSIC_STROKE)
    parts = [
        f'<g class="{" ".join(classes)}" id="node-{_attr(node.key)}"{opacity}>',
        f"<title>{_text(f'{node.type} (id {node.key})')}</title>",
        _rect("classic", classic, f'fill="{fill}" fill-opacity="0.9" stroke="{stroke}" stroke-width="1.5"'),
        _rect("vue", vue, f'fill="none" stroke="{VUE_STROKE}" stroke-width="1.5" stroke-dasharray="{DASH}"'),
        f'<text class="title" x="{_n(x + 10)}" y="{_n(y - 10)}" font-size="{TITLE_SIZE}" fill="{TEXT}">'
        f"{_text(title_text(node, nodedef))}</text>",
    ]
    if sg_def is not None and not node.collapsed:
        inner_count = len(sg_def.get("nodes") or [])
        parts.append(
            f'<text class="subgraph-badge" x="{_n(x + 15)}" y="{_n(y + 24)}" '
            f'font-size="{WIDGET_SIZE}" fill="#79c0ff">[SUBGRAPH · {inner_count} nodes]</text>'
        )
    inputs, outputs = slot_anchors(node, facts, Renderer.CLASSIC)
    for kind, points in (("in", inputs), ("out", outputs)):
        for point in dict.fromkeys(points):  # a collapsed node anchors every slot at one point
            parts.append(f'<circle class="slot {kind}" cx="{_n(point[0])}" cy="{_n(point[1])}" r="{SLOT_RADIUS}" fill="{SLOT_FILL}"/>')
    if not node.collapsed:
        if is_note:
            note_text = ""
            if isinstance(node.widgets_values, list) and node.widgets_values and isinstance(node.widgets_values[0], str):
                note_text = node.widgets_values[0]
            elif isinstance(node.widgets_values_named, dict):
                first = next(iter(node.widgets_values_named.values()), "")
                note_text = first if isinstance(first, str) else ""
            cursor_y = y + 20
            max_y = y + classic.h - TITLE_HEIGHT - 8
            for line, is_head in _wrap_note_lines(note_text, classic.w):
                if cursor_y > max_y:
                    break
                if line:
                    weight = ' font-weight="bold"' if is_head else ""
                    color = NOTE_HEADING if is_head else TEXT
                    parts.append(
                        f'<text class="note-line" x="{_n(x + 14)}" y="{_n(cursor_y)}" '
                        f'font-size="{NOTE_TEXT_SIZE}" fill="{color}"{weight}>{_text(line)}</text>'
                    )
                cursor_y += NOTE_LINE_HEIGHT
        else:
            val_map = _widget_value_map(node, nodedef) if show_values else {}
            linked_inputs = {slot.get("name") for slot in node.inputs if slot.get("link") is not None}
            for name, offset in facts.classic_widgets.items():
                label = name
                fill_color = MUTED_TEXT
                if show_values and name not in linked_inputs and name in val_map:
                    shown = _fmt_widget_value(val_map[name])
                    if shown is not None:
                        label = f"{name}: {shown}"
                        fill_color = VALUE_TEXT
                parts.append(
                    f'<text class="widget" x="{_n(x + 15)}" y="{_n(y + offset + WIDGET_SIZE / 3)}" '
                    f'font-size="{WIDGET_SIZE}" fill="{fill_color}">{_text(label)}</text>'
                )
            preview_h = max(classic.h, vue.h)
            if show_values and nodedef is not None and shows_preview(nodedef) and preview_h >= 200:
                vp_top = y + max((facts.classic_widgets.values()), default=20) + 26
                vp_h = (y + preview_h - TITLE_HEIGHT) - vp_top - 12
                if vp_h >= 90:
                    vp_w = classic.w - 28
                    vp_label = "IMAGE PREVIEW" if nodedef.output_node else "INPUT IMAGE"
                    parts.append(
                        f'<rect class="preview-viewport" x="{_n(x + 14)}" y="{_n(vp_top)}" '
                        f'width="{_n(vp_w)}" height="{_n(vp_h)}" rx="4" '
                        f'fill="#1b1f26" stroke="#586578" stroke-width="1" stroke-dasharray="5 4"/>'
                    )
                    parts.append(
                        f'<text class="preview-label" x="{_n(x + 14 + vp_w / 2)}" y="{_n(vp_top + vp_h / 2 + 4)}" '
                        f'text-anchor="middle" font-size="13" fill="#7d8da6">{vp_label}</text>'
                    )
    parts.append("</g>")
    return "".join(parts)


def _rect(cls: str, rect: Rect, style: str) -> str:
    return f'<rect class="{cls}" x="{_n(rect.x)}" y="{_n(rect.y)}" width="{_n(rect.w)}" height="{_n(rect.h)}" {style}/>'


# --- numbers ---------------------------------------------------------------------------


def _points_rect(points: list[Point]) -> Rect:
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return Rect(min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))
