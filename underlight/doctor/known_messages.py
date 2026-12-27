"""Messages of ComfyUI that the toolbox of this repository knows. `copy_known.py` brings their patterns here; the sentences are ours."""
from __future__ import annotations

import functools
import json
import re
from pathlib import Path

from ..hub import Trouble, jobs

HERE = Path(__file__).with_name("known_messages.json")
SENTENCE = {
    "cudnn-sdpa-no-plan": "attention_has_no_plan",
    "torch-no-float8": "torch_too_old",
    "numpy2-abi": "pack_needs_old_numpy",
    "sageattention-missing": "speedup_missing",
    "triton-missing": "speedup_missing",
    "custom-node-no-module": "module_missing",
    "cannot-import-name": "pack_out_of_step",
    "exception-validating-node": "pack_out_of_step",
    "class-type-missing": "graph_has_gaps",
    "prompt-no-outputs": "nothing_to_save",
    "required-input-missing": "input_open",
    "return-type-mismatch": "link_does_not_fit",
    "value-out-of-range": "value_not_possible",
    "dependency-cycle": "graph_goes_in_circles",
    "safetensors-incomplete": "a_model_unreadable",
    "safetensors-header-invalid": "a_model_unreadable",
    "pickle-invalid-load-key": "a_model_unreadable",
    "weights-only-load-failed": "model_not_opened_for_safety",
    "state-dict-missing-keys": "part_of_another_kind",
    "channels-4-vs-16": "vae_of_another",
    "latent-shape-invalid": "size_not_divisible",
    "hf-gated-repo": "terms_first",
    "clipvision-model-not-found": "clip_vision_missing",
    "gguf-unexpected-architecture": "gguf_not_known",
    "cuda-hostbuffer-read-slice": "card_transfer_failed",
    "aimdo-memory-compile-error": "pack_changes_memory",
    "onnxruntime-cuda-missing": "onnx_without_card",
    "dtype-mismatch-half-float": "precision_mixed",
    "ssl-certificate-verify-failed": "certificate_refused",
    "hf-connection-proxy": "site_not_reached",
    "download-read-timeout": "site_not_reached",
}


@functools.cache
def _patterns() -> list[tuple[str, re.Pattern[str]]]:
    return [(SENTENCE[name], re.compile("|".join(said), re.I | re.S)) for name, said in json.loads(HERE.read_text("utf-8")).items()]


def known(failure: jobs.Failure) -> Trouble | None:
    words = f"{failure.kind}: {failure.message}"
    code = next((code for code, pattern in _patterns() if pattern.search(words)), None)
    return Trouble(code, node=failure.node or "?", said=(failure.message.strip().splitlines() or [failure.kind])[0][:200]) if code else None
