"""Runs the SimpleTuner of the folder it is started from, and lets it work in a folder of ours: `run_simpletuner.py PROGRAM FOLDER`.

Where SimpleTuner is started it empties `debug.log` and writes a new one, and what stands in the `config/config.env` there goes before what it is handed.
This is ours, runs in SimpleTuner's own Python and only starts what stands there.
"""
import os
import runpy
import sys
from pathlib import Path

if __name__ == "__main__":
    program, folder = (Path(word).resolve() for word in sys.argv[1:])
    sys.path[0], sys.argv = str(program.parent), [str(program)]
    os.chdir(folder)
    runpy.run_path(str(program), run_name="__main__")
