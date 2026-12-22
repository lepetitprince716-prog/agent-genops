"""``python -m cwc``: the same as the ``cwc`` command."""

import sys
from pathlib import Path

if not __package__:  # `python path/to/cwc ...`: the Python that ships with ComfyUI looks for modules nowhere else
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cwc.cli import main  # noqa: E402

raise SystemExit(main())
