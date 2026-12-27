# SPDX-License-Identifier: Apache-2.0
"""`comfy.py` command line: doctor, models, nodes, inspect, run, sweep, explain, preset, queue."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

from . import doctor, explain, graph as graphlib, kit, models as modellib, nodes as nodelib, png, presets, repair, runner, sweep
from .client import Client, ServerError
from .report import EXIT_HOLD, EXIT_PROBLEM, EXIT_USAGE, Report, shell_quote

SHOW = 70
SCRIPT = Path(__file__).resolve().parents[1] / "comfy.py"


def _short(value) -> str:
    text = json.dumps(value, ensure_ascii=False) if not isinstance(value, str) else repr(value)
    return text if len(text) <= SHOW else text[:SHOW - 3] + "..."


def _client(args) -> Client:
    return Client(args.url, timeout=args.http_timeout)


def _console_step(report: Report, lead: str = "") -> None:
    report.next(f"{lead}save the last 40 lines of the ComfyUI console as comfyui-console.txt in the current "
                "folder, then " + report.cmd("explain --log comfyui-console.txt"))


def _unexplained(report: Report, status: str) -> None:
    """The next step after a job failure that no known pattern explains."""
    if status == "timeout":
        report.next("ComfyUI may still be working on it; see its queue: " + report.cmd("queue"))
    else:
        _console_step(report, "this error matched no known pattern: ")


def _server_error(report: Report, exc: ServerError) -> Report:
    report.fail(str(exc))
    if exc.kind == "http" and (exc.status or 0) >= 500:
        _console_step(report, "ComfyUI answered with an error: ")
    else:
        report.next(report.cmd("doctor") + "   (finds the server or tells you how to start it)")
        report.code = EXIT_HOLD
    return report


def _wait_for_idle(report: Report, client: Client, args) -> bool:
    try:
        runner.ensure_idle(client, args.wait_queue)
    except runner.Busy as exc:
        report.fail(f"server busy: {exc}")
        if args.wait_queue:
            report.next("the queue stayed busy: tell the user, and run the same command again once it is empty")
        else:
            report.next("tell the user; if they agree to wait up to 10 minutes, run: "
                        + _rerun(args, extra="--wait-queue 600", without="--wait-queue"))
        report.code = EXIT_HOLD
        return False
    except ServerError as exc:
        _server_error(report, exc)
        return False
    return True


def _load(report: Report, path_text: str, hint: bool = True) -> dict | None:
    path = Path(path_text)
    try:
        if path.is_file():
            return graphlib.load(path)
        problem = f"file not found: {path}"
    except graphlib.GraphError as exc:
        problem = str(exc)
    report.fail(problem)
    if hint:
        report.next("pass the path of an API-format workflow (in ComfyUI: Comfy menu > File > Export (API)) "
                    "or of a PNG that ComfyUI saved")
    report.code = EXIT_USAGE
    return None


def _negative_seed(report: Report, args) -> bool:
    if args.seed is None or args.seed >= 0:
        return False
    note = " (-1 does not mean random here)" if args.seed == -1 else ""
    report.fail(f"--seed {args.seed}: a seed is a whole number from 0 up{note}")
    report.next("run it without --seed: " + _rerun(args, without="--seed"))
    report.code = EXIT_USAGE
    return True


def _own_seed(kept: graphlib.KeptSeed, patch: graphlib.Patch) -> str:
    """The --set that gives the sampler's seed input a number of its own: the seed asked for, else the number
    ComfyUI reads there now."""
    start = patch.seed if patch.seed is not None else kept.start
    return "--set " + shell_quote(f"{kept.node}.{kept.name}={start}")


def _patch(args) -> graphlib.Patch:
    patch = graphlib.Patch(
        prompt=args.prompt, negative=args.negative, seed=args.seed, steps=args.steps, cfg=args.cfg,
        denoise=args.denoise, sampler_name=args.sampler, scheduler=args.scheduler, batch=args.batch,
    )
    if args.size:
        patch.width, patch.height = sweep.parse_size(args.size)
    patch.sets = [graphlib.parse_set(s) for s in args.set or []]
    return patch


def _explain_into(report: Report, entries: list[dict]) -> None:
    for entry in entries[:2]:
        report.info(f"likely cause [{entry['id']}]: {entry['cause']}")
        for step in entry["fix"]:
            report.next(step)


def cmd_doctor(args) -> Report:
    report = Report("comfy.py doctor", prog=args.prog)
    if args.comfy_dir:
        doctor.install_folder(report, Path(args.comfy_dir).expanduser())
        if not args.server:
            return report
    try:
        info = doctor.server(report, _client(args), explicit_url=bool(args.url))
    except ServerError as exc:
        report.fail(str(exc))
        _console_step(report, "ComfyUI answered but could not list its nodes: ")
        return report
    if info is not None and args.workflow:
        graph = _load(report, args.workflow)
        if graph is not None:
            doctor.workflow(report, graph, info, args.workflow)
    elif info is not None and not report.next_steps:
        report.next("to check a workflow before running it, add --workflow and the workflow's path to the same command")
    return report


def cmd_models(args) -> Report:
    report = Report("comfy.py models", prog=args.prog)
    try:
        info = _client(args).object_info()
    except ServerError as exc:
        return _server_error(report, exc)
    options = modellib.loader_options(info)
    if args.kind:
        options = {k: v for k, v in options.items() if args.kind.lower() in k.lower()}
    shown = 0
    for key, names in options.items():
        if args.find:
            names = [n for n in names if args.find.lower() in n.lower()]
        if not names:
            continue
        report.info(f"{key} ({len(names)}):")
        for name in names:
            report.info(f"  {name}")
            shown += 1
    report.data["options"] = options
    if not shown:
        report.warn("nothing matched")
    return report


def cmd_nodes(args) -> Report:
    report = Report("comfy.py nodes", prog=args.prog)
    graph = _load(report, args.workflow)
    if graph is None:
        return report
    types = graphlib.node_types(graph)
    report.info(f"{len(types)} node type(s): {', '.join(types)}")
    missing = types
    try:
        info = _client(args).object_info()
        missing = sorted(t for t in types if t not in info)
        if missing:
            report.fail(f"not installed on {_client(args).base}: {', '.join(missing)}")
        else:
            report.ok("all node types are installed")
    except ServerError as exc:
        report.warn(f"server not reachable ({exc}); looking up every node type")
    report.data["missing"] = missing
    if args.lookup and missing:
        try:
            node_map = nodelib.load_map(refresh=args.refresh)
        except Exception as exc:  # network and JSON errors alike end in the same advice
            report.warn(f"cannot load the custom-node map: {exc}")
            report.next("search the node name at https://registry.comfy.org or in ComfyUI-Manager")
            return report
        found = nodelib.lookup(missing, node_map)
        report.data["packs"] = found
        for node_type, packs in found.items():
            if packs:
                report.info(f"{node_type}: " + "; ".join(f"{p['title']} <{p['repo']}>" for p in packs[:3]))
            elif node_type in missing:
                report.warn(f"{node_type}: no pack found in the public map")
        repos = sorted({p["repo"] for packs in found.values() for p in packs[:1]})
        for repo in repos:
            report.next(f"install {repo} with ComfyUI-Manager (Custom Nodes Manager > search) or git clone it into ComfyUI/custom_nodes/, then restart ComfyUI")
    elif missing:
        report.next(report.cmd(f"nodes {shell_quote(args.workflow)} --lookup") + "   (finds which packs provide them)")
    return report


def cmd_inspect(args) -> Report:
    report = Report("comfy.py inspect", prog=args.prog)
    graph = _load(report, args.workflow)
    if graph is None:
        return report
    info = graphlib.describe(graph)
    report.data.update(info)
    report.info(f"{info['nodes']} nodes; main sampler: {info.get('main_sampler') or 'none found'}")
    for key in ("positive", "negative", "negative_state", "size", "batch", "settings", "outputs"):
        if key in info:
            report.info(f"{key}: {info[key]}")
    if not info.get("positive"):
        report.warn("no prompt text found on the positive path: use --set NODE.INPUT=... to change prompts")
    return report


def _apply(report: Report, graph: dict, patch: graphlib.Patch) -> dict | None:
    try:
        result = graphlib.apply(graph, patch)
    except graphlib.GraphError as exc:
        report.fail(str(exc))
        report.next("correct the value the FAIL line names and run the same command again")
        report.code = EXIT_USAGE
        return None
    for change in result.changes:
        report.info(f"set #{change.node_id}.{change.input_name}: {_short(change.old)} -> {_short(change.new)}")
    for warning in result.warnings:
        report.warn(warning)
    return result.graph


def cmd_run(args) -> Report:
    report = Report("comfy.py run", prog=args.prog)
    if _negative_seed(report, args):
        return report
    graph = _load(report, args.workflow)
    if graph is None:
        return report
    try:
        patch = _patch(args)
    except graphlib.GraphError as exc:
        report.fail(str(exc))
        report.next("correct the value the FAIL line names and run the same command again")
        report.code = EXIT_USAGE
        return report
    patched = _apply(report, graph, patch)
    if patched is None:
        return report
    count = max(1, args.count)
    seeds = runner.seeds_for(patched, patch.seed, count)
    if count > 1 and seeds[0] is None:
        kept = runner.seed_kept_by(patched)
        if runner.seed_slots(patched):
            report.fail(f"--count {count}: the workflow's seed is negative, which seed nodes read as random, "
                        "so there is no number to count up from")
            report.next("give the first seed yourself: " + _rerun(args, extra="--seed 1"))
        elif kept:
            report.fail(f"--count {count}: the sampler's seed comes from node {kept.source}, {kept.why}, so it is "
                        f"left alone and all {count} images would be the same")
            report.next("give the sampler a seed of its own: " + _rerun(args, extra=_own_seed(kept, patch)))
        else:
            report.fail(f"--count {count}: the workflow has no seed input on its sampler, "
                        f"so all {count} images would be the same")
            report.next("render one image instead: " + _rerun(args, without="--count"))
        report.code = EXIT_USAGE
        return report
    if args.save:
        Path(args.save).write_text(json.dumps(patched, indent=2, ensure_ascii=False), encoding="utf-8")
        report.ok(f"wrote the changed graph to {args.save}")
    if args.dry_run:
        report.next("to render: " + _rerun(args, drop="--dry-run"))
        return report

    client = _client(args)
    if not _wait_for_idle(report, client, args):
        return report

    out_dir = Path(args.out)
    results: list[runner.JobResult] = []

    def progress(message: str) -> None:
        if not args.json:
            print(message, file=sys.stderr)

    for index, seed in enumerate(seeds):
        job_graph = patched
        if seed is not None and (count > 1 or patch.seed is not None):
            job_graph = graphlib.apply(patched, graphlib.Patch(seed=seed)).graph
        try:
            result = runner.run_once(client, job_graph, out_dir, args.label, seed, args.timeout, log=progress)
        except ServerError as exc:
            saved = [name for done in results for name in done.files]
            if saved:
                report.info("saved before the error: " + ", ".join(saved))
            report.data["results"] = [r.__dict__ for r in results]
            return _server_error(report, exc)
        results.append(result)
        if result.status in ("invalid", "failed", "timeout"):
            report.fail(f"job {index + 1}/{count} {result.status}")
            for line in result.error[:12]:
                report.info(line)
            if result.fixes:
                sets = " ".join(f"--set {shell_quote(f)}" for f in result.fixes)
                report.next(_rerun(args, extra=sets) + "   (if those are the files you meant)")
            if result.explanation:
                _explain_into(report, result.explanation)
            elif not result.fixes:
                _unexplained(report, result.status)
            break
        files = ", ".join(result.files) or "no files (the graph has no Save/Preview node?)"
        for name in result.files:
            if name.lower().endswith(".png"):
                try:
                    flat = png.flat_color(Path(name))
                except (png.PNGError, OSError) as exc:
                    report.warn(f"{name} cannot be read back ({exc}); open it to check that it saved whole")
                    flat = None
                if flat:
                    report.warn(f"{name} is one flat color (brightness {flat['mean']:.0f} of 255)")
                    report.next(report.cmd('explain "black image"') if flat["mean"] < 16 else
                                "open the image: one flat color usually means a wrong VAE or a broken model file")
        tag = " (cached: nothing re-ran; change the seed or a setting)" if result.status == "cached" else ""
        seed_text = f" seed {seed}" if seed is not None else ""
        report.ok(f"job {index + 1}/{count}{seed_text} in {result.seconds:.1f} s{tag}: {files}")
        if index == 0 and count >= 3:
            minutes = runner.estimate_minutes(result.seconds, count - 1)
            report.info(f"smoke done; the other {count - 1} should take about {minutes:.1f} min "
                        "(the first image includes model loading, so this is an upper estimate)")
            if minutes > args.max_minutes:
                report.warn(f"estimate is over --max-minutes {args.max_minutes:g}; stopped after the smoke image")
                report.next("look at the smoke image; if it is right: "
                            + _rerun(args, extra=f"--max-minutes {int(minutes) + 5}"))
                break
    report.data["results"] = [r.__dict__ for r in results]
    report.data.update(runner.summarize(results))
    if results and results[-1].status in ("ok", "cached"):
        report.next("open the image(s) at full size and check hands, faces, text and edges before calling it done")
        if count == 1:
            _more_images(report, args, patched, patch)
    return report


def _more_images(report: Report, args, graph: dict, patch: graphlib.Patch) -> None:
    """After one image: how to render more of the same workflow, or why it cannot."""
    if runner.seeds_for(graph, patch.seed, 1)[0] is not None:
        report.next("if this one is right, add --count N to the same command to render more")
        return
    kept = runner.seed_kept_by(graph)
    if runner.seed_slots(graph):
        report.next("the workflow's seed is negative, which seed nodes read as random; for a seed you can repeat, "
                    "run: " + _rerun(args, extra="--seed 1"))
    elif kept:
        report.next(f"the sampler's seed comes from node {kept.source}, {kept.why}; to change it or render more, "
                    "give the sampler a seed of its own: " + _rerun(args, extra=_own_seed(kept, patch)))
    else:
        report.info("this workflow has no seed input on its sampler, so it renders the same image every time")


def cmd_fix(args) -> Report:
    report = Report("comfy.py fix", prog=args.prog)
    if _negative_seed(report, args):
        return report
    image = Path(args.image)
    size = png.dimensions(image) if image.is_file() else None
    if size is None:
        report.fail(f"{image} is not a PNG file" if image.is_file() else f"file not found: {image}")
        report.next("pass a PNG that ComfyUI saved (it carries its workflow)")
        report.code = EXIT_USAGE
        return report
    workflow = _load(report, args.workflow or args.image, hint=bool(args.workflow))
    if workflow is None:
        if not args.workflow:
            report.next("ask the user for the API workflow this image was made with (in ComfyUI: Comfy menu > File > "
                        "Export (API)), then add --workflow and that file's path to the same command")
        return report
    try:
        boxes = ([repair.parse_box(args.box, *size)] if args.box else []) \
            + [repair.point_box(point, *size) for point in dict.fromkeys(args.at or [])] \
            + [repair.area_box(area, *size) for area in dict.fromkeys(args.where or [])]
        if not boxes:
            raise repair.RepairError("say where to repaint: --at X,Y (fractions, 0.5,0.5 is the centre), --where "
                                     + "|".join(repair.AREAS) + " or --box x0,y0,x1,y1")
        family = next(iter(presets.guess_graph(workflow)), None)
        native = (family and presets.native_long_side(family)) or 1024
        long_side = args.long_side or min(native, max(size))
        graphs = [repair.build(workflow, image.name, size, box, args.denoise, args.seed, args.add or "", long_side)
                  for box in boxes]
    except (repair.RepairError, graphlib.GraphError) as exc:
        report.fail(str(exc))
        if isinstance(exc, repair.RepairError):
            report.next("ask the user which part of the picture to repaint if they have not said, then run the same "
                        "command with --where, --at or --box as the FAIL line describes")
        report.code = EXIT_USAGE
        return report
    origin = f" ({family}'s own size)" if family and not args.long_side and long_side == native else ""
    for box, (_, seed) in zip(boxes, graphs):
        noise = f"seed {seed}" if seed is not None else "no seed (this workflow's sampler takes none)"
        report.info(f"repainting x {box[0]}-{box[2]}, y {box[1]}-{box[3]} of {size[0]}x{size[1]} at denoise "
                    f"{args.denoise}, {noise}; the area is rendered with a long side of {long_side} px{origin}")
    if args.save:
        Path(args.save).write_text(json.dumps(graphs[0][0], indent=2, ensure_ascii=False), encoding="utf-8")
        report.ok(f"wrote the repaint graph to {args.save}")
    if args.dry_run:
        report.next("to repaint: " + _rerun(args, drop="--dry-run"))
        return report
    client = _client(args)
    if not _wait_for_idle(report, client, args):
        return report
    out_dir = Path(args.out) if args.out else image.resolve().parent
    current, files = image, []
    for index, (graph, seed) in enumerate(graphs, start=1):
        # Each area is repainted on the result of the one before, so several areas end in one file.
        try:
            uploaded = client.upload_image(current, overwrite=False)
        except ServerError as exc:
            return _server_error(report, exc)
        stored = uploaded.get("name", current.name)
        if uploaded.get("subfolder"):
            stored = f"{uploaded['subfolder']}/{stored}"
        for node in graph.values():
            if node["class_type"] == "LoadImage" and node["inputs"].get("image") == image.name:
                node["inputs"]["image"] = stored
        try:
            result = runner.run_once(client, graph, out_dir, f"{image.stem}_fix", seed, args.timeout)
        except ServerError as exc:
            report.data["files"] = files
            return _server_error(report, exc)
        if result.status not in ("ok", "cached") or not result.files:
            problem = result.status if result.status not in ("ok", "cached") else "saved no image"
            report.fail(f"repaint {index}/{len(graphs)}: {problem}")
            for line in result.error[:12]:
                report.info(line)
            if result.explanation:
                _explain_into(report, result.explanation)
            else:
                _unexplained(report, result.status)
            return report
        current = Path(result.files[0])
        files.append(str(current))
        report.ok(f"area {index}/{len(graphs)} repainted in {result.seconds:.1f} s: {current}")
    report.data.update({"files": files, "result": str(current), "boxes": boxes})
    qa = kit.sibling("image-qa", "prompt-qa")
    if qa:
        python = "python" if os.name == "nt" else "python3"
        report.next(f"put the new image on a review sheet: {python} {shell_quote(qa / 'scripts' / 'qa.py')} prepare "
                    f"{shell_quote(current)} --out {shell_quote(out_dir / 'qa-fix')} --url {shell_quote(client.base)}")
    else:
        report.next(f"open {current} at full size and compare the repainted area with the original")
    report.next("if the user says it is still wrong: run the same command again (a new seed each time), or add "
                "--denoise 0.6 for a bigger change")
    return report


def _unsettable_seed_axis(report: Report, args, graph: dict) -> Report:
    """Refuse a sweep over the seed when the workflow's seed cannot be set, naming the axis that works if one does."""
    kept = runner.seed_kept_by(graph)
    if kept:
        report.fail(f"--vary seed: the sampler's seed comes from node {kept.source}, {kept.why}, "
                    "so every cell would get the same seed")
        spec = next(s for s in args.vary if s.split("=", 1)[0].strip() == "seed")
        better = f"{kept.node}.{kept.name}=" + spec.split("=", 1)[1]
        word = next(a for a in args.argv if a == spec or a.endswith("=" + spec))
        report.next("vary the sampler's own seed: " + _rerun(args, swap=(word, word.replace(spec, better))))
    else:
        report.fail("--vary seed: the workflow has no seed input on its sampler, so every cell would be the same")
        report.next("vary another setting: steps, cfg, denoise, sampler, scheduler, size or NODE.INPUT")
    report.code = EXIT_USAGE
    return report


