"""Write `faces.json` again: `python underlight/poster/make_fonts.py <folder for the downloads>`.

Needs `fonttools`, which the pack itself does not. Every face is under the SIL Open Font License 1.1.
"""
import hashlib
import json
import sys
import urllib.request
from pathlib import Path
from urllib.parse import quote

REVISION = "ba5b6e57f9ba58c967fbe54dafb5eaa12fcc77c9"
HERE = Path(__file__).resolve().parent

# voice: how heavy it is from 0 to 1, what kind of picture it goes with, and who speaks it. Latin fonts come with the weight to set a variable one to, or 0
VOICES = {
    "loud": (0.95, {"graphic": 0.8, "dark": 0.6, "colour": 0.5, "busy": 0.9}, {
        "latin": ("sofiasansextracondensed/SofiaSansExtraCondensed[wght].ttf", 900), "hans": "adobe", "hant": "delagothicone/DelaGothicOne-Regular.ttf",
        "ja": "delagothicone/DelaGothicOne-Regular.ttf", "ko": "blackhansans/BlackHanSans-Regular.ttf"}),
    "tin": (0.7, {"graphic": 0.6, "dark": 0.7, "colour": 0.4, "busy": 0.3}, {
        "latin": ("smoochsans/SmoochSans[wght].ttf", 700), "hans": "wdxllubrifontsc/WDXLLubrifontSC-Regular.ttf", "hant": "wdxllubrifonttc/WDXLLubrifontTC-Regular.ttf",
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


def main(folder: Path) -> None:
    from fontTools.ttLib import TTFont

    faces, voices = {}, {}
    for voice, (weight, mood, speakers) in VOICES.items():
        voices[voice] = {"weight": weight, **({"mood": mood} if mood else {})}
        for script, path in speakers.items():
            path, bold = path if isinstance(path, tuple) else (path, 0)
            file = fetched(path, folder)
            known = next((face for face in faces.values() if face["voice"] == voice and face["file"] == file.name), None)
            if known:
                known["scripts"].append(script)
                continue
            data = file.read_bytes()
            faces[f"{voice}-{script}"] = {
                "id": f"{voice}-{script}", "voice": voice, "scripts": [script], "file": file.name, **({"weight": bold} if bold else {}), "name": TTFont(file, lazy=True)["name"].getBestFullName() or file.stem,
                "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(), "sources": sources(path),
            }
    (HERE / "faces.json").write_text(json.dumps({"voices": voices, "faces": list(faces.values())}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
