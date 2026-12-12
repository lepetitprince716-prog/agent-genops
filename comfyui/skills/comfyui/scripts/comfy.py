#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""ComfyUI helper for agents and people: python3 comfy.py --help"""

import sys
from pathlib import Path

if sys.version_info < (3, 10):
    sys.exit("comfy.py needs Python 3.10 or newer (ComfyUI's own Python works too)")

sys.path.insert(0, str(Path(__file__).resolve().parent))

from comfykit.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
