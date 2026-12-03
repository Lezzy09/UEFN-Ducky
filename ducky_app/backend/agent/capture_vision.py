"""Attach capture-tool PNGs to the next model turn for vision."""

from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import Any

from backend.agent.message_attachment import MessageAttachment

_CAPTURE_TOOLS = frozenset(
    {
        "take_high_res_screenshot",
        "blender_get_viewport_screenshot",
        "uefn_window_capture",
        "uefn_popups",
        "fortnite_client_capture",
        "fortnite_client_move",
        "ducky_publish_private_version",
        "umg_preview_image",
    }
)
_MAX_VISION_BYTES = 8 * 1024 * 1024


def is_capture_tool(name: str) -> bool:
    return (name or "").strip() in _CAPTURE_TOOLS


def _parse_result_obj(data: Any) -> dict[str, Any] | None:
    if isinstance(data, dict):
        return data
    if not isinstance(data, str):
        return None
    text = data.strip()
    if not text.startswith("{") and not text.startswith("["):
        # Tool may return "json\nImage..." text — take first JSON object line.
        for line in text.splitlines():
            line = line.strip()
            if line.startswith("{"):
                text = line
                break
    try:
        from backend.agent.serialization import parse_tool_result_envelope

        obj = parse_tool_result_envelope(text)
        if isinstance(obj, dict):
            return obj
    except Exception:
        pass
    try:
        obj = json.loads(text)
        return obj if isinstance(obj, dict) else None
    except Exception:
        return None


def vision_attachments_from_capture_result(
    tool_name: str,
    data: Any,
) -> list[MessageAttachment]:
    """Load project PNG from a capture tool result for multimodal user attach."""
    if not is_capture_tool(tool_name):
        return []
    obj = _parse_result_obj(data)
    if not obj:
        return []
    # uefn_popups: one numbered capture per popup; fortnite_client_move: before + after.
    nested = [p for key in ("popups", "files") if isinstance(obj.get(key), list) for p in obj[key]]
    paths = [str(obj.get("path") or "").strip()] + [
        str(p.get("path") or "").strip() for p in nested if isinstance(p, dict)
    ]
    out: list[MessageAttachment] = []
    for path in paths:
        src = Path(path) if path else None
        if src is None or not src.is_file():
            continue
        try:
            raw = src.read_bytes()
        except OSError:
            continue
        if not raw or len(raw) > _MAX_VISION_BYTES:
            continue
        out.append(
            MessageAttachment(
                kind="image",
                name=src.name or "capture.png",
                mime="image/png",
                data_base64=base64.b64encode(raw).decode("ascii"),
            )
        )
    return out
