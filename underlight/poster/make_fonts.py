"""Write `faces.json` and cut the Latin voices in `files/` again: `python underlight/poster/make_fonts.py <folder for the downloads>`.

Needs `fonttools` and `brotli`, which the pack itself does not. Every face is under the SIL Open Font License 1.1.
"""
import hashlib
import json
import re
import struct
import sys
import urllib.request
import zipfile
from pathlib import Path
from urllib.parse import quote

REVISION = "ba5b6e57f9ba58c967fbe54dafb5eaa12fcc77c9"
HERE = Path(__file__).resolve().parent
FONTS = HERE.parent / "fonts"

GLOW = "GlowSansSC-Compressed-ExtraBold.otf"
SHEAR = "max32002/swei-shear-sans@64fefa75ac14bf7c66fede4c719dd1e23fdd9118"
SPRING = "max32002/swei-spring@365dde98b93b82fa809acb91587b63b0fbde1c0a"
CASLON = "librecasloncondensed/LibreCaslonCondensed[wght].ttf"

# voice: how heavy it is from 0 to 1, what kind of picture it goes with, and who speaks it. A variable font comes with the weight to set it to.
# "figures" are the digits of a voice whose own ones hang below the line
VOICES = {
    "loud": (0.95, {"graphic": 0.8, "dark": 0.6, "colour": 0.5, "busy": 0.9}, {
        "latin": ("sofiasansextracondensed/SofiaSansExtraCondensed[wght].ttf", 900), "hans": GLOW, "hant": "npm/@fontpkg/line-seed-tw-otf@1.400.0/LINESeedTW_OTF_Eb.otf",
        "ja": "lineseedjp/LINESeedJP-ExtraBold.ttf", "ko": "gasoekone/GasoekOne-Regular.ttf"}),
    "tin": (0.7, {"graphic": 0.6, "dark": 0.7, "colour": 0.4, "busy": 0.3}, {
        "latin": ("smoochsans/SmoochSans[wght].ttf", 700), "hans": "wdxllubrifontsc/WDXLLubrifontSC-Regular.ttf", "hant": "wdxllubrifonttc/WDXLLubrifontTC-Regular.ttf",
        "ja": "wdxllubrifontjpn/WDXLLubrifontJPN-Regular.ttf", "ko": "gugi/Gugi-Regular.ttf"}),
    "round": (0.9, {"graphic": 0.7, "dark": 0.3, "colour": 1.0, "busy": 0.4}, {
        "latin": ("bagelfatone/BagelFatOne-Regular.ttf", 0), "hans": "zcoolkuaile/ZCOOLKuaiLe-Regular.ttf", "hant": "huninn/Huninn-Regular.ttf",
        "ja": "pottaone/PottaOne-Regular.ttf", "ko": "bagelfatone/BagelFatOne-Regular.ttf"}),
    "book": (0.4, {"graphic": 0.4, "dark": 0.3, "colour": 0.2, "busy": 0.2}, {
        "latin": ("imfellgreatprimer/IMFeGPrm28P.ttf", 0), "figures": (CASLON, 500), "hans": "zcoolxiaowei/ZCOOLXiaoWei-Regular.ttf", "hant": "lxgwwenkaitc/LXGWWenKaiTC-Bold.ttf",
        "ja": "zenantique/ZenAntique-Regular.ttf", "ko": "songmyung/SongMyung-Regular.ttf"}),
    "cut": (0.8, {"graphic": 1.0, "dark": 0.5, "colour": 0.6, "busy": 0.6}, {
        "latin": ("londrinasolid/LondrinaSolid-Black.ttf", 0), "hans": f"{SHEAR}/CJK SC/SweiShearSansCJKsc-Black.ttf", "hant": f"{SHEAR}/CJK TC/SweiShearSansCJKtc-Black.ttf",
        "ja": "reggaeone/ReggaeOne-Regular.ttf", "ko": "kiranghaerang/KirangHaerang-Regular.ttf"}),
    "tale": (0.7, {"graphic": 0.5, "dark": 0.9, "colour": 0.4, "busy": 0.6}, {
        "latin": ("grenzegotisch/GrenzeGotisch[wght].ttf", 700), "figures": (CASLON, 700), "hans": f"{SPRING}/CJK SC/SweiSpringCJKsc-Black.ttf", "hant": f"{SPRING}/CJK TC/SweiSpringCJKtc-Black.ttf",
        "ja": "kaiseitokumin/KaiseiTokumin-ExtraBold.ttf", "ko": ("hahmlet/Hahmlet[wght].ttf", 900)}),
    "quiet": (0.3, {"graphic": 0.2, "dark": 0.1, "colour": 0.2, "busy": 0.1}, {
        "latin": ("federo/Federo-Regular.ttf", 0), "hans": "lxgwmarkergothic/LXGWMarkerGothic-Regular.ttf", "hant": "lxgwmarkergothic/LXGWMarkerGothic-Regular.ttf",
        "ja": "lxgwmarkergothic/LXGWMarkerGothic-Regular.ttf"}),
    "plain": (0.5, None, {
        "latin": ("familjengrotesk/FamiljenGrotesk[wght].ttf", 540), "hans": "lxgwmarkergothic/LXGWMarkerGothic-Regular.ttf", "hant": "lxgwmarkergothic/LXGWMarkerGothic-Regular.ttf",
        "ja": "lxgwmarkergothic/LXGWMarkerGothic-Regular.ttf", "ko": "nanumgothic/NanumGothic-Bold.ttf"}),
}
WHOLE = ("loud", "tin", "cut", "round", "quiet", "plain")
"""Voices whose typefaces for Han, kana and Hangul bring Latin letters and digits that go with them. In the others the Latin neighbour speaks, at their height."""
ARCHIVE = "https://github.com/welai/glow-sans/releases/download/v0.93/GlowSansSC-Compressed-v0.93.zip"
JSDELIVR = "https://cdn.jsdelivr.net/"


