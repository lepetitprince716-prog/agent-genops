"""Write down a kind of base model. In the folder of the pack, whatever it is called: `python drawers learn <id> <name> <model file>`."""
import importlib
import sys
from pathlib import Path

PACK = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(PACK.parent))
sys.exit(importlib.import_module(f"{PACK.name}.drawers.families").main(sys.argv[1:]))
