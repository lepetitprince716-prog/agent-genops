#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Check an image prompt against the rules of its model family: python3 prompt_lint.py --help"""

from __future__ import annotations

import argparse
import os
import re
import sys
from collections import Counter
from pathlib import Path

if sys.version_info < (3, 10):
    sys.exit("prompt_lint.py needs Python 3.10 or newer")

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
    sys.exit(f"prompt_lint.py needs the comfyui skill and found none in {', '.join(map(str, PLACES))}: copy the "
             f"folder that holds the comfyui skill's SKILL.md and scripts/ (comfyui/skills/comfyui in the repository) to "
             f"{SKILL.parent / 'comfyui'}, keeping the name comfyui")
sys.path.insert(0, str(SCRIPTS))

from comfykit import presets  # noqa: E402
from comfykit.report import EXIT_USAGE, Report, shell_quote  # noqa: E402

QUALITY = ("masterpiece", "best quality", "high quality", "amazing quality", "very aesthetic", "absurdres", "highres",
           "ultra detailed", "ultra-detailed", "extremely detailed", "8k", "4k", "uhd")
LOOK = ("bokeh", "lens flare", "glowing", "sparkles", "cinematic lighting", "hyperrealistic", "shiny skin",
        "perfect face", "vibrant colors", "vibrant colours")
TEXT_MAGNETS = ("sign", "signboard", "poster", "logo", "label", "banner", "newspaper", "book cover", "magazine cover",
                "billboard", "caption", "menu", "graffiti")
SCORE = re.compile(r"\bscore_\d(?:_up)?\b")
NEGATION = re.compile(r"\b(?:no|without|not|never)\s+[a-z][a-z-]*", re.I)
WEIGHTED = re.compile(r"(?<!\\)\([^()]*:\s*-?\d+(?:\.\d+)?\)")
BRACKETS = re.compile(r"\[[^\]]+\]|\{[^}]+\}")
INNER_PAREN = re.compile(r"\S\s*(?<!\\)\(([^():]+)(?<!\\)\)")
COUNT_TAG = re.compile(r"\b(\d)\+?(girl|boy)s?\b")
PERSON = re.compile(r"\b(?:\d\+?(?:girl|boy)s?|girl|boy|woman|man|women|men|person|people)\b")
UNDERSCORED = re.compile(r"\b[a-z0-9]+_[a-z0-9_]+\b")


def has_phrase(text: str, phrase: str) -> bool:
    return re.search(r"(?<![\w-])" + re.escape(phrase) + r"(?![\w-])", text) is not None


def fragments(text: str) -> list[str]:
    return [f.strip() for f in re.split(r"[,\n]", text) if f.strip()]


