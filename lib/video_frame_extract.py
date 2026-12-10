"""Extract exact source-video frames for Mixed R2V boundary binding.

Frames are decoded from the original uploaded file, never from H3's aligned or
resampled reference-video tensor. The resulting PNG is stored under ComfyUI's
input directory so normal timeline image loading and cache identity work.
"""
from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path

import numpy as np
from PIL import Image

from .video_io import resolve_video_path, probe_video_file, _require_cv2


def extract_reference_video_frame(video: dict, *, frame_index=None, time_sec=None) -> dict:
    if not isinstance(video, dict):
        raise ValueError("Reference video descriptor must be an object.")
    path = resolve_video_path(video)
    cv2 = _require_cv2()
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        raise ValueError(f"Cannot open reference video: {path}")
    try:
        metadata = probe_video_file(path)
        fps = float(metadata.get("native_fps") or cap.get(cv2.CAP_PROP_FPS) or 0.0)
        count = int(metadata.get("frame_count") or cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        probe_method = str(metadata.get("probe_method") or "")
        if fps <= 0 or count <= 0:
            raise ValueError("Reference video has no valid FPS or frame count.")

        is_last = str(frame_index).lower() == "last"
        if is_last:
            # Exact ffprobe counts can be seeked directly. Estimated/OpenCV
            # counts are not trusted for the tail: decode to EOF and use the
            # actual final decoded source frame.
            if probe_method not in {"ffprobe_nb_frames", "ffprobe_count_frames"}:
                cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                last = None
                decoded = 0
                while True:
                    read_ok, candidate = cap.read()
                    if not read_ok or candidate is None:
                        break
                    last = candidate
                    decoded += 1
                if last is None or decoded <= 0:
                    raise ValueError("Could not decode the true last frame of the original reference video.")
                count = decoded
                index = decoded - 1
                ok, bgr = True, last
            else:
                index = count - 1
                cap.set(cv2.CAP_PROP_POS_FRAMES, index)
                ok, bgr = cap.read()
                if not ok or bgr is None:
                    cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    last = None
                    decoded = 0
                    while True:
                        read_ok, candidate = cap.read()
                        if not read_ok or candidate is None:
                            break
                        last = candidate
                        decoded += 1
                    if last is None or decoded <= 0:
                        raise ValueError("Could not decode the true last frame of the original reference video.")
                    count = decoded
                    index = decoded - 1
                    ok, bgr = True, last
        else:
            if time_sec is not None:
                seconds = float(time_sec)
                if seconds < 0:
                    raise ValueError("Frame extraction time must be >= 0.")
                index = int(round(seconds * fps))
            elif frame_index is not None:
                index = int(frame_index)
            else:
                index = 0
            if index < 0 or index >= count:
                raise ValueError(f"Requested source frame {index} is outside 0..{count - 1}.")
            cap.set(cv2.CAP_PROP_POS_FRAMES, index)
            ok, bgr = cap.read()

        if not ok or bgr is None:
            raise ValueError(f"Could not decode original source frame {index}.")
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        stat = os.stat(path)
        identity = f"{os.path.realpath(path)}|{stat.st_size}|{stat.st_mtime_ns}|{index}"
        digest = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:20]
        safe_stem = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(path).stem)[:48] or "video"
        relative = f"minimax_mixed_frames/{safe_stem}_{digest}.png"
        from folder_paths import get_input_directory
        destination = Path(get_input_directory()) / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        Image.fromarray(np.ascontiguousarray(rgb)).save(destination, format="PNG")
        return {
            "imageFile": relative.replace("\\", "/"),
            "frameIndex": int(index),
            "timeSec": float(index / fps),
            "nativeFps": float(fps),
            "sourceFrameCount": int(count),
            "sourceVideo": str(video.get("videoFile") or video.get("fileName") or ""),
            "sourceAssetId": str(video.get("assetId") or video.get("asset_id") or ""),
            "sourceStat": {"size": int(stat.st_size), "mtimeNs": int(stat.st_mtime_ns)},
            "width": int(rgb.shape[1]),
            "height": int(rgb.shape[0]),
        }
    finally:
        cap.release()
