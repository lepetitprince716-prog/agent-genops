"""Command-line interface for gpt-curator."""

import argparse
import json
import sqlite3
from pathlib import Path

from . import __version__, pipeline
from .ledger import Ledger


def _io(parser, *, ledger=True):
    parser.add_argument("--input", type=Path, required=True, help="directory of candidate images")
    parser.add_argument("--out-dir", type=Path, required=True, help="directory for reports and exports")
    parser.add_argument("--recursive", action="store_true")
    if ledger:
        parser.add_argument("--ledger", type=Path, required=True, help="SQLite ledger, such as verdicts.sqlite")


def _sfw(parser):
    gate = parser.add_mutually_exclusive_group()
    gate.add_argument("--sfw-gate-cmd", help="quoted gate command; {files} expands to image arguments")
    gate.add_argument("--allow-unverified-sfw", action="store_true", help="bypass the gate for trusted inputs")


def _visual(parser, model="gpt-6.2-sol", effort="medium"):
    parser.add_argument("--task", choices=("style", "character", "concept"), default="style")
    parser.add_argument("--brief", default="")
    parser.add_argument("--model", default=model)
    parser.add_argument("--effort", default=effort)
    parser.add_argument("--timeout-s", type=int, default=300, help="timeout per Codex attempt")


def _pixels(parser):
    parser.add_argument("--min-short-side", type=int, default=512)
    parser.add_argument("--max-aspect-ratio", type=float, default=3.0)
    parser.add_argument("--near-dup-hamming", type=int, default=4)
    parser.add_argument("--drop-monochrome", action="store_true")
    parser.add_argument("--skip-pixels", action="store_true", help="only check hashes and the SFW gate")


def _screen(parser):
    parser.add_argument("--anchors", type=Path, nargs="+", help="up to three anchor files, or directories")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--grid-size", type=int, default=9)
    parser.add_argument("--deep-borderline", action="store_true")
    parser.add_argument("--deep-model", default="gpt-6.2-sol")
    parser.add_argument("--deep-effort", default="xhigh")
    parser.add_argument("--dry-run", action="store_true", help="write a plan without calling Codex")


def _freeze(parser):
    parser.add_argument("--min-craft-score", type=int, default=7)
    parser.add_argument("--copy-mode", choices=("copy", "hardlink"), default="copy")
    parser.add_argument("--pretrain-gate-cmd", help="command to verify the staged {dataset} or {files}")


def _parser():
    parser = argparse.ArgumentParser(prog="gpt-curator", description="Curate SFW image pools with Codex.")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)

    scout = commands.add_parser("scout", help="grade a spread sample from a source")
    _io(scout, ledger=False)
    _visual(scout)
    _sfw(scout)
    scout.add_argument("--no-pack-sheet", dest="pack_sheet", action="store_false",
                       help="attach sampled files directly instead of packing a 4x3 contact sheet")

    prefilter = commands.add_parser("prefilter", help="check hashes, pixels, and SFW gate results")
    _io(prefilter)
    _pixels(prefilter)
    _sfw(prefilter)

    screen = commands.add_parser("screen", help="screen numbered grids and optionally audit borderline plates")
    _io(screen)
    _visual(screen)
    _screen(screen)
    _pixels(screen)
    _sfw(screen)

    audit = commands.add_parser("audit-pool", help="audit effective KEEP plates as one pool")
    _io(audit)
    _visual(audit, model="gpt-6.2-astra", effort="max")
    _sfw(audit)
    audit.add_argument("--rubric-hash")
    audit.add_argument("--min-images", type=int, default=55)
    audit.add_argument("--min-craft-score", type=int, default=1)
    audit.add_argument("--dry-run", action="store_true", help="compute metrics without calling Codex")

    freeze = commands.add_parser("freeze", help="export effective KEEP plates and their hashes")
    _io(freeze)
    freeze.add_argument("--rubric-hash")
    _freeze(freeze)

    run = commands.add_parser("run", help="prefilter, screen, audit, and freeze only on GO")
    _io(run)
    _visual(run)
    _screen(run)
    _pixels(run)
    _sfw(run)
    _freeze(run)
    run.add_argument("--min-images", type=int, default=55)
    run.add_argument("--audit-model", default="gpt-6.2-astra")
    run.add_argument("--audit-effort", default="max")

    stats = commands.add_parser("stats", help="show ledger totals")
    stats.add_argument("--ledger", type=Path, required=True)
    return parser


def main(argv=None):
    parser = _parser()
    options = vars(parser.parse_args(argv))
    command = options.pop("command")
    try:
        if options.get("timeout_s", 300) <= 0:
            raise ValueError("timeout-s must be positive")
        dry_run = options.get("dry_run", False)
        if command == "stats":
            output = Ledger(options["ledger"]).stats()
        else:
            input_dir = options.pop("input")
            out_dir = options.pop("out_dir")
            if input_dir.resolve() == out_dir.resolve() or out_dir.resolve().is_relative_to(input_dir.resolve()):
                raise ValueError("out-dir must be outside the input directory")
            if "ledger" in options:
                options["ledger"] = Ledger(options["ledger"])
            if command == "prefilter":
                report = pipeline.prefilter(input_dir, out_dir, **options)
                output = {"accepted": len(report.accepted), "rejected": len(report.rejected)}
            elif command == "run":
                screen_options = {key: options.pop(key) for key in (
                    "task", "brief", "model", "effort", "timeout_s", "anchors", "workers", "grid_size",
                    "deep_borderline", "deep_model", "deep_effort", "dry_run",
                )}
                audit_options = {
                    "model": options.pop("audit_model"), "effort": options.pop("audit_effort"),
                    "min_images": options.pop("min_images"), "timeout_s": screen_options["timeout_s"],
                }
                freeze_options = {key: options.pop(key) for key in (
                    "min_craft_score", "copy_mode", "pretrain_gate_cmd",
                )}
                output = pipeline.run(input_dir, out_dir, screen_options=screen_options,
                                      audit_options=audit_options, freeze_options=freeze_options, **options)
            else:
                operation = {"scout": pipeline.scout, "screen": pipeline.screen,
                             "audit-pool": pipeline.audit_pool, "freeze": pipeline.freeze}[command]
                report = operation(input_dir, out_dir, **options)
                keys = ("verdict", "rubric_hash", "stats", "metrics", "count", "dry_run")
                output = {key: report[key] for key in keys if key in report}
        print(json.dumps(output, ensure_ascii=False))
        if command in ("run", "audit-pool") and not dry_run:
            return int(output["verdict"] != "GO")
        return 0
    except (ValueError, OSError, RuntimeError, sqlite3.Error) as exc:
        parser.exit(2, f"{parser.prog}: {exc}\n")