def looks_like_tags(text: str) -> bool:
    parts = fragments(text)
    if UNDERSCORED.search(text) and not text.strip().endswith("."):
        return True
    if len(parts) < 5:
        return False
    words = sorted(len(p.split()) for p in parts)
    return words[len(words) // 2] <= 3


def looks_like_sentences(text: str) -> bool:
    parts = fragments(text)
    words = sum(len(p.split()) for p in parts)
    return bool(parts) and words / len(parts) >= 7


class Lint:
    def __init__(self, report: Report, text: str, negative: str | None, family_id: str | None, fam: dict | None,
                 cfg: float | None):
        self.r, self.text, self.low = report, text, text.lower()
        self.negative = negative
        self.fid, self.fam = family_id or "", fam or {}
        self.facts = self.fam.get("prompt", {})
        default = (self.fam.get("settings") or {}).get("default") or {}
        self.cfg = cfg if cfg is not None else default.get("cfg")

    def run(self) -> None:
        for check in (self.length, self.form, self.quality, self.weights, self.counts, self.negatives,
                      self.negation, self.look, self.text_magnets, self.anima, self.duplicates):
            check()

    def length(self) -> None:
        if len(self.text.split()) < 4:
            self.r.warn("very short prompt: say who or what, doing what, where, and in what light")

    def form(self) -> None:
        form = self.facts.get("form")
        if form == "sentences" and looks_like_tags(self.text):
            self.r.warn("this family reads sentences, and the prompt is a tag list: write one to three plain "
                        "sentences (who, doing what, where, light, style)")
        elif form == "tags" and looks_like_sentences(self.text) and not looks_like_tags(self.text):
            self.r.warn("this family was trained on Danbooru tags: write the prompt as comma-separated tags")
        elif form == "xml" and "<" not in self.text:
            self.r.warn("this family reads XML-structured prompts (tags inside <...> sections, see its docs)")

    def quality(self) -> None:
        found = [q for q in QUALITY if has_phrase(self.low, q)]
        scores = sorted(set(SCORE.findall(self.low)))
        rule = self.facts.get("quality_tags")
        if rule == "none" and (found or scores):
            self.r.fail(f"quality or score tags {', '.join(found + scores)}: this family draws worse with them; "
                        "remove them")
            return
        if scores and rule != "score prefix":
            self.r.warn(f"{', '.join(scores)}: score tags belong to Pony-based models; this family reads them as "
                        "noise, remove them")
        if rule == "score prefix" and "score_9" not in self.low:
            self.r.warn("Pony models expect the score prefix first: score_9, score_8_up, score_7_up, score_6_up, "
                        "score_5_up, score_4_up")
        if rule == "card" and not found:
            card = [n for n in self.fam.get("notes", []) + [self.fam.get("prompt_style", "")]
                    if "quality" in n.lower() and ("card" in n.lower() or ":" in n) and "negative" not in n.lower()]
            pages = [src["url"] for src in self.fam.get("sources", []) if src.get("kind") == "official"]
            where = card[0] if card else ("see " + pages[0] if pages else "see the model card")
            self.r.info("the model card's quality tags are not in the prompt: " + where)
        if self.facts.get("form") == "sentences" and found:
            self.r.warn(f"quality tags {', '.join(found)}: this family was trained on captions; they push a "
                        "generic look and take space. Name the medium and technique instead (oil on canvas, "
                        "cel shading, 35mm film photo)")

    def weights(self) -> None:
        weighted = WEIGHTED.findall(self.text)
        emphasis = [p for p in fragments(self.text) if p.startswith("(") and p.endswith(")")]
        shown = list(dict.fromkeys(weighted + emphasis))[:3]
        if self.facts.get("weights") == "plain text" and shown:
            self.r.fail(f"weights {', '.join(shown)}: ComfyUI turns weight parsing off for this "
                        "family's text encoder, so brackets and numbers reach the model as text. Say it in words "
                        "(a large, bright red scarf)")
        if BRACKETS.search(self.text):
            self.r.warn(f"{BRACKETS.search(self.text).group(0)}: ComfyUI reads only ( ) as weights; [ ] and {{ }} stay "
                        "in the prompt as characters. Remove them")
        if self.facts.get("weights") == "applied":
            for part in fragments(self.text):
                inner = INNER_PAREN.search(part)
                if inner and not part.startswith("("):
                    escaped = part.replace("(", "\\(").replace(")", "\\)")
                    self.r.warn(f"'{part}': ComfyUI reads ({inner.group(1)}) as emphasis. If the brackets are part "
                                f"of a tag name, write them with backslashes: {escaped}")
                    break

    def counts(self) -> None:
        numbers: dict[str, set[str]] = {}
        for n, kind in COUNT_TAG.findall(self.low):
            numbers.setdefault(kind, set()).add(n)
        clash = [kind for kind, ns in numbers.items() if len(ns) > 1]
        if clash:
            self.r.fail(f"the prompt names different numbers of {' and '.join(k + 's' for k in clash)}: keep one count tag")
        people = sum(int(max(ns)) for ns in numbers.values()) if numbers else 0
        if has_phrase(self.low, "solo") and (people > 1 or "multiple girls" in self.low or "multiple boys" in self.low):
            self.r.fail("'solo' together with more than one person: remove one of them")

    def negatives(self) -> None:
        if self.negative and self.cfg is not None and float(self.cfg) == 1.0:
            self.r.warn("the negative prompt does nothing at cfg 1: ComfyUI skips the negative pass there. "
                        "Describe what you want in the positive prompt instead")

    def negation(self) -> None:
        found = sorted({m.group(0).lower() for m in NEGATION.finditer(self.text)})
        if found:
            where = ("put the unwanted things in the negative prompt" if self.cfg is None or float(self.cfg) > 1
                     else "describe what is there instead (bare head, empty street)")
            self.r.warn(f"{', '.join(found[:4])}: image models draw the nouns they read, so 'no hat' can add a hat; "
                        + where)

    def look(self) -> None:
        found = [w for w in LOOK if has_phrase(self.low, w)]
        if found:
            self.r.warn(f"{', '.join(found)}: these words push the generic AI look; name one real light source and "
                        "where it falls instead")

    def text_magnets(self) -> None:
        found = [w for w in TEXT_MAGNETS if has_phrase(self.low, w)]
        if found and '"' not in self.text:
            fix = ("end the prompt with 'no text'" if self.facts.get("form") == "sentences"
                   else "add 'text, watermark' to the negative prompt (works at cfg above 1)")
            self.r.info(f"{', '.join(found)}: these invite letters; if you want no text, {fix}")

    def anima(self) -> None:
        if not self.fid.startswith("anima"):
            return
        if WEIGHTED.search(self.text) or "((" in self.text:
            self.r.warn("Anima: write intensity in words; (x:1.5) and ((x)) are not used on this line")
        under = [u for u in UNDERSCORED.findall(self.low) if not u.startswith("score_")]
        if under:
            self.r.warn(f"{', '.join(under[:4])}: Anima tags use spaces, not underscores "
                        f"({under[0].replace('_', ' ')})")
        if PERSON.search(self.low):
            if "hair" not in self.low:
                self.r.warn("Anima: name the hair colour and length of each person")
            if "eyes" not in self.low:
                self.r.warn("Anima: name the eye colour of each person")
        if re.search(r"[぀-ヿ一-鿿]", self.text):
            self.r.warn("Anima: write the prompt in English")

    def duplicates(self) -> None:
        counts = Counter(f.lower() for f in fragments(self.text))
        twice = [f for f, n in counts.items() if n > 1]
        if twice:
            self.r.info(f"repeated: {', '.join(twice[:4])}")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="prompt_lint.py", description="Check an image prompt against its model family's rules.")
    p.add_argument("prompt", help="the positive prompt, in quotes")
    p.add_argument("--model", help="model file name, for example z_image_turbo_bf16.safetensors")
    p.add_argument("--family", help="family id from comfy.py preset --list")
    p.add_argument("--negative", help="the negative prompt")
    p.add_argument("--cfg", type=float, help="the cfg you render with (default: the family's tested cfg)")
    p.add_argument("--workflow", help="API workflow to render with once the prompt passes")
    p.add_argument("--json", action="store_true", help="print the report as JSON")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    python = "python" if os.name == "nt" else "python3"
    report = Report("prompt_lint.py", prog=f"{python} {shell_quote(SCRIPT)}")
    table = presets.families()
    family_id = args.family
    if family_id and family_id not in table:
        report.fail(f"unknown family {family_id!r}: the command below lists the family ids")
        report.next(f"{python} {shell_quote(SCRIPTS / 'comfy.py')} preset --list")
        report.code = EXIT_USAGE
        print(report.render(args.json))
        return report.exit_code
    if not family_id and args.model:
        found = presets.guess(args.model)
        family_id = found[0] if found else None
        if not found:
            report.warn(f"cannot tell the family from {args.model!r}: only the general rules were checked")
    fam = table.get(family_id) if family_id else None
    if fam:
        facts = fam.get("prompt", {})
        cfg = args.cfg if args.cfg is not None else ((fam.get("settings") or {}).get("default") or {}).get("cfg")
        tested = f"; cfg {cfg}" if cfg is not None else ""
        report.info(f"family {family_id}: form {facts.get('form', 'unknown')}; {fam.get('prompt_style', '')}; weights "
                    f"{facts.get('weights', 'unknown')}{tested}")
    elif not args.model:
        report.info("no --model given: only the general rules were checked")
    Lint(report, args.prompt, args.negative, family_id, fam, args.cfg).run()
    report.data.update({"family": family_id, "prompt": args.prompt})
    if any(level == "fail" for level, _ in report.lines):
        report.next("rewrite the prompt so that no FAIL line is left, then run this command again with the new prompt")
    else:
        report.ok("no rule is broken" if not any(level == "warn" for level, _ in report.lines)
                  else "no FAIL; fix each WARN or keep it for a reason you can name")
        if args.workflow:
            render = [f"{python} {shell_quote(SCRIPTS / 'comfy.py')} run {shell_quote(args.workflow)}",
                      f"--prompt {shell_quote(args.prompt)}"]
            if args.negative:
                render.append(f"--negative {shell_quote(args.negative)}")
            report.next(" ".join(render + ["--count 1"]))
        elif not args.model and not args.family:
            report.next("run this command again with --model and the model's file name: that adds the rules of its family")
    print(report.render(args.json))
    return report.exit_code


if __name__ == "__main__":
    sys.exit(main())
