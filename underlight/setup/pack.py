import importlib.util
import sys
from pathlib import Path

PACK = Path(__file__).resolve().parents[1]


def opened(whole: bool = True) -> None:
    """Makes `import underlight` work from any folder. Its real folder is called underlight-sketchiii, which is no Python name.

    Without `whole`, the parts are not loaded: a Python that never ran ComfyUI lacks what some of them need.
    """
    spec = importlib.util.spec_from_file_location("underlight", PACK / "__init__.py", submodule_search_locations=[str(PACK)])
    package = sys.modules["underlight"] = importlib.util.module_from_spec(spec)
    if whole:
        spec.loader.exec_module(package)
