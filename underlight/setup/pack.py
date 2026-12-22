"""Opens the pack for a script that somebody starts by its path."""
import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]


def opened():
    spec = importlib.util.spec_from_file_location("underlight", HERE / "__init__.py", submodule_search_locations=[str(HERE)])
    package = sys.modules["underlight"] = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(package)
    return package