def _sweep_cells(report: Report, graph: dict, base: graphlib.Patch, grid: list) -> list | None:
    """Apply every cell before anything is sent: a setting the graph cannot take would render the same picture twice."""
    cells, first = [], {}
    for i, cell in enumerate(grid, start=1):
        try:
            patch = sweep.cell_patch(base, cell)
        except graphlib.GraphError as exc:
            report.fail(str(exc))
            report.next("correct that --vary value and run the same command again")
            report.code = EXIT_USAGE
            return None
        probe = Report("cell")
        cell_graph = _apply(probe, graph, patch)
        warned = [line for line in probe.lines if line[0] in ("warn", "fail")]
        for line in warned:
            if line not in report.lines:
                report.lines.append(line)
        if cell_graph is None:
            report.fail(f"cell {i}: cannot apply {sweep.label(cell)}")
            report.next("vary only settings this workflow takes: the FAIL lines above say what it lacks")
            report.code = EXIT_USAGE
            return None
        key = json.dumps(cell_graph, sort_keys=True)
        if key in first:
            report.fail(f"cells {first[key]} and {i} ({sweep.label(grid[first[key] - 1])}; {sweep.label(cell)}) "
                        "give the same workflow, so the sheet would show one setting twice")
            report.next("vary only settings this workflow takes (the WARN line above names what it lacks)" if warned
                        else "list each value once: values that mean the same (7 and 7.0) give the same workflow")
            report.code = EXIT_USAGE
            return None
        first[key] = i
        cells.append((cell, cell_graph))
    return cells


