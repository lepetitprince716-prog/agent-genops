"""Makes the file people download: `python underlight/setup/build_zip.py <folder>`."""
from __future__ import annotations

import subprocess
import sys
import zipfile
from pathlib import Path

PACK = Path(__file__).resolve().parents[1]
NAME = "Underlight-Sketchiii.zip"
INSIDE = "underlight-sketchiii"
ADDONS, EXTRAS = PACK.parent / "addons", "extras"
_FOR_BUILDERS = ("dev/", "check.py", "setup/build_zip.py", "setup/first_look/", "poster/quick/")


def files(folder: Path = PACK) -> list[Path]:
    if not folder.is_dir():
        return []
    listed = subprocess.run(["git", "ls-files", "-z", "--", "."], cwd=folder, capture_output=True, check=True).stdout.decode("utf-8").split("\0")
    return [folder / name for name in listed if name and not name.startswith(_FOR_BUILDERS) and not _is_test(name) and (folder / name).is_file()]


def _is_test(name: str) -> bool:
    parts = name.split("/")
    return parts[-1].startswith("test_") or "tests" in parts or "samples" in parts


def first_page() -> str:
    """The page as it lies beside Install.bat, above the pack. In the repository it lies among the scripts."""
    page = (PACK / "setup/windows/Read first.html").read_text(encoding="utf-8")
    for there, here in (("../../", f"{INSIDE}/"), ("underlight\\", f"{INSIDE}\\"), (">underlight<", f">{INSIDE}<")):
        page = page.replace(there, here)
    return page


def build(folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    made = folder / NAME
    with zipfile.ZipFile(made, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as box:
        box.write(PACK / "setup/windows/Install.bat", "Install.bat")
        box.writestr("Read first.html", first_page(), zipfile.ZIP_DEFLATED)
        box.write(PACK / "INSTALL.md", "INSTALL.md")
        for path in files():
            box.write(path, f"{INSIDE}/{path.relative_to(PACK).as_posix()}")
        for path in files(ADDONS):
            box.write(path, f"{INSIDE}/{EXTRAS}/{path.relative_to(ADDONS).as_posix()}")
    return made


if __name__ == "__main__":
    print(build(Path(sys.argv[1])))
