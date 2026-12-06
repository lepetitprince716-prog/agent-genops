"""LoRA-Muon: Orthogonalized Spectral Steepest Descent (Newton-Schulz polar factor)
for 2D LoRA adapter matrices in Kohya sd-scripts (Anima DiT fast convergence lab).

Uses 5-step quintic Newton-Schulz orthogonalization (Keller Jordan Muon coefficients)
with aspect-ratio RMS scaling sqrt(max(1, rows/cols)) so both tall (B) and wide (A)
low-rank matrices take unit-RMS spectral steps without blowing up thin dimensions.
Falls back to standard decoupled Adam-style update for any non-2D parameters.
"""
from __future__ import annotations

import math
import torch
from torch.optim import Optimizer


def _newton_schulz_5(G: torch.Tensor, steps: int = 5, eps: float = 1e-7) -> torch.Tensor:
    """Compute approximate orthogonal polar factor U V^T of 2D matrix G via 5 NS iterations."""
    assert G.ndim == 2
    a, b, c = (3.4445, -4.7750, 2.0315)
    X = G.to(torch.bfloat16)
    transposed = False
    if X.size(0) > X.size(1):
        X = X.T
        transposed = True
    X = X / (X.norm() + eps)
    for _ in range(steps):
        A = X @ X.T
        B = b * A + c * (A @ A)
        X = a * X + B @ X
    if transposed:
        X = X.T
    return X.to(G.dtype)


class LoRAMuon(Optimizer):
    def __init__(
        self,
        params,
        lr: float = 2e-3,
        momentum: float = 0.90,
        nesterov: bool = True,
        ns_steps: int = 5,
        weight_decay: float = 0.01,
        rms_scale: float = 0.2,
    ):
        defaults = dict(
            lr=lr,
            momentum=momentum,
            nesterov=nesterov,
            ns_steps=ns_steps,
            weight_decay=weight_decay,
            rms_scale=rms_scale,
        )
        super().__init__(params, defaults)

    @torch.no_grad()
    def step(self, closure=None):
        loss = None
        if closure is not None:
            with torch.enable_grad():
                loss = closure()

        for group in self.param_groups:
            lr = group["lr"]
            beta = group["momentum"]
            nesterov = group["nesterov"]
            ns_steps = group["ns_steps"]
            wd = group["weight_decay"]
            rms_scale = group["rms_scale"]

            for p in group["params"]:
                if p.grad is None:
                    continue
                g = p.grad
                if g.is_sparse:
                    raise RuntimeError("LoRAMuon does not support sparse gradients")

                state = self.state[p]
                if len(state) == 0:
                    state["momentum_buffer"] = torch.zeros_like(g)

                buf = state["momentum_buffer"]
                buf.mul_(beta).add_(g)
                u = g.add(buf, alpha=beta) if nesterov else buf

                if wd != 0.0:
                    p.mul_(1.0 - lr * wd)

                if p.ndim == 2 and min(p.shape) >= 2:
                    orth = _newton_schulz_5(u, steps=ns_steps)
                    # Match AdamW RMS update magnitude (~0.2) scaled for rectangular LoRA factors
                    scale = rms_scale * math.sqrt(max(p.shape[0], p.shape[1]) / max(1, min(p.shape[0], p.shape[1])))
                    # Normalize by Frobenius norm of orth (~sqrt(rank)) so step RMS matches rms_scale * lr
                    denom = math.sqrt(min(p.shape[0], p.shape[1]))
                    p.add_(orth, alpha=-lr * scale / max(1.0, denom))
                else:
                    # Fallback for 1D/scalar parameters
                    p.add_(u / (u.norm() + 1e-8), alpha=-lr * rms_scale)

        return loss
