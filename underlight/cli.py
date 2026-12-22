"""The desk from a terminal, and for AI programs: `python cli.py mcp`, or `python cli.py <operation> --name value`."""
import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

if __name__ == "__main__":
    spec = importlib.util.spec_from_file_location("underlight", HERE / "__init__.py", submodule_search_locations=[str(HERE)])
    package = sys.modules["underlight"] = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(package)
    from underlight.hub.shell_door import main

    sys.exit(main(sys.argv[1:]))
