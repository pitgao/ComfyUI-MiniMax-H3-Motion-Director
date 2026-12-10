"""Small, dependency-free H3 attention estimate used by Anchor Ladder preflight."""

from __future__ import annotations

LATENT_FRAME_DIVISOR = 4
LATENT_FRAME_OFFSET = 1
SPATIAL_STRIDE = 32
PICTURE_ASPECT = 16.0 / 9.0
ATTENTION_KB_PER_TOKEN = 34.1
_GB = 1024.0 ** 3


def latent_frames(frames: int) -> int:
    count = max(1, int(frames or 0))
    return (count - 1) // LATENT_FRAME_DIVISOR + LATENT_FRAME_OFFSET if int(frames or 0) > 0 else 0


def video_tokens(frames: int, width: int, height: int) -> int:
    latent = latent_frames(frames)
    return latent * (max(0, int(width or 0)) // SPATIAL_STRIDE) * (max(0, int(height or 0)) // SPATIAL_STRIDE)


def picture_tokens(pictures: int, ref_long_edge: int, aspect: float = PICTURE_ASPECT) -> int:
    edge = max(0, int(ref_long_edge or 0))
    count = max(0, int(pictures or 0))
    if edge <= 0 or count <= 0:
        return 0
    cols = max(1, edge // SPATIAL_STRIDE)
    rows = max(1, int(round((edge / aspect) / SPATIAL_STRIDE)))
    return cols * rows * count


def attention_workspace_gb(tokens: int, kb_per_token: float = ATTENTION_KB_PER_TOKEN) -> float:
    return max(0.0, float(tokens or 0)) * float(kb_per_token) * 1024.0 / _GB
