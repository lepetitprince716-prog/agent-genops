"""The window ComfyUI runs in: `python run_comfyui.py <log> <title> <sentence> <python> [arguments]`.

It shows what ComfyUI says, keeps it in a file, and starts ComfyUI again when it finds a note "again" beside that file.
The file begins with the number of ComfyUI's process and ends with the code it left. Without the code it still runs, or the whole window was closed.
"""
import codecs
import os
import subprocess
import sys


def main(log, title, sentence, command):
    if os.name == "nt":
        import ctypes

        ctypes.windll.kernel32.SetConsoleTitleW(title)
    sys.stdout.reconfigure(errors="replace")
    again = log + ".again"
    while True:
        os.makedirs(os.path.dirname(log), exist_ok=True)
        if os.path.exists(log):
            os.replace(log, log + ".before")
        print(sentence + "\n", flush=True)
        ended = run(log, command)
        if not os.path.exists(again):
            return ended
        os.remove(again)


def run(log, command):
    # Consoles of other languages cannot show UTF-8 bytes, so they are turned into text here.
    read = codecs.getincrementaldecoder("utf-8")("replace").decode
    said = {**os.environ, "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1"}
    with open(log, "wb") as kept, subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=said) as comfy:
        kept.write(b"[Underlight] process %d\n" % comfy.pid)
        kept.flush()
        while piece := comfy.stdout.read1(65536):
            kept.write(piece)
            kept.flush()
            sys.stdout.write(read(piece))
            sys.stdout.flush()
        kept.write(b"\n[Underlight] ended %d\n" % comfy.wait())
    return comfy.returncode


sys.exit(main(*sys.argv[1:4], sys.argv[4:]))
