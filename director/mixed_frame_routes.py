"""HTTP endpoints for extracting original uploaded-video frames in Mixed R2V."""
from __future__ import annotations

import os
import re
from pathlib import PurePosixPath
from aiohttp import web


def _video_descriptor(body: dict) -> dict:
    video = body.get("video") if isinstance(body.get("video"), dict) else body
    name = str(video.get("videoFile") or video.get("fileName") or "").strip()
    normalized = name.replace("\\", "/")
    subfolder = str(video.get("subfolder") or "").strip().replace("\\", "/")
    unsafe_name = (
        not name
        or normalized.startswith("/")
        or normalized.startswith("//")
        or re.match(r"^[A-Za-z]:", normalized) is not None
        or ".." in PurePosixPath(normalized).parts
    )
    unsafe_subfolder = (
        subfolder.startswith("/")
        or subfolder.startswith("//")
        or re.match(r"^[A-Za-z]:", subfolder) is not None
        or ".." in PurePosixPath(subfolder).parts
    )
    if unsafe_name or unsafe_subfolder:
        raise ValueError("A valid relative uploaded videoFile/subfolder path is required.")
    return {
        "videoFile": name,
        "fileName": str(video.get("fileName") or os.path.basename(name)),
        "subfolder": subfolder,
        "type": "input",
        "assetId": str(video.get("assetId") or video.get("asset_id") or ""),
    }


async def extract_mixed_frame(request):
    try:
        body = await request.json()
        video = _video_descriptor(body)
        from ..lib.video_frame_extract import extract_reference_video_frame
        frame = extract_reference_video_frame(
            video,
            frame_index=body.get("frameIndex"),
            time_sec=body.get("timeSec"),
        )
        return web.json_response({"ok": True, "frame": frame})
    except (ValueError, TypeError) as exc:
        return web.json_response({"ok": False, "error": str(exc)}, status=400)
    except Exception as exc:
        return web.json_response({"ok": False, "error": str(exc)}, status=500)


def register_mixed_frame_routes(routes, register_route):
    register_route(routes, "POST", "/minimax/motion-director/mixed/extract-frame", extract_mixed_frame)
