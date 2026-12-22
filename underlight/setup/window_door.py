"""How the installer's window calls an operation: `python window_door.py <language> <operation> <file with the arguments>`.

The answer is one line of ASCII JSON, because Windows PowerShell reads other programs in the system's old code page.
"""
import json
import runpy
import sys
from pathlib import Path

language, operation, given = sys.argv[1:4]
runpy.run_path(str(Path(__file__).with_name("pack.py")))["opened"](whole=operation == "open_desk")

import underlight.setup  # noqa: E402, F401  brings its operations
from underlight.hub.client import Desk  # noqa: E402

answer = Desk("page", language).do(operation, json.loads(Path(given).read_text(encoding="utf-8-sig")))
print(json.dumps(answer))
sys.exit(0 if answer["ok"] else 1)