def cmd_sweep(args) -> Report:
    report = Report("comfy.py sweep", prog=args.prog)
    if _negative_seed(report, args):
        return report
    graph = _load(report, args.workflow)
    if graph is None:
        return report
    try:
        base = _patch(args)
        axes = sweep.parse_vary(args.vary)
        grid = sweep.cells(axes)
    except graphlib.GraphError as exc:
        report.fail(str(exc))
        report.next("correct the value the FAIL line names and run the same command again")
        report.code = EXIT_USAGE
        return report
    if len(grid) > args.max_cells:
        report.fail(f"{len(grid)} cells is more than --max-cells {args.max_cells}")
        report.next("vary fewer values, or raise --max-cells after checking the time of one cell")
        report.code = EXIT_USAGE
        return report
    if base.seed is None:
        base.seed = runner.seeds_for(graph, None, 1)[0]
    if any(key == "seed" for key, _ in axes) and not runner.seed_slots(graph):
        return _unsettable_seed_axis(report, args, graph)
    cells = _sweep_cells(report, graph, base, grid)
    if cells is None:
        return report
    seeds = [runner.seeds_for(cell_graph, None, 1)[0] for _, cell_graph in cells]
    if None in seeds and runner.seed_slots(graph):
        report.fail("the workflow's seed is negative, which seed nodes read as random, "
                    "so the cells would not share one seed")
        report.next("give the seed yourself: " + _rerun(args, extra="--seed 1"))
        report.code = EXIT_USAGE
        return report
    client = _client(args)
    if not _wait_for_idle(report, client, args):
        return report
    out_dir = Path(args.out) / time.strftime("sweep-%Y%m%d-%H%M%S")
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for i, ((cell, cell_graph), seed) in enumerate(zip(cells, seeds), start=1):
        try:
            result = runner.run_once(client, cell_graph, out_dir, f"cell{i:02d}", seed, args.timeout)
        except ServerError as exc:
            _server_error(report, exc)
            break
        first = result.files[0] if result.files else None
        rows.append({"label": sweep.label(cell), "status": result.status, "seconds": round(result.seconds, 1),
                     "sharpness": sweep.measure(result.files), "file": first})
        if result.status in ("invalid", "failed", "timeout"):
            report.fail(f"cell {i} ({sweep.label(cell)}) {result.status}: {' | '.join(result.error[:3])}")
            if result.explanation:
                _explain_into(report, result.explanation)
            else:
                _unexplained(report, result.status)
            break
        report.ok(f"cell {i}/{len(grid)} {sweep.label(cell)}: {result.seconds:.1f} s")
    if not rows:
        return report
    if len(set(seeds)) > 1:
        lead = ""
    else:
        lead = f"seed {seeds[0]} · " if seeds[0] is not None else "seed from the workflow · "
    sheet = sweep.write_sheet(out_dir, rows, lead + " × ".join(f"{k}: {', '.join(v)}" for k, v in axes))
    report.data["rows"] = rows
    report.ok(f"contact sheet: {sheet}")
    report.next(f"open {sheet} and pick by eye; sharpness only flags blur, it does not rank quality")
    kept = runner.seed_kept_by(graph) if base.seed is not None and not runner.seed_slots(graph) else None
    if kept and (kept.node, kept.name) not in {(n, i) for n, i, _ in base.sets}:
        report.next(f"to compare at seed {base.seed}: " + _rerun(args, extra=_own_seed(kept, base)))
    return report


