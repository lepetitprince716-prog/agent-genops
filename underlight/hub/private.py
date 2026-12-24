"""What names a person or their computer in a text that leaves it. Cards, shared pictures and the report all ask here."""
from __future__ import annotations

import getpass
import re
import socket
import unicodedata
from collections.abc import Callable
from pathlib import Path

# Chinese, Japanese and Korean stand right beside a key or a path without a space, so where a word begins is asked of Latin letters only.
_KEYS = re.compile(
    r"(?a:\b(?:(?:sk|pk|hf|gh[opsu]|github_pat|glpat|xox[abp]|pst|civitai)[-_][\w-]{8,}|r8_\w{30,}|key[-_](?=[\w-]{0,60}\d)[\w-]{16,}|AIza[\w-]{16,}|eyJ[\w-]{10,400}\.[\w-]{10,}\.[\w-]*|[A-Fa-f0-9]{32,}\b))"
    r"|(?a:\b)(?i:bearer)\s+(?a:[\w.~+/=-]{16,}|(?=[\w.~+/=-]*\d)[\w.~+/=-]{8,})|(?<=://)[^/\s@]+@"
    r"|(?<![A-Za-z0-9+])(?=[A-Za-z0-9+]*\d)(?=[A-Za-z0-9+]*[A-Z])(?=[A-Za-z0-9+]*[a-z])[A-Za-z0-9+]{40,}={0,2}"
    r"|(?<![A-Za-z0-9+/\\])(?=[A-Za-z0-9+/]*\d)(?=[A-Za-z0-9+/]*[A-Z])(?=[A-Za-z0-9+/]*[a-z])[A-Za-z0-9+/]{40,}={0,2}"
)
# The words for names that were taken out already.
_TAKEN = r"<(?:name|user|computer|organisation|account|address)>"
_START = (
    rf"(?:(?<![A-Za-z])[A-Za-z]:[\\/]|\\\\|(?a:\b)(?i:file):/+|(?a:(?<![\w:/.])//(?=(?:[\w.$-]|{_TAKEN})+/))|(?<![\w:/.])/(?=(?:[\w.-]|{_TAKEN})+/|{_TAKEN}\\)|(?a:(?<![\w:/.]))/(?=(?i:home|users|volumes|mnt|media|root|run|srv|opt|data|tmp|var|workspace)/)"
    r"|(?<!\w)~[\\/]|(?a:(?<!\w)~[\\/](?=[\w.]))|%[A-Za-z]\w*%[\\/]|\$(?:env:)?[A-Z][A-Z_]+[\\/])"
)
# A name in a path may hold spaces, commas and an apostrophe.
_LETTER = rf"(?:{_TAKEN}|(?<=\w)'(?=\w)|[^\"'<>|*?\r\n\\/])"
_ENDING = r"\.[A-Za-z]\w{1,11}(?=$|[\s,;:)\]])"
_PATHS = re.compile(rf"{_START}(?:(?:(?!{_ENDING}){_LETTER})*[\\/])*(?:(?:(?![,;]){_LETTER})*?{_ENDING}|(?:(?![,;]){_LETTER})*)", re.M)
_ADDRESSES = re.compile(
    r"(?<![\w.+-])[\w.+-]+@[\w-]+\.[\w.-]+|(?a:\b)https?://(?:localhost|[\w-]+\.local|\d[\d.]*)(?::\d+)?\S*|(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])(?::\d+)?"
    r"|(?a:(?<![\w:])(?:(?:[0-9a-f]{1,4}:){3,7}[0-9a-f]{1,4}|(?:[0-9a-f]{1,4}:){1,6}:(?:[0-9a-f]{1,4}(?::[0-9a-f]{1,4})*)?)(?![\w:]))",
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
    return {name for name in map(str.strip, found) if len(name) > 1 and name.lower() not in _NOBODY}


def _spelled(name: str) -> str:
    """A name as a sentence writes it, and as files, addresses and other systems do: `mariette_duval`, `Mariette%20Duval`, an accent as a sign of its own."""
    forms = {unicodedata.normalize(form, each) for form in ("NFC", "NFD") for each in (name, name.casefold())}
    return "|".join(r"(?:[\s._-]|%20)+".join(map(re.escape, form.split())) for form in sorted(forms, key=len, reverse=True))


def cleaned(text: str, instead: Callable[[str, str], str] = lambda kind, found: "") -> str:
    """The text without keys, names, folders and addresses. `instead` gets the kind and what was found, and says what stands there now."""
    called = re.compile("|".join(rf"(?<![A-Za-z0-9])(?:{_spelled(name)})(?![A-Za-z0-9])" for name in sorted(names(), key=len, reverse=True)) or r"(?!)", re.I)
    # A path may begin with a name, and a name may stand before the rest of a path.
    for kind, pattern in (("keys", _KEYS), ("folders", _PATHS), ("names", called), ("folders", _PATHS), ("addresses", _ADDRESSES)):
        text = pattern.sub(lambda found, kind=kind: instead(kind, found[0]), text)
    return text
