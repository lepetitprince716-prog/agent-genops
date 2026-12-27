from __future__ import annotations

from dataclasses import dataclass

from comfy_api.latest import io

from .accel import ab2, plan

FEWEST, MOST = 10, 30
_GUIDED = 0.65
_CUTOFF, _SHIFT, _TAIL = 0.701, 5.0, 1.4
_SHORT = "1, 0.99, 0.98, 0.968, 0.948, 0.918, 0.86, 0.75318, 0.482168, 0.224939, 0"


@dataclass(frozen=True)
class Rule:
    """What belongs to a number of steps: how many of them read the words twice, where that ends, and how far the stepper reaches ahead.

    From 11 steps on the first 65 in 100 are guided and end at the same noise, the share that 15 and 20 steps were tuned with.
    10 steps have a grid of their own that was tuned by hand. It is not a thinner one of the others.
    """

    guided: int
    cutoff: float
    caps: tuple[float, float, float]
    pattern: str


def rule(steps: int) -> Rule:
    guided = 7 if steps <= FEWEST else int(_GUIDED * steps + 1e-9)
    pattern = "F" * guided + "N" * (max(steps, FEWEST) - guided)
    return Rule(guided, 0.7532, (0.25, 1.0, 0.5), pattern) if steps <= FEWEST else Rule(guided, _CUTOFF, (0.5, -1.0, -1.0), pattern)


class Steps(io.ComfyNode):
    """One number instead of seven that belong together."""

    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightMossSteps",
            display_name="MOSS steps",
            category="Underlight",
            inputs=[io.Int.Input("steps", default=15, min=FEWEST, max=MOST, step=1)],
            outputs=[io.Sigmas.Output("sigmas", display_name="sigmas"), io.Sampler.Output("sampler", display_name="sampler"), io.String.Output("pattern", display_name="pattern")],
        )

    @classmethod
    def execute(cls, steps: int) -> io.NodeOutput:
        import torch

        its = rule(steps)
        if steps <= FEWEST:
            sigmas = torch.FloatTensor([float(sigma) for sigma in _SHORT.split(",")])
        else:
            sigmas = ab2.make_pinned_tcfg_sigmas_tensor(steps=steps, guided_steps=its.guided, cutoff_sigma=its.cutoff, shift=_SHIFT)
        first, late, tail = (cap if cap >= 0 else None for cap in its.caps)
        return io.NodeOutput(sigmas, ab2.make_restarted_ab2_sampler(cfg_cutoff_sigma=its.cutoff, ratio_cap=first, late_ratio_cap=late, tail_ratio_cap=tail), its.pattern)


class FastSteps(io.ComfyNode):
    """The noise levels the fast model was made with, closer together towards the end. ComfyUI's `simple` steps give another picture."""

    @classmethod
    def define_schema(cls) -> io.Schema:
        return io.Schema(
            node_id="UnderlightMossFastSteps",
            display_name="MOSS steps, fast model",
            category="Underlight",
            inputs=[io.Int.Input("steps", default=10, min=1, max=50, step=1)],
            outputs=[io.Sigmas.Output("sigmas", display_name="sigmas")],
        )

    @classmethod
    def execute(cls, steps: int) -> io.NodeOutput:
        import torch

        return io.NodeOutput(torch.FloatTensor(plan.tail_dense_sigmas(steps, _SHIFT, _TAIL)))