def cmd_explain(args) -> Report:
    report = Report("comfy.py explain", prog=args.prog)
    text = " ".join(args.text or [])
    if args.prompt_id:
        try:
            history = _client(args).history(args.prompt_id)
        except ServerError as exc:
            return _server_error(report, exc)
        item = history.get(args.prompt_id) if isinstance(history, dict) else None
        text = (explain.error_text_from_history(item) if item else None) or text
        if not text:
            report.warn(f"no error recorded for {args.prompt_id}")
            return report
    if args.log:
        try:
            text = explain.error_text_from_log(Path(args.log).read_text(encoding="utf-8", errors="replace"))
        except OSError as exc:
            report.fail(f"cannot read {args.log}: {exc.strerror or exc}")
            report.next(f"ask the user for the last 40 lines of the ComfyUI console, save them as {args.log}, then run: "
                        + _rerun(args))
            report.code = EXIT_USAGE
            return report
    if not text and not sys.stdin.isatty():
        text = sys.stdin.read()
    if not text.strip():
        report.fail("give the error text, --prompt-id ID, or --log FILE")
        _console_step(report)
        report.code = EXIT_USAGE
        return report
    hits = explain.match(text)
    report.data["matches"] = [{k: v for k, v in h.entry.items() if not k.startswith("_")} for h in hits]
    if not hits:
        report.warn("no known pattern matched")
        report.next(report.cmd("doctor") + "   (checks server, devices, models and nodes)")
        _console_step(report)
        report.code = EXIT_PROBLEM
        return report
    top = hits[0].entry
    report.fail(f"{top['title']}  [{top['id']}]  (matched: {hits[0].matched[:60]!r})")
    report.info(f"cause: {top['cause']}")
    if top.get("check"):
        report.info(f"confirm: {top['check']}")
    for step in top["fix"]:
        report.next(step)
    for url in top.get("sources", [])[:2]:
        report.info(f"source: {url}")
    for hit in hits[1:]:
        report.info(f"also possible: {hit.entry['title']} [{hit.entry['id']}]")
    return report


