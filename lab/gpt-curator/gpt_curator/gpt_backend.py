"""Vision backend interface and Codex CLI transport."""

import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Protocol

from .schemas import GRID_SCREEN_SCHEMA, POOL_AUDIT_SCHEMA, SOURCE_SCOUT_SCHEMA, validate_json

PLATE_LABELS_PREFIX = "Plate labels (JSON): "


class VisionBackend(Protocol):
    def evaluate(self, prompt: str, images: list[Path], schema: dict, *,
                 model: str, effort: str, timeout_s: int) -> dict: ...


class VisionBackendError(RuntimeError):
    pass


class CodexMultimodalBackend:
    def __init__(self, executable="codex", max_retries=2):
        if max_retries < 0:
            raise ValueError("max_retries must be nonnegative")
        self.executable = executable
        self.max_retries = max_retries

    def evaluate(self, prompt, images, schema, *, model, effort, timeout_s):
        executable = str(Path(self.executable).resolve()) if "/" in str(self.executable) else str(self.executable)
        with TemporaryDirectory(prefix="gpt-curator-codex-") as directory:
            root = Path(directory)
            schema_path = root / "schema.json"
            schema_path.write_text(json.dumps(schema), encoding="utf-8")
            for attempt in range(self.max_retries + 1):
                out = root / f"response-{attempt}.json"
                argv = [
                    executable, "exec", "-m", model, "-c", f"model_reasoning_effort={json.dumps(effort)}",
                    "-c", 'service_tier="default"', "--ephemeral", "-s", "read-only",
                    "--skip-git-repo-check", "--output-schema", str(schema_path), "-o", str(out),
                ]
                for image in images:
                    argv.extend(("-i", str(Path(image).resolve())))
                try:
                    process = subprocess.run(argv + ["-"], input=prompt, capture_output=True,
                                             text=True, timeout=timeout_s, cwd=root)
                except subprocess.TimeoutExpired:
                    problem = f"Codex timed out after {timeout_s}s"
                    continue
                except OSError as exc:
                    raise VisionBackendError(f"cannot start Codex: {exc}") from exc
                if process.returncode:
                    problem = f"Codex exited with {process.returncode}: {process.stderr.strip()[-600:]}"
                    diagnostic = (process.stderr + process.stdout).lower()
                    if not any(marker in diagnostic for marker in (
                        "timeout", "timed out", "rate limit", "temporar", "connection",
                        "429", "500", "502", "503", "504", "overloaded", "stream disconnected",
                    )):
                        raise VisionBackendError(problem)
                    continue
                try:
                    response = json.loads(out.read_text(encoding="utf-8"))
                    validate_json(response, schema)
                    return response
                except (OSError, ValueError) as exc:
                    problem = f"invalid Codex structured output: {exc}"
            raise VisionBackendError(f"{problem} (after {self.max_retries + 1} attempts)")


class MockVisionBackend:
    """Deterministic local responses; never makes a network request."""

    def evaluate(self, prompt, images, schema, *, model, effort, timeout_s):
        if schema == GRID_SCREEN_SCHEMA:
            labels = []
            for line in reversed(prompt.splitlines()):
                if line.startswith(PLATE_LABELS_PREFIX):
                    labels = json.loads(line[len(PLATE_LABELS_PREFIX):])
                    break
            return {"sheet_summary": "Mock screen.", "cells": [
                {"index": index, "label": label, "verdict": "KEEP", "craft_score": 8,
                 "style_cohesion": 8, "defects": [], "lighting_pole": "balanced",
                 "shot_type": "half_body", "reason": "Mock plate."}
                for index, label in enumerate(labels, 1)
            ]}
        if schema == SOURCE_SCOUT_SCHEMA:
            return {
                "verdict": "GO", "style_cohesion_score": 8, "craft_ceiling": 8,
                "ai_slop_risk": "low", "recommended_era_note": "", "strengths": [],
                "red_flags": [], "summary": "Mock scout.",
            }
        if schema == POOL_AUDIT_SCHEMA:
            return {
                "verdict": "GO", "cohesion_score": 8, "diversity_score": 8,
                "lighting_balance": "balanced", "era_drift_suspects": [],
                "repeated_prop_or_pose_risk": "low", "recommendations": [], "summary": "Mock audit.",
            }
        raise ValueError("unknown mock vision schema")
