#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Review sheet for generated pictures: a person marks what to repaint, comfy.py fix repaints it.
python3 qa.py --help"""

from __future__ import annotations

import argparse
import html
import json
import os
import sys
from pathlib import Path
from urllib.parse import quote

if sys.version_info < (3, 10):
    sys.exit("qa.py needs Python 3.10 or newer")

SCRIPT = Path(__file__).absolute()
SKILL = SCRIPT.parents[1]


def comfyui_places() -> list[Path]:
    # The comfyui skill sits next to this one in the kit, and in the comfyui module of the repository.
    # The path as installed and the resolved one both count, for skills linked into place.
    places = []
    for here in dict.fromkeys((SKILL, SCRIPT.resolve().parents[1])):
        places += [here.parent / "comfyui"] + [root / "comfyui" / "skills" / "comfyui" for root in here.parents[2:3]]
    return places


PLACES = comfyui_places()
SCRIPTS = next((p / "scripts" for p in PLACES if (p / "scripts" / "comfykit").is_dir()), None)
if SCRIPTS is None:
    sys.exit(f"qa.py needs the comfyui skill and found none in {', '.join(map(str, PLACES))}: copy the folder that "
             f"holds the comfyui skill's SKILL.md and scripts/ (comfyui/skills/comfyui in the repository) to "
             f"{SKILL.parent / 'comfyui'}, keeping the name comfyui")
sys.path.insert(0, str(SCRIPTS))

from comfykit import png, repair  # noqa: E402
from comfykit.report import EXIT_USAGE, Report, shell_quote  # noqa: E402

CHECKLIST = SKILL / "references" / "checklist.md"
PYTHON = "python" if os.name == "nt" else "python3"
QUARTERS = {"tl": (0, 0), "tr": (1, 0), "bl": (0, 1), "br": (1, 1)}


def quarters(width: int, height: int) -> dict[str, tuple[int, int, int, int]]:
    """Four overlapping quarters, 60% of each side: enlarged views for the model's notes."""
    cw, ch = int(width * 0.6), int(height * 0.6)
    out = {}
    for name, (cx, cy) in QUARTERS.items():
        x, y = (width - cw) * cx, (height - ch) * cy
        out[name] = (x, y, x + cw, y + ch)
    return out


def prepared(out: Path) -> list[tuple[Path, dict]]:
    found = [(p.parent, json.loads(p.read_text(encoding="utf-8"))) for p in out.glob("*/image.json")]
    return sorted(found, key=lambda item: (item[1].get("order", 0), item[1]["image"]))


def settings(out: Path, url: str | None) -> dict:
    """The server address, kept with the sheet so the commands it prints reach the same server."""
    path = out / "sheet.json"
    saved = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    if url:
        saved["url"] = url
        out.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(saved, indent=1), encoding="utf-8")
    return saved