def cmd_preset(args) -> Report:
    report = Report("comfy.py preset", prog=args.prog)
    table = presets.families()
    if args.list or (not args.family and not args.guess):
        for fid, fam in table.items():
            report.info(f"{fid}: {fam['name']}")
        report.next("for one family's settings, run preset with its id from the list above; for a model file, run "
                    "preset --guess with the file name")
        return report
    fid = args.family
    if args.guess:
        found = presets.guess(args.guess)
        if not found:
            report.warn(f"cannot tell the family from {args.guess!r}")
            report.next(report.cmd("preset --list"))
            report.code = EXIT_PROBLEM
            return report
        fid = found[0]
        report.info(f"{args.guess} looks like: {fid}" + (f" (also possible: {', '.join(found[1:3])})" if len(found) > 1 else ""))
    fam = table.get(fid)
    if fam is None:
        report.fail(f"unknown family {fid!r}; known: {', '.join(table)}")
        report.next(report.cmd("preset --list"))
        report.code = EXIT_USAGE
        return report
    goal = args.goal if args.goal in fam["settings"] else next(iter(fam["settings"]))
    settings = fam["settings"][goal]
    report.data.update({"family": fid, "goal": goal, "settings": settings, "entry": fam})
    report.ok(f"{fam['name']} - {goal}: " + ", ".join(f"{k} {v}" for k, v in settings.items() if k != "source"))
    for note in fam.get("notes", []):
        report.info(note)
    if fam.get("prompt_style"):
        report.info(f"prompt style: {fam['prompt_style']}")
    for src in fam.get("sources", [])[:3]:
        report.info(f"source ({src.get('kind')}): {src.get('url') or src.get('what')}")
    flags = presets.run_flags(settings)
    if flags:
        report.next(f"render with these settings: add {flags} --count 1 to the run command of the workflow")
    return report


