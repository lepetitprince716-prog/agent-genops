from __future__ import annotations

import base64
import io
import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from .browser import Asset, Page, RenderError, Viewport, open_page

_READY = """(async () => {
  await document.fonts.ready;
  const result = await window.pageReady;
  await document.fonts.ready;
  await Promise.all([...document.images].map(i => i.decode().catch(() => null)));
  await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
  return result ?? null;
})()"""

MAX_SIDE = 16000


def capture(page: Page, viewport: Viewport, transparent: bool) -> tuple[np.ndarray, Any]:
    if transparent:
        page.call(
            "Emulation.setDefaultBackgroundColorOverride", color={"r": 0, "g": 0, "b": 0, "a": 0}
        )
    result = page.evaluate(_READY)
    shot = page.call("Page.captureScreenshot", format="png", optimizeForSpeed=True)
    with Image.open(io.BytesIO(base64.b64decode(shot["data"]))) as image:
        pixels = np.asarray(image.convert("RGBA"), dtype=np.float32) / 255.0
    expected = (round(viewport.height * viewport.scale), round(viewport.width * viewport.scale))
    if pixels.shape[:2] != expected:
        raise RenderError(
            f"The browser returned {pixels.shape[1]}x{pixels.shape[0]} pixels "
            f"instead of {expected[1]}x{expected[0]}."
        )
    return pixels, result


def check_viewport(width: int, height: int, scale: float = 1.0) -> Viewport:
    if int(width) != width or int(height) != height or width < 1 or height < 1:
        raise ValueError("width and height must be whole numbers of at least 1")
    if not scale > 0:
        raise ValueError("scale must be more than 0")
    if max(width, height) * scale > MAX_SIDE:
        raise ValueError(f"The longest side can be at most {MAX_SIDE} pixels")
    return Viewport(int(width), int(height), float(scale))


def render(
    html: str,
    width: int,
    height: int,
    transparent: bool = True,
    scale: float = 1.0,
    assets: Mapping[str, Asset] | None = None,
    *,
    work_dir: str | os.PathLike | None = None,
    browser: str | os.PathLike | None = None,
    timeout: float = 60.0,
) -> np.ndarray:
    """Draw a page as float32 RGBA of round(height * scale) by round(width * scale) pixels.

    The page can only load what `assets` maps from relative names to bytes or files. A page that
    needs time after loading can set `window.pageReady` to a promise. `work_dir` receives the
    temporary browser profile, which is removed afterwards.
    """
    viewport = check_viewport(width, height, scale)
    with open_page(
        html, viewport, assets=assets, work_dir=work_dir, browser=browser, timeout=timeout
    ) as page:
        return capture(page, viewport, transparent)[0]


def render_pdf(
    html: str,
    width_mm: float,
    height_mm: float,
    path: str | os.PathLike,
    assets: Mapping[str, Asset] | None = None,
    *,
    page_px: tuple[int, int] | None = None,
    work_dir: str | os.PathLike | None = None,
    browser: str | os.PathLike | None = None,
    timeout: float = 60.0,
) -> Path:
    """Write one page with text as vector outlines.

    `page_px` is the pixel size the page was designed for; it is scaled to the paper width.
    """
    if not (width_mm > 0 and height_mm > 0):
        raise ValueError("The paper size must be more than 0 mm")
    paper = (width_mm / 25.4 * 96, height_mm / 25.4 * 96)
    viewport = check_viewport(*(page_px or (max(1, round(paper[0])), max(1, round(paper[1])))))
    zoom = paper[0] / viewport.width if page_px else 1.0
    if not 0.1 <= zoom <= 2:
        raise ValueError(
            f"A {viewport.width} px page cannot be printed {width_mm:g} mm wide; "
            f"use a page between {paper[0] / 2:.0f} and {paper[0] * 10:.0f} px wide."
        )
    with open_page(
        html, viewport, assets=assets, work_dir=work_dir, browser=browser, timeout=timeout
    ) as page:
        page.evaluate(_READY)
        data = page.call(
            "Page.printToPDF",
            printBackground=True,
            paperWidth=width_mm / 25.4,
            paperHeight=height_mm / 25.4,
            marginTop=0, marginBottom=0, marginLeft=0, marginRight=0,
            scale=zoom,
            pageRanges="1",
        )["data"]
    target = Path(path)
    target.write_bytes(base64.b64decode(data))
    return target
