"""What names a person or their computer in a text that leaves it. Cards, shared pictures and the report all ask here."""
from __future__ import annotations

import getpass
import re
import socket
from collections.abc import Callable
from pathlib import Path

_KEYS = re.compile(
    r"\b(?:(?:sk|pk|hf|gh[opsu]|github_pat|glpat|xox[abp]|pst|civitai)[-_][\w-]{8,}|r8_\w{30,}|key[-_](?=[\w-]*\d)[\w-]{16,}|AIza[\w-]{16,}|eyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]*|[A-Fa-f0-9]{32,}\b)"
    r"|\b(?i:bearer)\s+(?:[\w.~+/=-]{16,}|(?=[\w.~+/=-]*\d)[\w.~+/=-]{8,})|(?<=://)[^/\s@]+@"
    r"|\b(?=[A-Za-z0-9+]*\d)(?=[A-Za-z0-9+]*[A-Z])(?=[A-Za-z0-9+]*[a-z])[A-Za-z0-9+]{40,}={0,2}"
    r"|(?<![\w\\/])(?=[A-Za-z0-9+/]*\d)(?=[A-Za-z0-9+/]*[A-Z])(?=[A-Za-z0-9+/]*[a-z])[A-Za-z0-9+/]{40,}={0,2}"
)
# The words for names that were taken out already.
_TAKEN = r"<(?:user|computer|organisation|account|address)>"
_START = rf"(?:(?<![A-Za-z])[A-Za-z]:[\\/]|\\\\|(?i:\bfile):/+|(?<![\w:/.])//(?=(?:[\w.$-]|{_TAKEN})+/)|(?<![\w:/.])/(?=(?:[\w.-]|{_TAKEN})+/|{_TAKEN}\\)|(?<!\w)~[\\/]|%[A-Za-z]\w*%[\\/]|\$(?:env:)?[A-Z][A-Z_]+[\\/])"
# A name in a path may hold spaces, commas and an apostrophe.
_LETTER = rf"(?:{_TAKEN}|(?<=\w)'(?=\w)|[^\"'<>|*?\r\n\\/])"
_ENDING = r"\.[A-Za-z]\w{1,11}(?=$|[\s,;:)\]])"
_PATHS = re.compile(rf"{_START}(?:(?:(?!{_ENDING}){_LETTER})*[\\/])*(?:(?:(?![,;]){_LETTER})*?{_ENDING}|(?:(?![,;]){_LETTER})*)", re.M)
_ADDRESSES = re.compile(
    r"[\w.+-]+@[\w-]+\.[\w.-]+|\bhttps?://(?:localhost|[\w-]+\.local|\d[\d.]*)(?::\d+)?\S*|(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])(?::\d+)?"
    r"|(?<![\w:])(?:[0-9a-f]{1,4}:){3,7}[0-9a-f]{1,4}(?![\w:])|(?<![\w:])(?:[0-9a-f]{1,4}:){1,6}:(?:[0-9a-f]{1,4}(?::[0-9a-f]{1,4})*)?(?![\w:])",
    re.I,
)
_NOBODY = {"user", "admin", "root", "home", "owner", "comfyui"}


def names() -> set[str]:
    """What this person and this computer are called."""
    found = {socket.gethostname(), Path.home().name}
    try:
        found.add(getpass.getuser())
    except (OSError, KeyError, ImportError):
        pass
    return {name for name in found if len(name) > 1 and name.lower() not in _NOBODY}


def cleaned(text: str, instead: Callable[[str, str], str] = lambda kind, found: "") -> str:
    """The text without keys, names, folders and addresses. `instead` gets the kind and what was found, and says what stands there now."""
    called = re.compile("|".join(rf"(?<![A-Za-z0-9]){re.escape(name)}(?![A-Za-z0-9])" for name in sorted(names(), key=len, reverse=True)) or r"(?!)", re.I)
    # A path may begin with a name, and a name may stand before the rest of a path.
    for kind, pattern in (("keys", _KEYS), ("folders", _PATHS), ("names", called), ("folders", _PATHS), ("addresses", _ADDRESSES)):
        text = pattern.sub(lambda found, kind=kind: instead(kind, found[0]), text)
    return text
