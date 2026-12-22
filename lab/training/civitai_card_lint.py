#!/usr/bin/env python3
"""Sanitizer-verified Civitai Model Card HTML & Copy v3.0 linter.

Validates model and version description HTML against Civitai's production tag,
attribute, and inline CSS allowlists, and optionally enforces Copy v3.0 rules
(human creator tone, mandatory ``<h3>Quick Start</h3>`` section, zero rainbow
SaaS badge spam, zero AI hype boilerplate, and cross-card opening dedup).

Python 3.9+, standard library only.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

MODEL_ALLOWED_TAGS = frozenset({
    "p", "strong", "em", "u", "s", "ul", "ol", "li", "a", "br", "img",
    "iframe", "div", "blockquote", "code", "pre", "span", "h1", "h2", "h3",
    "hr", "time", "edge-media",
    "table", "thead", "tbody", "tfoot", "tr", "th", "td",
})

VERSION_ALLOWED_TAGS = frozenset({
    "div", "strong", "p", "em", "u", "s", "a", "br", "ul", "ol", "li",
    "code", "pre", "span",
    "table", "thead", "tbody", "tfoot", "tr", "th", "td",
})

ALLOWED_ATTRS_MODEL = {
    "a": frozenset({"href", "rel", "target", "id"}),
    "img": frozenset({"src", "alt", "width", "height", "id"}),
    "div": frozenset({"data-type", "id"}),
    "span": frozenset({"style", "id"}),
    "p": frozenset({"style", "id"}),
    "h1": frozenset({"style", "id"}),
    "h2": frozenset({"style", "id"}),
    "h3": frozenset({"style", "id"}),
    "th": frozenset({"style", "align", "scope", "id"}),
    "td": frozenset({"style", "align", "id"}),
}

ALLOWED_ATTRS_VERSION = {
    "a": frozenset({"href", "rel", "target", "id"}),
    "div": frozenset({"data-type", "id"}),
    "span": frozenset({"style", "id"}),
    "p": frozenset({"style", "id"}),
    "th": frozenset({"style", "align", "scope", "id"}),
    "td": frozenset({"style", "align", "id"}),
}

TEXT_ALIGN_RE = re.compile(r"^(left|center|right)$")
HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
FONT_SIZE_RE = re.compile(r"^(?:\d{1,2}(?:\.\d+)?|\.\d+)(?:px|pt|em|rem)$|^\d{1,3}%$")

BASE_BANNED_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("cookie-cutter 'I really love ...' opener", re.compile(r"\bi really love\b", re.I)),
    ("cookie-cutter 'now in (native) 4MP' suffix", re.compile(r"(?:—|&mdash;|--)\s*now in\b", re.I)),
    ("stale Early-Access wording on free release", re.compile(r"unlocks free after window", re.I)),
)

V3_BANNED_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("SaaS badge/icon spam", re.compile(r"[●◆▸✓✕]|&#x271[35];")),
    ("inline hex color badge styling", re.compile(r"color\s*:\s*#[0-9a-fA-F]{6}", re.I)),
    ("rigid 'Works Best' template section", re.compile(r"\bworks best\b", re.I)),
    ("boilerplate '1-Step ComfyUI Setup' heading", re.compile(r"1-step comfyui setup", re.I)),
    ("marketing colophon 'Curated & trained by'", re.compile(r"curated\s*(?:&amp;|&)\s*trained by", re.I)),
    ("redundant raw SHA-256 hex dump in body", re.compile(r"sha-?256\s*:", re.I)),
    ("em-dash in copy", re.compile(r"—|&mdash;")),
    ("AI hype adjectives", re.compile(r"\b(?:exquisite|opulent|museum-grade|breathtaking)\b", re.I)),
)


class _SanitizerAuditor(HTMLParser):
    def __init__(self, surface: str) -> None:
        super().__init__(convert_charrefs=False)
        self.surface = surface
        self.allowed_tags = MODEL_ALLOWED_TAGS if surface == "model" else VERSION_ALLOWED_TAGS
        self.allowed_attrs = ALLOWED_ATTRS_MODEL if surface == "model" else ALLOWED_ATTRS_VERSION
        self.errors: list[str] = []
        self._stack: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t not in self.allowed_tags:
            self.errors.append(f"[{self.surface}] Disallowed tag <{t}>")
        allowed_a = self.allowed_attrs.get(t, frozenset({"id"}))
        for k, v in attrs:
            kl = k.lower()
            if kl not in allowed_a:
                self.errors.append(f"[{self.surface}] Disallowed attr {kl!r} on <{t}>")
                continue
            if kl == "data-type" and t == "div" and v != "markdown-table":
                self.errors.append(f"[{self.surface}] Unexpected div data-type={v!r}")
            if kl == "scope" and t == "th" and v not in ("col", "row"):
                self.errors.append(f"[{self.surface}] Invalid th scope={v!r}")
            if kl == "align" and t in ("th", "td") and v not in ("left", "center", "right"):
                self.errors.append(f"[{self.surface}] Invalid {t} align={v!r}")
            if kl == "style" and v:
                self._audit_style(t, v)
        if t not in ("br", "hr", "img"):
            self._stack.append(t)

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in ("br", "hr", "img"):
            return
        if not self._stack or self._stack[-1] != t:
            self.errors.append(f"[{self.surface}] Mismatched closing tag </{t}>")
            return
        self._stack.pop()

    def _audit_style(self, tag: str, style_str: str) -> None:
        for decl in style_str.split(";"):
            decl = decl.strip()
            if not decl:
                continue
            if ":" not in decl:
                self.errors.append(f"[{self.surface}] Malformed CSS declaration {decl!r} on <{tag}>")
                continue
            prop, val = (p.strip() for p in decl.split(":", 1))
            pl = prop.lower()
            if tag == "span":
                if pl == "color" and not HEX_COLOR_RE.match(val):
                    self.errors.append(f"[{self.surface}] Invalid span color {val!r}")
                elif pl == "font-size" and not FONT_SIZE_RE.match(val):
                    self.errors.append(f"[{self.surface}] Invalid span font-size {val!r}")
                elif pl not in ("color", "font-size"):
                    self.errors.append(f"[{self.surface}] Disallowed span style {pl!r}")
            elif tag in ("p", "h1", "h2", "h3", "th", "td"):
                if pl != "text-align" or not TEXT_ALIGN_RE.match(val):
                    self.errors.append(f"[{self.surface}] Only text-align allowed on <{tag}>, got {decl!r}")
            else:
                self.errors.append(f"[{self.surface}] Inline style not allowed on <{tag}>")

    def close(self) -> None:
        super().close()
        if self._stack:
            self.errors.append(f"[{self.surface}] Unclosed tags: {self._stack}")


def extract_opening_text(markup: str) -> str:
    m = re.search(r"<(?:blockquote|p)>(.*?)</(?:blockquote|p)>", markup, re.S | re.I)
    if not m:
        return ""
    plain = re.sub(r"<[^>]+>", " ", m.group(1))
    return html.unescape(re.sub(r"\s+", " ", plain)).strip()


def lint_html(
    markup: str,
    *,
    surface: str = "model",
    v3: bool = True,
    title: str = "",
    max_bytes: int = 4800,
) -> list[str]:
    if surface not in ("model", "version"):
        raise ValueError(f"surface must be 'model' or 'version', got {surface!r}")
    auditor = _SanitizerAuditor(surface)
    auditor.feed(markup)
    auditor.close()
    errs = list(auditor.errors)
    plain = html.unescape(re.sub(r"<[^>]+>", " ", markup))

    if surface == "model":
        for label, pat in BASE_BANNED_PATTERNS:
            if pat.search(markup) or pat.search(plain):
                errs.append(f"[copy] Banned boilerplate: {label}")

    if v3:
        for label, pat in V3_BANNED_PATTERNS:
            if pat.search(markup) or pat.search(plain):
                errs.append(f"[v3] Forbidden template/slop element: {label}")
        if title and ("—" in title or "\u2014" in title):
            errs.append("[v3] Em-dash forbidden in model title; use short '<Name> [<Backbone>]' format")
        if surface == "model":
            if not re.search(r"<h[23][^>]*>\s*quick\s*start\b", markup, re.I):
                errs.append("[v3] Model card missing mandatory <h3>Quick Start</h3> section")
            byte_len = len(markup.encode("utf-8"))
            if byte_len > max_bytes:
                errs.append(f"[v3] Model card exceeds size ceiling ({byte_len}B > {max_bytes}B)")
    return errs


def lint_job_files(paths: list[Path], *, v3: bool = True) -> list[str]:
    files: list[Path] = []
    for pt in paths:
        if pt.is_dir():
            files.extend(sorted(pt.rglob("model-job*.json")))
        else:
            files.append(pt)
    openers: dict[str, list[str]] = {}
    failures: list[str] = []
    for jf in files:
        data = json.loads(jf.read_text(encoding="utf-8"))
        desc = data.get("descriptionHtml", "")
        if desc:
            for e in lint_html(desc, surface="model", v3=v3, title=data.get("name", "")):
                failures.append(f"{jf}: {e}")
            words = re.findall(r"[a-z0-9]+", extract_opening_text(desc).lower())
            if len(words) >= 4:
                openers.setdefault(" ".join(words[:4]), []).append(str(jf))
        v_obj = data.get("version") or {}
        v_desc = v_obj.get("descriptionHtml") or v_obj.get("description") or ""
        if v_desc:
            for e in lint_html(v_desc, surface="version", v3=v3):
                failures.append(f"{jf} (version): {e}")
    for stem, matches in openers.items():
        if len(matches) > 1:
            failures.append(f"[dedup] Duplicate 4-word opening {stem!r} across: {', '.join(matches)}")
    return failures


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Civitai HTML sanitizer & Copy v3.0 anti-template linter.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_lint = sub.add_parser("lint", help="Lint an HTML file.")
    p_lint.add_argument("html_file", type=Path)
    p_lint.add_argument("--surface", choices=("model", "version"), default="model")
    p_lint.add_argument("--title", default="")
    p_lint.add_argument("--no-v3", action="store_true", help="Run sanitizer + base checks only.")

    p_jobs = sub.add_parser("lint-jobs", help="Lint one or more model-job*.json files or directories.")
    p_jobs.add_argument("paths", nargs="+", type=Path)
    p_jobs.add_argument("--no-v3", action="store_true")

    args = ap.parse_args(argv)
    if args.cmd == "lint":
        markup = args.html_file.read_text(encoding="utf-8")
        errs = lint_html(markup, surface=args.surface, v3=not args.no_v3, title=args.title)
        if errs:
            for e in errs:
                print(f"FAIL: {e}", file=sys.stderr)
            return 1
        print(f"PASS: {args.html_file} ({args.surface}, {len(markup.encode('utf-8'))}B)")
        return 0

    failures = lint_job_files(args.paths, v3=not args.no_v3)
    if failures:
        for f in failures:
            print(f"FAIL: {f}", file=sys.stderr)
        return 1
    print(f"PASS: all checked job files passed sanitizer + copy gates.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