def cmd_queue(args) -> Report:
    report = Report("comfy.py queue", prog=args.prog)
    try:
        running, pending = runner.queue_load(_client(args))
    except ServerError as exc:
        return _server_error(report, exc)
    report.info(f"{running} running, {pending} pending")
    report.data.update({"running": running, "pending": pending})
    return report


def cmd_cancel(args) -> Report:
    report = Report("comfy.py cancel", prog=args.prog)
    client = _client(args)
    try:
        if args.all:
            client.clear_queue()
            report.ok("pending jobs cleared")
        client.interrupt()
        report.ok("current job interrupted")
    except ServerError as exc:
        _server_error(report, exc)
    return report


def cmd_free(args) -> Report:
    report = Report("comfy.py free", prog=args.prog)
    try:
        _client(args).free()
        report.ok("asked ComfyUI to unload models and free memory")
    except ServerError as exc:
        _server_error(report, exc)
    return report


# ---------------------------------------------------------------- parser

def _patch_flags(p: argparse.ArgumentParser) -> None:
    p.add_argument("--prompt", help="positive prompt text")
    p.add_argument("--negative", help="negative prompt text (ignored by graphs that zero it)")
    p.add_argument("--seed", type=int)
    p.add_argument("--steps", type=int)
    p.add_argument("--cfg", type=float)
    p.add_argument("--denoise", type=float)
    p.add_argument("--sampler", help="sampler_name, e.g. euler or dpmpp_2m")
    p.add_argument("--scheduler", help="e.g. normal, karras, simple, sgm_uniform")
    p.add_argument("--size", help="WIDTHxHEIGHT, e.g. 1024x1024")
    p.add_argument("--batch", type=int, help="images per job (latent batch_size)")
    p.add_argument("--set", action="append", metavar="NODE.INPUT=VALUE", help="change any input; repeatable")
    p.add_argument("--out", default="comfy-out", help="folder for downloaded images (default comfy-out)")
    p.add_argument("--timeout", type=float, default=900.0, help="seconds to wait per job")
    p.add_argument("--wait-queue", type=float, default=0.0, metavar="SECONDS",
                   help="wait this long for a busy server instead of stopping")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="comfy.py", description="Check, run, tune and debug a ComfyUI server.")
    parser.add_argument("--url", help="ComfyUI address (default: $COMFY_URL or http://127.0.0.1:8188)")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    parser.add_argument("--http-timeout", type=float, default=30.0, help=argparse.SUPPRESS)
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("doctor", help="check the server (and optionally a workflow or an install folder)")
    p.add_argument("--workflow", help="API-format workflow (.json) or a ComfyUI PNG to check")
    p.add_argument("--comfy-dir", help="ComfyUI folder on this computer (works without a running server)")
    p.add_argument("--server", action="store_true", help="with --comfy-dir, also check the server")
    p.set_defaults(func=cmd_doctor)

    p = sub.add_parser("models", help="list the model files the server can load")
    p.add_argument("--kind", help="filter by input name, e.g. ckpt, unet, lora, vae, clip")
    p.add_argument("--find", help="filter by text in the file name")
    p.set_defaults(func=cmd_models)

    p = sub.add_parser("nodes", help="node types a workflow needs, which are missing, and which pack has them")
    p.add_argument("workflow")
    p.add_argument("--lookup", action="store_true", help="look up packs in ComfyUI-Manager's public map (downloads ~3 MB once a week)")
    p.add_argument("--refresh", action="store_true", help="download the map again")
    p.set_defaults(func=cmd_nodes)

    p = sub.add_parser("inspect", help="show which nodes hold the prompt, seed, steps and size")
    p.add_argument("workflow")
    p.set_defaults(func=cmd_inspect)

    p = sub.add_parser("run", help="render a workflow with changes; smoke-first for batches")
    p.add_argument("workflow", help="API-format workflow (.json) or a PNG saved by ComfyUI")
    _patch_flags(p)
    p.add_argument("--count", type=int, default=1, help="number of jobs, seed +1 each (default 1)")
    p.add_argument("--label", default="run", help="file name prefix for downloads")
    p.add_argument("--max-minutes", type=float, default=30.0, help="stop after the smoke image if the batch would take longer")
    p.add_argument("--dry-run", action="store_true", help="show the changes without rendering")
    p.add_argument("--save", help="write the changed graph to this file")
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("fix", help="repaint one area of a finished image with its own workflow")
    p.add_argument("image", help="a PNG saved by ComfyUI (it carries its workflow)")
    p.add_argument("--at", action="append", metavar="X,Y",
                   help="repaint a square around this point, given as fractions of width and height; repeatable")
    p.add_argument("--where", choices=repair.AREAS, action="append",
                   help="repaint a whole tile of a 3x3 grid; repeatable")
    p.add_argument("--box", metavar="X0,Y0,X1,Y1", help="repaint this pixel box")
    p.add_argument("--denoise", type=float, default=0.4, help="how much the area may change (default 0.4)")
    p.add_argument("--seed", type=int, help="seed for the repaint (default: a new one each run)")
    p.add_argument("--add", help="words appended to the positive prompt for the repaint")
    p.add_argument("--long-side", type=int,
                   help="long side the area is rendered at (default: the model family's own size, at most the image's)")
    p.add_argument("--workflow", help="API workflow, when the PNG carries none")
    p.add_argument("--out", help="folder for the result (default: next to the image)")
    p.add_argument("--dry-run", action="store_true", help="build the repaint graph without rendering")
    p.add_argument("--save", help="write the repaint graph to this file")
    p.add_argument("--timeout", type=float, default=900.0, help="seconds to wait for the repaint")
    p.add_argument("--wait-queue", type=float, default=0.0, metavar="SECONDS",
                   help="wait this long for a busy server instead of stopping")
    p.set_defaults(func=cmd_fix)

    p = sub.add_parser("sweep", help="fixed-seed grid over settings, with a contact sheet")
    p.add_argument("workflow")
    p.add_argument("--vary", action="append", required=True, metavar="KEY=V1,V2",
                   help="steps, cfg, denoise, sampler, scheduler, seed, size or NODE.INPUT; repeatable")
    _patch_flags(p)
    p.add_argument("--max-cells", type=int, default=16)
    p.set_defaults(func=cmd_sweep)

    p = sub.add_parser("explain", help="known cause and fix for an error message")
    p.add_argument("text", nargs="*", help="the error text (or pipe it in)")
    p.add_argument("--prompt-id", help="read the error of a finished job from the server")
    p.add_argument("--log", help="a ComfyUI console log file")
    p.set_defaults(func=cmd_explain)

    p = sub.add_parser("preset", help="tested starting settings for a model family")
    p.add_argument("family", nargs="?")
    p.add_argument("--guess", metavar="MODEL_NAME", help="pick the family from a model file name")
    p.add_argument("--goal", default="default", help="default, fast or quality (when the family has it)")
    p.add_argument("--list", action="store_true")
    p.set_defaults(func=cmd_preset)

    sub.add_parser("queue", help="running and pending job counts").set_defaults(func=cmd_queue)
    p = sub.add_parser("cancel", help="interrupt the running job")
    p.add_argument("--all", action="store_true", help="also clear pending jobs")
    p.set_defaults(func=cmd_cancel)
    sub.add_parser("free", help="unload models and free VRAM").set_defaults(func=cmd_free)
    return parser


def _rerun(args, extra: str = "", drop: str = "", without: str = "", swap: tuple[str, str] | None = None) -> str:
    """The command that was run, changed: `drop` removes a flag, `without` an option with its value, `swap`
    replaces one argument, and `extra` goes at the end."""
    words, skip = [], False
    for word in args.argv:
        if skip:
            skip = False
            continue
        if (drop and word == drop) or (without and word.startswith(without + "=")):
            continue
        if without and word == without:
            skip = True
            continue
        words.append(shell_quote(swap[1] if swap and word == swap[0] else word))
    return " ".join([args.script, *words, extra]).strip()


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    args = build_parser().parse_args(argv)
    args.argv = argv
    args.script = f"{'python' if os.name == 'nt' else 'python3'} {shell_quote(SCRIPT)}"
    args.prog = args.script + (f" --url {shell_quote(args.url)}" if args.url else "")
    report = args.func(args)
    print(report.render(args.json))
    return report.exit_code
