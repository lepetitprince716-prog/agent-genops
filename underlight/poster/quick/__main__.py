import importlib
import sys
from pathlib import Path

PACK = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
sys.path.insert(0, str(PACK.parent))
part = importlib.import_module(f"{PACK.name}.poster.quick.{'stand_in' if sys.argv[1:2] == ['stand-in'] else 'held'}")
sys.exit(part.main())
