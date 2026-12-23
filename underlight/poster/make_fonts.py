"""Make the Latin letters in `fonts/` and the list `faces.json` again: `python underlight/poster/make_fonts.py <folder for the downloads>`.

Needs `fonttools` and `brotli`, which the pack itself does not. Every face is under the SIL Open Font License 1.1 and comes
from https://github.com/google/fonts at the revision below. The cut-down letters carry names of their own, because some
authors reserve the original one for the untouched font.
"""
import hashlib
import json
import sys
import urllib.request
from pathlib import Path
from urllib.parse import quote

REVISION = "ba5b6e57f9ba58c967fbe54dafb5eaa12fcc77c9"
HERE = Path(__file__).resolve().parent
LATIN = [*range(0x20, 0x7F), *range(0xA0, 0x180), 0x218, 0x219, 0x21A, 0x21B, 0x1E9E, *range(0x2010, 0x2016), *range(0x2018, 0x201F), 0x2022, 0x2026, 0x2039, 0x203A, 0x20AC, 0x2122]

# voice: how heavy it is from 0 to 1, what kind of picture it goes with, and who speaks it
VOICES = {
    "loud": (0.95, {"graphic": 0.8, "dark": 0.6, "colour": 0.5, "busy": 0.9}, {
        "latin": ("sofiasansextracondensed/SofiaSansExtraCondensed[wght].ttf", 900), "hans": "adobe", "hant": "delagothicone/DelaGothicOne-Regular.ttf",
        "ja": "delagothicone/DelaGothicOne-Regular.ttf", "ko": "blackhansans/BlackHanSans-Regular.ttf"}),
    "tin": (0.7, {"graphic": 0.6, "dark": 0.7, "colour": 0.4, "busy": 0.3}, {
        "latin": ("wdxllubrifontsc/WDXLLubrifontSC-Regular.ttf", 0), "hans": "wdxllubrifontsc/WDXLLubrifontSC-Regular.ttf", "hant": "wdxllubrifonttc/WDXLLubrifontTC-Regular.ttf",
        "ja": "wdxllubrifontjpn/WDXLLubrifontJPN-Regular.ttf", "ko": "gugi/Gugi-Regular.ttf"}),
    "round": (0.9, {"graphic": 0.7, "dark": 0.3, "colour": 1.0, "busy": 0.4}, {
        "latin": ("bagelfatone/BagelFatOne-Regular.ttf", 0), "hans": "zcoolkuaile/ZCOOLKuaiLe-Regular.ttf", "hant": "huninn/Huninn-Regular.ttf",
        "ja": "pottaone/PottaOne-Regular.ttf", "ko": "bagelfatone/BagelFatOne-Regular.ttf"}),
    "book": (0.4, {"graphic": 0.4, "dark": 0.3, "colour": 0.2, "busy": 0.2}, {
        "latin": ("imfellgreatprimer/IMFeGPrm28P.ttf", 0), "hans": "zcoolxiaowei/ZCOOLXiaoWei-Regular.ttf", "hant": "lxgwwenkaitc/LXGWWenKaiTC-Bold.ttf",
        "ja": "zenantique/ZenAntique-Regular.ttf", "ko": "songmyung/SongMyung-Regular.ttf"}),
    "cut": (0.8, {"graphic": 1.0, "dark": 0.5, "colour": 0.6, "busy": 0.6}, {
        "latin": ("londrinasolid/LondrinaSolid-Black.ttf", 0), "hans": "mashanzheng/MaShanZheng-Regular.ttf",
        "ja": "reggaeone/ReggaeOne-Regular.ttf", "ko": "eastseadokdo/EastSeaDokdo-Regular.ttf"}),
    "tale": (0.7, {"graphic": 0.5, "dark": 0.9, "colour": 0.4, "busy": 0.6}, {
        "latin": ("grenzegotisch/GrenzeGotisch[wght].ttf", 700), "ja": "kaiseitokumin/KaiseiTokumin-ExtraBold.ttf"}),
    "quiet": (0.3, {"graphic": 0.2, "dark": 0.1, "colour": 0.2, "busy": 0.1}, {
        "latin": ("federo/Federo-Regular.ttf", 0), "hans": "lxgwmarkergothic/LXGWMarkerGothic-Regular.ttf", "hant": "lxgwmarkergothic/LXGWMarkerGothic-Regular.ttf",
        "ja": "lxgwmarkergothic/LXGWMarkerGothic-Regular.ttf"}),
    "plain": (0.5, None, {
        "latin": ("familjengrotesk/FamiljenGrotesk[wght].ttf", 540), "hans": "lxgwmarkergothic/LXGWMarkerGothic-Regular.ttf", "hant": "lxgwmarkergothic/LXGWMarkerGothic-Regular.ttf",
        "ja": "lxgwmarkergothic/LXGWMarkerGothic-Regular.ttf", "ko": "nanumgothic/NanumGothic-Bold.ttf"}),
}
ADOBE = "https://raw.githubusercontent.com/adobe-fonts/source-han-sans/2.005R/OTF/SimplifiedChinese/SourceHanSansSC-Heavy.otf"
MIRROR = "https://cdn.jsdelivr.net/gh/"


