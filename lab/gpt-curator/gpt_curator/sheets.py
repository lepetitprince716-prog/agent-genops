"""Labeled contact sheets and native-pixel audit crops."""

from pathlib import Path

from .prefilter import pillow_image

LABEL_HEIGHT = 24
ANCHOR_HEADER_HEIGHT = 28
_BACKGROUND = (27, 30, 34)
_ANCHOR_BG = (55, 65, 78)


def _path(item):
    return Path(getattr(item, "path", item))


def plate_label(index, item):
    stem = "".join(char if char.isprintable() else " " for char in _path(item).stem)
    return f"{index:02d} | {stem}"


def spread_sample(items, limit):
    if limit < 1:
        raise ValueError("sample limit must be positive")
    if len(items) <= limit:
        return list(items)
    if limit == 1:
        return [items[len(items) // 2]]
    return [items[i * (len(items) - 1) // (limit - 1)] for i in range(limit)]


def _panel(canvas, xy, path, size, label, *, native=False, anchor=False):
    from PIL import ImageDraw, ImageOps

    Image = pillow_image()
    x, y = xy
    with Image.open(path) as source:
        plate = ImageOps.exif_transpose(source).convert("RGB")
    if native:
        w, h = min(plate.width, size), min(plate.height, size)
        left = (plate.width - w) // 2
        top = max(0, min(plate.height - h, plate.height // 3 - h // 2))
        plate = plate.crop((left, top, left + w, top + h))
    else:
        plate.thumbnail((size, size), Image.Resampling.LANCZOS)
    # Draw text on a clipped band so long labels cannot overlap adjacent cells.
    band = Image.new("RGB", (size, LABEL_HEIGHT), _ANCHOR_BG if anchor else _BACKGROUND)
    draw = ImageDraw.Draw(band)
    try:
        draw.text((6, 5), label, fill="white")
    except UnicodeEncodeError:
        draw.text((6, 5), label.encode("latin-1", "replace").decode("latin-1"), fill="white")
    canvas.paste(band, (x, y))
    canvas.paste(plate, (x + (size - plate.width) // 2, y + LABEL_HEIGHT + (size - plate.height) // 2))


def build_grid_sheet(items, out_path, cols=3, cell_size=512, anchor_paths=None):
    Image = pillow_image()
    from PIL import ImageDraw

    items = list(items)
    anchors = list(anchor_paths or ())[:3]
    if cols < 1 or cell_size < 1 or not (items or anchors):
        raise ValueError("contact sheet requires images and positive dimensions")
    width = max(cols if items else 0, len(anchors)) * cell_size
    panel_height = cell_size + LABEL_HEIGHT
    offset = ANCHOR_HEADER_HEIGHT + panel_height if anchors else 0
    rows = (len(items) + cols - 1) // cols
    canvas = Image.new("RGB", (width, offset + rows * panel_height), _BACKGROUND)
    if anchors:
        draw = ImageDraw.Draw(canvas)
        draw.rectangle((0, 0, width - 1, ANCHOR_HEADER_HEIGHT - 1), fill=_ANCHOR_BG)
        draw.text((8, 7), "STYLE ANCHOR", fill="white")
        for i, anchor in enumerate(anchors):
            _panel(canvas, (i * cell_size, ANCHOR_HEADER_HEIGHT), _path(anchor), cell_size,
                   f"ANCHOR {i + 1} | {_path(anchor).stem}", anchor=True)
    for i, item in enumerate(items):
        _panel(canvas, ((i % cols) * cell_size, offset + (i // cols) * panel_height),
               _path(item), cell_size, plate_label(i + 1, item))
    canvas.save(out_path)
    return Path(out_path)


def build_deep_crop_sheet(items, out_path, cell_size=512):
    Image = pillow_image()
    items = list(items)
    if not 1 <= len(items) <= 4 or cell_size < 1:
        raise ValueError("deep crop sheet requires 1–4 plates and a positive cell size")
    panel_height = cell_size + LABEL_HEIGHT
    canvas = Image.new("RGB", (2 * cell_size, len(items) * panel_height), _BACKGROUND)
    for i, item in enumerate(items):
        label = plate_label(i + 1, item)
        _panel(canvas, (0, i * panel_height), _path(item), cell_size, label)
        _panel(canvas, (cell_size, i * panel_height), _path(item), cell_size,
               f"{i + 1:02d} | NATIVE CROP", native=True)
    canvas.save(out_path)
    return Path(out_path)


def build_pool_overview_sheet(items, out_path, max_items=64, cols=8, cell_size=224):
    sample = spread_sample(list(items), max_items)
    return build_grid_sheet(sample, out_path, cols=min(cols, len(sample)), cell_size=cell_size)
