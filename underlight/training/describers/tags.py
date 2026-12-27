"""Runs in a trainer's own Python: names what it sees in pictures with WD SwinV2 tagger v3 (Apache-2.0), on the processor."""
import csv
import json
import sys
from pathlib import Path

import numpy as np
import onnxruntime
from PIL import Image

SURE = 0.35


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    order = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    model = Path(order["model"])
    session = onnxruntime.InferenceSession(str(model / "model.onnx"), providers=["CPUExecutionProvider"])
    wanted = session.get_inputs()[0]
    side = wanted.shape[1]
    with open(model / "selected_tags.csv", encoding="utf-8", newline="") as listed:
        tags = [(row["name"].replace("_", " "), row["category"]) for row in csv.DictReader(listed)]
    for number, path in order["pictures"].items():
        with Image.open(path) as opened:
            image = opened.convert("RGB")
        square = Image.new("RGB", (max(image.size),) * 2, "white")
        square.paste(image, ((square.width - image.width) // 2, (square.height - image.height) // 2))
        pixels = np.asarray(square.resize((side, side), Image.Resampling.BICUBIC), dtype=np.float32)[None, :, :, ::-1]
        sure = session.run(None, {wanted.name: pixels})[0][0]
        found = sorted(((float(s), name) for s, (name, kind) in zip(sure, tags) if kind == "0" and s > SURE), reverse=True)
        print(json.dumps({"number": int(number), "tags": [name for _, name in found]}), flush=True)


if __name__ == "__main__":
    main()
