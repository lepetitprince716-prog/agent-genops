"""A second node pack for `test_comfy.py`, copied beside Underlight in a ComfyUI of its own: a node that takes its time, and operations to draw with it."""
import sys
import time

import comfy.model_management
import comfy.utils
from PIL import Image

hub = next(module for name, module in list(sys.modules.items()) if name.endswith(".hub") and hasattr(module, "operation"))


class TrialSlow:
    CATEGORY = "trial"
    FUNCTION = "draw"
    RETURN_TYPES = ("IMAGE",)

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"image": ("IMAGE",), "seconds": ("FLOAT", {"default": 1, "max": 600}), "ends": (["well", "badly", "deaf"],)}}

    def draw(self, image, seconds, ends):
        steps = max(int(seconds * 10), 1)
        bar = comfy.utils.ProgressBar(steps)
        print(f"the slow step ends {ends}", flush=True)
        for step in range(steps):
            time.sleep(0.1)
            if ends == "deaf":
                continue
            comfy.model_management.throw_exception_if_processing_interrupted()
            bar.update_absolute(step + 1, steps, ("JPEG", Image.new("RGB", (64, 64), (step % 255, 0, 0)), None))
        if ends == "badly":
            raise RuntimeError("mat1 and mat2 shapes cannot be multiplied")
        return (image,)


NODE_CLASS_MAPPINGS = {"TrialSlow": TrialSlow}


@hub.operation(writes=True)
def trial_draw(call: hub.Call, seconds: float = 1, ends: str = "well", sheet: str = "", pictures: int = 1) -> hub.Answer:
    """Draw slowly."""
    graph = {
        "paper": {"class_type": "EmptyImage", "inputs": {"width": 832, "height": 1216, "batch_size": pictures, "color": time.time_ns() % 0xFFFFFF}},
        "slow": {"class_type": "TrialSlow", "inputs": {"image": ["paper", 0], "seconds": seconds, "ends": ends}},
        "save": {"class_type": "SaveImage", "inputs": {"images": ["slow", 0], "filename_prefix": "underlight/trial"}},
    }
    paper = hub.sheets.read(call, sheet) if sheet else hub.sheets.new(call, "a slow fox")
    version = hub.sheets.add(call, paper.id, card="trial", choice="slow", idea="a slow fox")
    hub.jobs.start(call, graph, paper.id, version.id, facts=[{"seed": n} for n in range(pictures)])
    return hub.Answer({"sheet": paper.id, "version": version.id}, hub.Next("wait", {"id": paper.id}))


@hub.operation(writes=True, asks=lambda call, size, **_: {"model": "trial", "size": f"{size} GB"} if size > 1 else None)
def trial_ask(call: hub.Call, size: float, fails: bool = False) -> hub.Answer:
    """Something only the person may allow."""
    if fails:
        raise hub.Trouble("desk_is_empty")
    return hub.Answer({"fetched": size}, hub.Next("open_desk"))


sys.modules[hub.__name__ + ".texts"].load("en")["ask.trial_ask"] = "Fetch {model}, {size}?"
