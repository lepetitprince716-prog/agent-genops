from __future__ import annotations

import base64
import json
import sys
from typing import Any

from . import operations
from .client import Desk, plain

VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")


def serve() -> int:
    desk = Desk("chat")
    who = {"name": ""}
    for line in sys.stdin.buffer:
        if not line.strip():
            continue
        try:
            message = json.loads(line)
        except ValueError:
            _send({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "not JSON"}})
            continue
        if "id" not in message:
            continue
        try:
            _send({"jsonrpc": "2.0", "id": message["id"], "result": _answer(desk, who, message.get("method", ""), message.get("params") or {})})
        except LookupError as error:
            _send({"jsonrpc": "2.0", "id": message["id"], "error": {"code": -32601, "message": str(error)}})
    return 0


def _answer(desk: Desk, who: dict[str, str], method: str, params: dict[str, Any]) -> dict[str, Any]:
    if method == "initialize":
        who["name"] = (params.get("clientInfo") or {}).get("title") or (params.get("clientInfo") or {}).get("name", "")
        wanted = params.get("protocolVersion")
        return {
            "protocolVersion": wanted if wanted in VERSIONS else VERSIONS[0],
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "underlight", "title": "Underlight Sketchiii", "version": "0.1.0"},
            "instructions": "The person has the idea; you imagine the picture and write the words for the model. Start with list_cards, read the writing card, then make. Do what NEXT says.",
        }
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": [
            {"name": op.name, "description": op.about, "inputSchema": op.schema, "annotations": {"readOnlyHint": not op.writes, "openWorldHint": False}}
            for op in operations.offered("chat")
        ]}
    if method == "tools/call":
        given = dict(params.get("arguments") or {})
        if params["name"] in ("make", "change") and not given.get("written_by"):
            given["written_by"] = who["name"]
        answer = desk.do(params["name"], given)
        content: list[dict[str, Any]] = [{"type": "text", "text": plain(answer)}]
        for picture in (answer.get("result") or {}).get("pictures", []):
            body, kind = desk.picture(picture["path"])
            content.append({"type": "image", "data": base64.b64encode(body).decode(), "mimeType": kind})
        return {"content": content, "isError": not answer["ok"]}
    raise LookupError(f"no method {method}")


def _send(message: dict[str, Any]) -> None:
    sys.stdout.buffer.write(json.dumps(message, ensure_ascii=False).encode("utf-8") + b"\n")
    sys.stdout.buffer.flush()
