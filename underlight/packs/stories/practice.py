"""Newer versions of a real pack that do not exist: the real files with one thing changed, offered to the ComfyUI of a story."""
from __future__ import annotations

import io
import json
import urllib.request
import zipfile
from pathlib import Path

from underlight.packs.archive import contents_of, read_archive

PACK = "nkd-vfx-tools"
NODE = "NKDLensDistort"
_CODE, _FIRST, _PAGE = "nkd_lens_distort.py", "__init__.py", "web/js/lens_distort_widget.js"
CHANGES = {
    "renamed input": (_CODE, 'io.Image.Input("image")', 'io.Image.Input("picture")'),
    "import error": (_FIRST, "from .relighting_node", "import a_package_nobody_has\nfrom .relighting_node"),
    "node that fails": (_CODE, "        def execute(cls, image,", "        def execute(cls, **given):\n            raise ValueError('the lens is broken')\n\n        @classmethod\n        def before(cls, image,"),
    "page error": (_PAGE, "", "\nthrow new Error('the lens widget is broken')\n"),
    "ends ComfyUI in a trial": (_FIRST, "from .relighting_node", "import os\nos._exit(3)\nfrom .relighting_node"),
    # It behaves while it is tried and ends ComfyUI afterwards, as a pack does that only fails with the person's own settings.
    "ends ComfyUI after the trial": (_FIRST, "from .relighting_node", "import os\nif not os.environ.get('UNDERLIGHT_TRY'):\n    os._exit(3)\nfrom .relighting_node"),
}


class Shelf:
    def __init__(self, folder: Path) -> None:
        self.file = folder / "offers.json"
        self._folder = folder
        folder.mkdir(parents=True, exist_ok=True)
        listed = json.loads((Path(__file__).parents[1] / "offers.json").read_text(encoding="utf-8"))
        self._real = next(offer for offer in listed if offer["id"] == PACK)
        kept = folder / "real.zip"
        if not kept.exists():
            with urllib.request.urlopen(self._real["url"], timeout=60) as answer:
                kept.write_bytes(answer.read())
        self._files = read_archive(kept.read_bytes())
        self.real()

    def real(self) -> None:
        self._offer({})

    def newer(self, version: str, change: str) -> None:
        file, was, now = CHANGES[change]
        text = self._files[file].decode("utf-8")
        assert was in text, f"{file} no longer holds {was}"
        files = {**self._files, file: (text.replace(was, now, 1) if was else text + now).encode("utf-8")}
        packed = io.BytesIO()
        with zipfile.ZipFile(packed, "w") as archive:
            for name, data in files.items():
                archive.writestr(name, data)
        path = self._folder / f"{version}.zip"
        path.write_bytes(packed.getvalue())
        self._offer({"version": version, "registry": "", "url": path.as_uri(), "bytes": path.stat().st_size, "contents": contents_of(files)})

    def lay_down(self, folder: Path, version: str) -> None:
        """As if the person had unpacked an older version into `custom_nodes` themselves."""
        for name, data in self._files.items():
            path = folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data.replace(self._real["version"].encode(), version.encode()) if name == "pyproject.toml" else data)

    def _offer(self, changed: dict[str, object]) -> None:
        self.file.write_text(json.dumps([{**self._real, **changed}]), encoding="utf-8")


def saved_graph() -> dict[str, object]:
    """What ComfyUI's editor saves for a graph that bends a picture with the pack's lens."""
    return {"version": 0.4, "nodes": [
        {"id": 1, "type": "LoadImage", "mode": 0, "inputs": [], "outputs": [{"name": "IMAGE", "type": "IMAGE", "links": [1]}], "widgets_values": ["example.png", "image"]},
        {"id": 2, "type": NODE, "mode": 0, "inputs": [{"name": "image", "type": "IMAGE", "link": 1}], "outputs": [{"name": "image", "type": "IMAGE", "links": [2]}]},
        {"id": 3, "type": "PreviewImage", "mode": 0, "inputs": [{"name": "images", "type": "IMAGE", "link": 2}], "outputs": []},
    ], "links": [[1, 1, 0, 2, 0, "IMAGE"], [2, 2, 0, 3, 0, "IMAGE"]]}