def prepare(args) -> Report:
    report = Report("qa.py prepare", prog=args.prog)
    out = Path(args.out).resolve()
    known = prepared(out)
    taken = {folder.name for folder, _ in known}
    order = max((meta.get("order", 0) for _, meta in known), default=-1) + 1
    for name in args.images:
        image = Path(name).resolve()
        if not image.is_file():
            report.fail(f"{name}: no such file")
            continue
        if image.suffix.lower() != ".png":
            report.fail(f"{image.name}: only PNG files go on the sheet (ComfyUI saves PNG)")
            continue
        try:
            flat = png.flat_color(image)
            width, height, rows = png.decode_rgb(image)
            has_workflow = "prompt" in png.read_text_chunks(image)
        except (png.PNGError, OSError) as exc:
            report.fail(f"{image.name}: cannot read it ({exc})")
            continue
        stem = image.stem
        while stem in taken:
            stem += "_"
        taken.add(stem)
        folder = out / stem
        folder.mkdir(parents=True, exist_ok=True)
        meta = {"image": str(image), "width": width, "height": height, "has_workflow": has_workflow,
                "flat": bool(flat), "order": order}
        order += 1
        (folder / "image.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
        if flat:
            report.fail(f"{image.name}: one flat color (brightness {flat['mean']:.0f} of 255), a broken render: "
                        "render it again")
            continue
        for view, box in quarters(width, height).items():
            png.write_rgb(folder / f"view_{view}.png", box[2] - box[0], box[3] - box[1], png.crop_rgb(rows, box))
    return write_sheet(report, out, settings(out, args.url))


def nothing_prepared(report: Report, out: Path) -> Report:
    report.fail(f"no pictures prepared under {out}")
    report.next(f"run prepare with PNG files that open and --out {shell_quote(out)}; the FAIL lines above, "
                "if any, say what is wrong with each file")
    report.code = EXIT_USAGE
    return report


def notes(args) -> Report:
    report = Report("qa.py notes", prog=args.prog)
    out = Path(args.folder).resolve()
    todo = [(folder, meta) for folder, meta in prepared(out) if not meta["flat"]]
    if not todo:
        return nothing_prepared(report, out)
    report.info("notes go on the sheet for the user to read; they never start a repaint")
    for folder, meta in todo:
        files = [meta["image"]] + [str(p) for p in sorted(folder.glob("view_*.png"))]
        report.next(f"open {', '.join(files)}; answer as {CHECKLIST} says and save the JSON as {folder / 'notes.json'}")
    report.next(f"then put the notes on the sheet: {args.prog} sheet {shell_quote(out)}")
    return report


def sheet(args) -> Report:
    report = Report("qa.py sheet", prog=args.prog)
    out = Path(args.folder).resolve()
    return write_sheet(report, out, settings(out, args.url))


def read_notes(path: Path) -> tuple[dict | None, str | None]:
    if not path.is_file():
        return None, None
    text = path.read_text(encoding="utf-8", errors="replace")
    start, end = text.find("{"), text.rfind("}")
    try:
        found = json.loads(text[start:end + 1]) if 0 <= start < end else None
    except json.JSONDecodeError:
        found = None
    if not isinstance(found, dict):
        return None, f"{path} holds no JSON object; write it again as the checklist says"
    return found, None


def note_lines(found: dict) -> list[str]:
    lines = [str(p) for p in found.get("problems") or [] if str(p).strip()]
    unclear = [str(x) for key in ("hands", "feet") for x in found.get(key) or [] if "unclear" in str(x).lower()]
    if unclear and not lines:
        lines = ["could not check: " + "; ".join(unclear)]
    return lines


def write_sheet(report: Report, out: Path, saved: dict) -> Report:
    pictures = prepared(out)
    if not pictures:
        return nothing_prepared(report, out)
    cards = []
    for folder, meta in pictures:
        found, problem = read_notes(folder / "notes.json")
        if problem:
            report.warn(problem)
        cards.append((meta, note_lines(found) if found else []))
    page = out / "sheet.html"
    page.write_text(render(cards, out, saved.get("url")), encoding="utf-8")
    report.data.update({"sheet": str(page), "pictures": [meta["image"] for meta, _ in cards]})
    report.ok(f"{len(cards)} picture(s) on the review sheet {page}")
    if any(not meta["flat"] for meta, _ in cards):
        report.next(f"show the user the sheet: {PYTHON} -m webbrowser -t {shell_quote(page.as_uri())}")
        report.next("then stop and wait: the user clicks the parts to repaint and sends you the commands from the bottom "
                    "of the sheet. Run each exactly as sent. Repaint nothing the user did not mark; if you see a problem, "
                    "tell the user so they can mark it")
    return report


def _src(image: str, out: Path) -> str:
    try:
        return quote(Path(os.path.relpath(image, out)).as_posix())
    except ValueError:  # another drive on Windows
        return Path(image).as_uri()


def render(cards: list[tuple[dict, list[str]]], out: Path, url: str | None) -> str:
    comfy = f"{PYTHON} {shell_quote(SCRIPTS / 'comfy.py')}" + (f" --url {shell_quote(url)}" if url else "") + " fix"
    figures = []
    for index, (meta, found) in enumerate(cards):
        src = html.escape(_src(meta["image"], out))
        name = html.escape(Path(meta["image"]).name)
        caption = [f'<a class="name" href="{src}" target="_blank">{name}</a>']
        attrs = f'id="p{index}"'
        if meta["flat"]:
            caption.append('<span class="state">One flat color, a broken render: render it again.</span>')
        elif not meta["has_workflow"]:
            caption.append('<span class="state">No workflow in this file, so it cannot be repainted: '
                           "render it again with a new seed.</span>")
        else:
            side = repair.point_side(meta["width"], meta["height"])
            attrs += (f' data-cmd="{html.escape(comfy + " " + shell_quote(meta["image"]))}"'
                      f' data-sx="{side / meta["width"]:.4f}" data-sy="{side / meta["height"]:.4f}"')
        if found:
            caption.append('<span class="note">Model notes: ' + html.escape("; ".join(found)) + "</span>")
        figures.append(f'<figure {attrs}><div class="pic"><img src="{src}" alt="{name}" loading="lazy"></div>'
                       f'<figcaption>{"".join(caption)}</figcaption></figure>')
    return PAGE.replace("{figures}", "".join(figures))


PAGE = """<!doctype html>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Mark what to repaint</title>
<style>
:root{color-scheme:light dark;--bg:#fafafa;--fg:#1d1d1f;--muted:#6b6b70;--accent:#d93a2b}
@media(prefers-color-scheme:dark){:root{--bg:#141414;--fg:#e8e8e8;--muted:#a0a0a6;--accent:#ff6a5a}}
body{margin:0;font:15px/1.45 system-ui,sans-serif;background:var(--bg);color:var(--fg)}
h1{font-size:20px;font-weight:600;margin:24px 24px 0}
main{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:28px;padding:20px 24px 170px}
figure{margin:0}
.pic{position:relative;line-height:0}
.pic img{width:100%;border-radius:6px}
figure[data-cmd] .pic{cursor:crosshair}
.mark{position:absolute;box-sizing:border-box;border:2px solid var(--accent);border-radius:4px;
background:color-mix(in srgb,var(--accent) 22%,transparent);cursor:pointer}
figcaption{display:flex;flex-direction:column;gap:2px;padding-top:8px}
.name{font-weight:600;color:inherit;word-break:break-all}
.state,.note{color:var(--muted)}
footer{position:fixed;left:0;right:0;bottom:0;display:flex;gap:16px;align-items:flex-start;padding:14px 24px;
background:var(--bg);box-shadow:0 -1px 0 rgb(128 128 128/.35)}
pre{flex:1;margin:0;max-height:120px;overflow:auto;font:13px/1.5 ui-monospace,monospace;white-space:pre-wrap;
word-break:break-all}
footer button{font:inherit;padding:8px 16px;border:0;border-radius:6px;background:var(--accent);color:#fff;cursor:pointer}
footer button:disabled{opacity:.4;cursor:default}
</style>
<h1>Click each part that needs a repaint</h1>
<main>{figures}</main>
<footer><pre id="cmds">Nothing marked yet.</pre><button id="copy" type="button" disabled>Copy commands</button></footer>
<script>
const points = new Map();
const cmds = document.getElementById("cmds"), copy = document.getElementById("copy");
const clamp = (v, lo, hi) => Math.min(Math.max(v, lo), hi);
function update() {
  const lines = [];
  document.querySelectorAll("figure[data-cmd]").forEach(fig => {
    const pic = fig.querySelector(".pic"), list = points.get(fig.id) || [];
    const sx = Number(fig.dataset.sx), sy = Number(fig.dataset.sy);
    pic.querySelectorAll(".mark").forEach(m => m.remove());
    list.forEach(([x, y], i) => {
      const m = document.createElement("div");
      m.className = "mark";
      m.dataset.i = i;
      Object.assign(m.style, { left: clamp(x - sx / 2, 0, 1 - sx) * 100 + "%", top: clamp(y - sy / 2, 0, 1 - sy) * 100 + "%",
                               width: sx * 100 + "%", height: sy * 100 + "%" });
      pic.appendChild(m);
    });
    if (list.length) lines.push(fig.dataset.cmd + list.map(([x, y]) => ` --at ${x.toFixed(2)},${y.toFixed(2)}`).join(""));
  });
  cmds.textContent = lines.length ? lines.join("\\n") : "Nothing marked yet.";
  copy.disabled = !lines.length;
}
document.addEventListener("click", event => {
  const fig = event.target.closest("figure[data-cmd]"), pic = event.target.closest(".pic");
  if (!fig || !pic) return;
  const list = points.get(fig.id) || [], mark = event.target.closest(".mark");
  if (mark) {
    list.splice(Number(mark.dataset.i), 1);
  } else {
    const r = pic.getBoundingClientRect();
    list.push([clamp((event.clientX - r.left) / r.width, 0, 1), clamp((event.clientY - r.top) / r.height, 0, 1)]);
  }
  points.set(fig.id, list);
  update();
});
copy.addEventListener("click", () => {
  const select = () => { const r = document.createRange(); r.selectNodeContents(cmds);
    getSelection().removeAllRanges(); getSelection().addRange(r); };
  if (!navigator.clipboard) return select();
  navigator.clipboard.writeText(cmds.textContent).then(() => {
    copy.textContent = "Copied"; setTimeout(() => { copy.textContent = "Copy commands"; }, 1500);
  }, select);
});
</script>
"""


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="qa.py", description="Review sheet for generated pictures.")
    p.add_argument("--json", action="store_true", help="print the report as JSON")
    sub = p.add_subparsers(dest="command", required=True)
    s = sub.add_parser("prepare", help="put PNG pictures on a review sheet")
    s.add_argument("images", nargs="+")
    s.add_argument("--out", default="qa", help="folder for the sheet, views and notes (default: qa)")
    s.add_argument("--url", help="ComfyUI address for the repaint commands on the sheet, when it is not the default")
    s.set_defaults(func=prepare)
    s = sub.add_parser("notes", help="optional: what a model that can see images opens to write notes for the sheet")
    s.add_argument("folder", nargs="?", default="qa")
    s.set_defaults(func=notes)
    s = sub.add_parser("sheet", help="write the review sheet again, with the notes written since")
    s.add_argument("folder", nargs="?", default="qa")
    s.add_argument("--url", help="ComfyUI address for the repaint commands on the sheet")
    s.set_defaults(func=sheet)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    args.prog = f"{PYTHON} {shell_quote(SCRIPT)}"
    report = args.func(args)
    print(report.render(args.json))
    return report.exit_code


if __name__ == "__main__":
    sys.exit(main())