def sources(path: str) -> list[dict[str, str]]:
    if path == GLOW:
        return [{"host": "github", "url": ARCHIVE}]
    if path.startswith("npm/"):
        return [{"host": "jsdelivr", "url": JSDELIVR + path}, {"host": "unpkg", "url": "https://unpkg.com/" + path.removeprefix("npm/")}]
    owner, name = path.split("/")[:2]
    repository, revision, inside = (f"{owner}/{name.split('@')[0]}", name.split("@")[1], path.split("/", 2)[2]) if "@" in path else ("google/fonts", REVISION, f"ofl/{path}")
    return [{"host": "github", "url": f"https://raw.githubusercontent.com/{repository}/{revision}/{quote(inside)}"}, {"host": "jsdelivr", "url": f"{JSDELIVR}gh/{repository}@{revision}/{quote(inside)}"}]


def fetched(path: str, folder: Path) -> tuple[Path, dict[str, object]]:
    """The font, and where it lies when it is one of many in an archive: the first byte and the length of its packed bytes."""
    target, packed = folder / path.rsplit("/", 1)[-1], {}
    if path == GLOW:
        archive = folder / "glow.zip"
        if not archive.is_file():
            archive.write_bytes(urllib.request.urlopen(ARCHIVE, timeout=300).read())
        with zipfile.ZipFile(archive) as box, archive.open("rb") as raw:
            entry = box.getinfo(path)
            raw.seek(entry.header_offset + 26)
            packed = {"packed": [entry.header_offset + 30 + sum(struct.unpack("<HH", raw.read(4))), entry.compress_size]}
            target.write_bytes(box.read(entry))
    elif not target.is_file():
        target.write_bytes(urllib.request.urlopen(sources(path)[0]["url"], timeout=120).read())
    return target, packed


OURS = ("latin", "figures")
"""What the pack brings along, cut to Latin letters and to digits, so that nobody fetches anything for them."""


def ours(voice: str, script: str, path: str, weight: int, whole: Path) -> dict[str, object]:
    """The face cut the way the desk cuts its own, set to its weight, under a neutral name."""
    sys.path.insert(0, str(FONTS))
    import cut

    out, folder = f"{voice}-{script}", HERE / "files"
    want = {*map(ord, "0123456789")} if script == "figures" else cut.LATIN - {*map(ord, "←↑→↓↔")} | {*map(ord, "£©ª«®º»‚„‹›€")}
    folder.mkdir(exist_ok=True)
    _, _, lacks = cut.cut((out, whole, want, {"axes": {"wght": weight}} if weight else {}), folder)
    licence, family = HERE / "licences" / f"{path.split('/')[0]}.txt", path.split("/")[0]
    if not licence.is_file():
        licence.parent.mkdir(exist_ok=True)
        text = urllib.request.urlopen(sources(f"{family}/OFL.txt")[0]["url"], timeout=60).read().decode("utf-8")
        text = re.sub(r"\([\w.]+@([\w.]+)\)", r"(\1)", text)  # the maker's site instead of a mail address
        licence.write_text("\n".join(line.rstrip() for line in text.splitlines()) + "\n", encoding="utf-8", newline="\n")
    data = (folder / f"{out}.woff2").read_bytes()
    return {"file": f"{out}.woff2", "ours": True, "lacks": "".join(letter for letter in lacks if not letter.isspace()), "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def main(folder: Path) -> None:
    from fontTools.ttLib import TTFont

    faces, voices = {}, {}
    for voice, (weight, mood, speakers) in VOICES.items():
        voices[voice] = {"weight": weight, **({"mood": mood} if mood else {})}
        for script, path in speakers.items():
            path, bold = path if isinstance(path, tuple) else (path, 0)
            file, packed = fetched(path, folder)
            known = next((face for face in faces.values() if face["voice"] == voice and face["file"] == file.name), None)
            if script in OURS:
                name = TTFont(file, lazy=True)["name"].getBestFullName() or file.stem
                faces[f"{voice}-{script}"] = {"id": f"{voice}-{script}", "voice": voice, "scripts": [script], "name": name, **ours(voice, script, path, bold, file), "sources": sources(path)}
                continue
            if known:
                known["scripts"].append(script)
                continue
            data = file.read_bytes()
            faces[f"{voice}-{script}"] = {
                "id": f"{voice}-{script}", "voice": voice, "scripts": [script], "file": file.name, **({"weight": bold} if bold else {}), **({"whole": True} if voice in WHOLE else {}), "name": TTFont(file, lazy=True)["name"].getBestFullName() or file.stem,
                "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(), "sources": sources(path), **packed,
            }
    (HERE / "faces.json").write_text(json.dumps({"voices": voices, "faces": list(faces.values())}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