def sources(path: str) -> list[dict[str, str]]:
    if path == "adobe":
        return [{"host": "github", "url": ADOBE}, {"host": "jsdelivr", "url": MIRROR + "adobe-fonts/source-han-sans@2.005R/OTF/SimplifiedChinese/SourceHanSansSC-Heavy.otf"}]
    return [{"host": "github", "url": f"https://raw.githubusercontent.com/google/fonts/{REVISION}/ofl/{quote(path)}"}, {"host": "jsdelivr", "url": f"{MIRROR}google/fonts@{REVISION}/ofl/{quote(path)}"}]


def fetched(path: str, folder: Path) -> Path:
    target = folder / ("SourceHanSansSC-Heavy.otf" if path == "adobe" else path.split("/")[1])
    if not target.is_file():
        target.write_bytes(urllib.request.urlopen(sources(path)[0]["url"], timeout=120).read())
    return target


def cut_down(source: Path, weight: int, voice: str) -> tuple[Path, str]:
    from fontTools import subset
    from fontTools.ttLib import TTFont
    from fontTools.varLib import instancer

    font = TTFont(source)
    words = str(font["name"].getDebugName(0) or "")
    if weight:
        font = instancer.instantiateVariableFont(font, {"wght": weight})
    options = subset.Options(flavor="woff2", layout_features=["*"], name_IDs=[0, 13, 14], hinting=False, notdef_outline=True)
    cutter = subset.Subsetter(options)
    cutter.populate(unicodes=LATIN)
    cutter.subset(font)
    for number, name in ((1, f"Letters {voice.title()}"), (2, "Regular"), (4, f"Letters {voice.title()}"), (6, f"Letters-{voice.title()}")):
        font["name"].setName(name, number, 3, 1, 0x409)
    target = HERE / "fonts" / f"{voice}.woff2"
    font.flavor = "woff2"
    font.save(target)
    return target, words


def main(folder: Path) -> None:
    from fontTools.ttLib import TTFont

    faces, voices, owners = {}, {}, []
    for voice, (weight, mood, speakers) in VOICES.items():
        voices[voice] = {"weight": weight, **({"mood": mood} if mood else {})}
        for script, path in speakers.items():
            if script == "latin":
                here, words = cut_down(fetched(path[0], folder), path[1], voice)
                owners.append(f"{here.name}: from {path[0].split('/')[1]}. {words.strip()}")
                faces[f"{voice}-latin"] = {"id": f"{voice}-latin", "voice": voice, "scripts": ["latin"], "file": here.name, "name": path[0].split("/")[1].split("[")[0].split("-")[0]}
                continue
            file = fetched(path, folder)
            known = next((face for face in faces.values() if face["voice"] == voice and face["file"] == file.name), None)
            if known:
                known["scripts"].append(script)
                continue
            data = file.read_bytes()
            faces[f"{voice}-{script}"] = {
                "id": f"{voice}-{script}", "voice": voice, "scripts": [script], "file": file.name, "name": TTFont(file, lazy=True)["name"].getBestFullName() or file.stem,
                "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(), "sources": sources(path),
            }
    (HERE / "faces.json").write_text(json.dumps({"voices": voices, "faces": list(faces.values())}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    (HERE / "fonts" / "NOTICE").write_text("Cut down to Latin letters and renamed. All under the SIL Open Font License 1.1, see OFL.txt.\n\n" + "\n".join(owners) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
