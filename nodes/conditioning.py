# Portions derived from ComfyUI_MiniMaxH3_Director
# Copyright AIMixer and contributors
# Originally licensed under Apache License 2.0
# Modified for MiniMax H3 Motion Director, 2026-08-09
# This derivative project is distributed under GPL-3.0.
# See NOTICE and LICENSES/Apache-2.0-AIMixer.txt.

"""MiniMax H3 conditioning — delegates to ComfyUI official MiniMaxH3 nodes."""

from __future__ import annotations

import inspect
import torch

from ..lib.image_prep import fit_canvas, preflight_h3_visual_conditioning
from ..lib.ref_images import MAX_REFERENCE_IMAGES, REF_IMAGE_KEY_PREFIX, flatten_reference_kwargs
from ..lib.task_modes import TASK_DESCRIPTIONS, infer_task
from ..patches.markers import MC_KEY


def _encode_source_bridge_anchor(vae, frame, *, width: int, height: int):
    if not isinstance(frame, torch.Tensor) or frame.ndim != 4 or int(frame.shape[0]) != 1:
        raise ValueError("Source Bridge anchor must be one IMAGE frame [1,H,W,C].")
    resized = fit_canvas(frame, int(width), int(height))
    encoded = vae.encode(resized)
    if not isinstance(encoded, torch.Tensor) or encoded.ndim != 5:
        raise ValueError(
            "Source Bridge video VAE must return [B,C,T,H,W], got %r."
            % (getattr(encoded, "shape", type(encoded)),)
        )
    if int(encoded.shape[2]) != 1:
        raise ValueError(
            "Source Bridge single-frame anchor encoded to %d temporal steps; expected 1."
            % int(encoded.shape[2])
        )
    return encoded


def append_minimax_keyframe_anchors(
    conditioning,
    *,
    vae,
    first_frame,
    last_frame,
    frame_count: int,
    width: int,
    height: int,
):
    """Append H3-native first/last anchors after ReferenceToVideo conditioning.

    The official reference node builds ``minimax_refs`` and the target latent
    first.  This helper then adds two keyframes on the existing H3 layout: frame
    0 from the left nominal generation and frame 4 from the right generation.
    """
    if int(frame_count) != 5:
        raise ValueError("Source Bridge anchors require exactly 5 target frames.")
    if not isinstance(conditioning, (list, tuple)) or not conditioning:
        raise ValueError("Source Bridge positive conditioning is empty.")

    first_latent = _encode_source_bridge_anchor(
        vae, first_frame, width=width, height=height
    )
    last_latent = _encode_source_bridge_anchor(
        vae, last_frame, width=width, height=height
    )
    keyframes = [
        {
            "resolved_frame_index": 0,
            MC_KEY: 0,
            "latent": first_latent,
        },
        {
            "resolved_frame_index": 0,
            MC_KEY: 4,
            "latent": last_latent,
        },
    ]

    merged = []
    for entry in conditioning:
        if not isinstance(entry, (list, tuple)) or len(entry) < 2:
            raise ValueError("Source Bridge conditioning entry has an invalid shape.")
        metadata = dict(entry[1] or {})
        if metadata.get("minimax_keyframes"):
            raise ValueError(
                "Source Bridge conditioning already contains MiniMax keyframes; "
                "refusing to overwrite them."
            )
        # Keep the exact refs payload that the official ReferenceToVideo node
        # produced; h3_layout.py already supports refs + marked keyframes.
        metadata["minimax_keyframes"] = [dict(item) for item in keyframes]
        metadata["minimax_frame_count"] = 5
        merged.append([entry[0], metadata, *entry[2:]])
    return merged


def _call_official_h3_node(node_cls, inputs: dict, *, required: tuple[str, ...], optional_defaults=None):
    """Call an official H3 node by its live signature, never by positional guesses.

    Unknown non-empty inputs are rejected rather than silently discarded. This
    makes upstream API changes visible before a generation can lose a reference.
    """
    try:
        descriptor = inspect.getattr_static(node_cls, "execute")
    except AttributeError:
        descriptor = None
    node_instance = None
    if isinstance(descriptor, classmethod):
        execute = getattr(node_cls, "execute")
    elif isinstance(descriptor, staticmethod):
        execute = descriptor.__func__
    elif inspect.isfunction(descriptor):
        try:
            node_instance = node_cls()
            execute = getattr(node_instance, "execute")
        except Exception as exc:
            raise RuntimeError(
                f"Official H3 node {node_cls.__name__}.execute changed to an "
                f"instance method that cannot be initialized: {exc}"
            ) from exc
    else:
        execute = getattr(node_cls, "execute", None)

    if not callable(execute):
        raise RuntimeError(
            f"Official H3 node {getattr(node_cls, '__name__', node_cls)!r} "
            "does not expose a callable execute() method."
        )
    try:
        parameters = inspect.signature(execute).parameters
    except Exception as exc:
        raise RuntimeError(
            f"Cannot inspect the current {node_cls.__name__}.execute API: {exc}"
        ) from exc

    accepts_kwargs = any(
        item.kind is inspect.Parameter.VAR_KEYWORD
        for item in parameters.values()
    )
    missing = [name for name in required if name not in parameters and not accepts_kwargs]
    missing_values = [name for name in required if name not in inputs or inputs[name] is None]
    if missing or missing_values:
        details = []
        if missing:
            details.append("API no longer exposes: " + ", ".join(missing))
        if missing_values:
            details.append("required values are missing: " + ", ".join(missing_values))
        raise RuntimeError(
            f"ComfyUI changed {node_cls.__name__}.execute; "
            + "; ".join(details)
            + ". No compatibility shim was guessed."
        )

    defaults = dict(optional_defaults or {})
    unsupported = []
    for name, value in inputs.items():
        if name in parameters or accepts_kwargs or value is None:
            continue
        if isinstance(value, (dict, list, tuple, set)) and not value:
            continue
        if name in defaults and value == defaults[name]:
            continue
        unsupported.append(name)
    if unsupported:
        raise RuntimeError(
            f"ComfyUI {node_cls.__name__}.execute no longer accepts populated "
            f"H3 inputs: {', '.join(unsupported)}. Refusing to drop those assets."
        )

    positional = []
    keyword = {}
    positional_only = [
        (name, parameter)
        for name, parameter in parameters.items()
        if parameter.kind is inspect.Parameter.POSITIONAL_ONLY
    ]
    last_positional_input = max(
        (index for index, (name, _) in enumerate(positional_only) if name in inputs),
        default=-1,
    )
    for index, (name, parameter) in enumerate(positional_only):
        if name in inputs:
            positional.append(inputs[name])
        elif index <= last_positional_input:
            if parameter.default is inspect.Parameter.empty:
                raise RuntimeError(
                    f"Cannot adapt {node_cls.__name__}.execute: positional-only "
                    f"input {name!r} is required before a later supplied input."
                )
            positional.append(parameter.default)

    for name, parameter in parameters.items():
        if name not in inputs:
            continue
        if parameter.kind in (
            inspect.Parameter.POSITIONAL_OR_KEYWORD,
            inspect.Parameter.KEYWORD_ONLY,
        ):
            keyword[name] = inputs[name]

    if accepts_kwargs:
        for name, value in inputs.items():
            if name not in parameters and name not in defaults:
                keyword[name] = value
    return execute(*positional, **keyword)


def append_h3_image_guides(positive, latent, *, vae, anchors, context_span: int, target_len: int):
    """Apply Mixed R2V hard boundary frames using ComfyUI's native H3 Add Guide."""
    if not anchors:
        return positive, latent
    try:
        from comfy_extras.nodes_minimax_h3 import MiniMaxH3AddGuide
    except ImportError as exc:
        raise RuntimeError(
            "Mixed R2V frame binding requires the official MiniMaxH3AddGuide node "
            "available in the installed ComfyUI build."
        ) from exc
    current_positive, current_latent = positive, latent
    frame_indices = {
        "first": max(0, int(context_span)),
        "last": max(0, int(context_span) + max(1, int(target_len)) - 1),
    }
    for edge in ("first", "last"):
        item = anchors.get(edge)
        if not isinstance(item, dict):
            continue
        image = item.get("tensor")
        if not isinstance(image, torch.Tensor) or image.ndim != 4 or int(image.shape[0]) != 1:
            raise ValueError(f"Mixed R2V {edge} anchor must be one IMAGE frame [1,H,W,C].")
        result = _call_official_h3_node(
            MiniMaxH3AddGuide,
            {
                "positive": current_positive,
                "latent": current_latent,
                "frame_idx": frame_indices[edge],
                "vae": vae,
                "image": image,
            },
            required=("positive", "latent", "frame_idx", "vae", "image"),
        )
        result_args = result.args if hasattr(result, "args") else result
        if not isinstance(result_args, (tuple, list)) or not result_args:
            raise RuntimeError("Official MiniMaxH3AddGuide returned an unexpected output.")
        current_positive = result_args[0]
    return current_positive, current_latent


def _shared_optional_inputs() -> dict:
    return {
        "first_frame": (
            "IMAGE",
            {"tooltip": "Optional first keyframe (i2v / fl2v)."},
        ),
        "last_frame": (
            "IMAGE",
            {"tooltip": "Optional last keyframe (fl2v)."},
        ),
        **{
            f"{REF_IMAGE_KEY_PREFIX}{index}": (
                "IMAGE",
                {
                    "tooltip": (
                        f"Reference image for <Picture {index + 1}> in prompt (r2v). "
                        "Native aspect; H3 ref_image_size applies at encode time."
                    ),
                },
            )
            for index in range(MAX_REFERENCE_IMAGES)
        },
        "ref_image_size": (
            ["match", "max"],
            {
                "default": "match",
                "tooltip": "Reference image sizing for MiniMaxH3ReferenceToVideo.",
            },
        ),
    }


def _load_minimax_nodes():
    try:
        from comfy_extras.nodes_minimax_h3 import (
            MiniMaxH3ImageToVideo,
            MiniMaxH3ReferenceToVideo,
        )
    except ImportError as exc:
        raise RuntimeError(
            "MiniMaxH3MotionDirector requires ComfyUI official MiniMax H3 nodes "
            "(comfy_extras.nodes_minimax_h3). This ComfyUI build does not expose the required native H3 nodes."
        ) from exc
    return MiniMaxH3ImageToVideo, MiniMaxH3ReferenceToVideo


def _unpack_positive_latent(out):
    args = None
    if hasattr(out, "args"):
        args = out.args
    elif isinstance(out, (tuple, list)):
        args = out
    if args and len(args) >= 2:
        return args[0], args[1]
    raise RuntimeError(f"MiniMax H3 conditioning returned unexpected output: {type(out)!r}")


def _reference_images_dict_from_kwargs(kwargs: dict) -> dict | None:
    nested = kwargs.get("ref_images")
    if isinstance(nested, dict) and nested:
        out = {k: v for k, v in nested.items() if v is not None}
        return out or None

    refs = flatten_reference_kwargs(kwargs)
    out: dict[str, object] = {}
    for key, value in refs.items():
        if value is None:
            continue
        idx = key.removeprefix(REF_IMAGE_KEY_PREFIX)
        out[f"ref_image_{idx}"] = value
    return out or None


def _reference_videos_dict(ref_videos: dict | None) -> dict | None:
    if not ref_videos:
        return None
    out = {k: v for k, v in ref_videos.items() if v is not None}
    return out or None


def _task_hint(task_key: str, ref_images, ref_videos) -> str:
    ref_image_count = len(ref_images or {})
    ref_video_count = len(ref_videos or {})
    mode = infer_task(ref_image_count, ref_video_count)
    hint = f"{task_key or mode.value} — {TASK_DESCRIPTIONS[mode]} (MiniMax H3)"
    if ref_image_count or ref_video_count:
        hint += f" (~{ref_image_count} ref image(s), {ref_video_count} ref video(s))"
    return hint


def run_minimax_conditioning(
    *,
    clip,
    vae,
    audio_vae,
    prompt: str,
    width: int,
    height: int,
    length: int,
    task_key: str,
    first_frame=None,
    last_frame=None,
    ref_images=None,
    ref_videos=None,
    ref_video_audios=None,
    ref_audios=None,
    ref_image_size: str = "match",
    **kwargs,
):
    """Build positive conditioning + AV latent via official MiniMax H3 nodes."""
    ref_images = ref_images or _reference_images_dict_from_kwargs(kwargs)
    ref_videos = _reference_videos_dict(ref_videos)
    for name, frames in (ref_videos or {}).items():
        preflight_h3_visual_conditioning(
            frames,
            task_key=task_key,
            path=f"reference_video:{name}",
        )

    MiniMaxH3ImageToVideo, MiniMaxH3ReferenceToVideo = _load_minimax_nodes()

    use_reference = (
        task_key in {"r2v", "v2v", "rv2v"}
        or ref_images
        or ref_videos
        or ref_audios
        or ref_video_audios
    )

    if use_reference:
        if audio_vae is None:
            raise ValueError("MiniMax H3 r2v/v2v/rv2v / reference conditioning requires audio_vae.")
        out = _call_official_h3_node(
            MiniMaxH3ReferenceToVideo,
            {
                "clip": clip,
                "prompt": prompt,
                "width": width,
                "height": height,
                "length": length,
                "ref_image_size": ref_image_size,
                "vae": vae,
                "audio_vae": audio_vae,
                "ref_images": ref_images,
                "ref_videos": ref_videos,
                "ref_video_audios": ref_video_audios,
                "ref_audios": ref_audios,
            },
            required=("clip", "prompt", "width", "height", "length", "vae", "audio_vae"),
            optional_defaults={"ref_image_size": "match"},
        )
    else:
        out = _call_official_h3_node(
            MiniMaxH3ImageToVideo,
            {
                "clip": clip,
                "vae": vae,
                "prompt": prompt,
                "width": width,
                "height": height,
                "length": length,
                "first_frame": first_frame,
                "last_frame": last_frame,
            },
            required=("clip", "vae", "prompt", "width", "height", "length"),
        )

    positive, latent = _unpack_positive_latent(out)
    hint = _task_hint(task_key, ref_images, ref_videos)
    return positive, [], latent, hint


class MiniMaxH3MotionDirectorConditioning:
    """Thin wrapper around official MiniMax H3 conditioning (positive + latent)."""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "clip": ("CLIP",),
                "vae": ("VAE",),
                "prompt": ("STRING", {"multiline": True, "default": ""}),
                "width": ("INT", {"default": 864, "min": 32, "max": 8192, "step": 32}),
                "height": ("INT", {"default": 480, "min": 32, "max": 8192, "step": 32}),
                "length": ("INT", {"default": 124, "min": 5, "max": 3600, "step": 17}),
            },
            "optional": {
                "audio_vae": ("VAE", {"tooltip": "Required for r2v / v2v / rv2v / reference video+audio."}),
                **_shared_optional_inputs(),
            },
        }

    RETURN_TYPES = ("CONDITIONING", "LATENT")
    RETURN_NAMES = ("positive", "latent")
    FUNCTION = "apply"
    CATEGORY = "MiniMaxH3"

    def apply(self, clip, vae, prompt, width, height, length, audio_vae=None, **kwargs):
        positive, _, latent, _ = run_minimax_conditioning(
            clip=clip,
            vae=vae,
            audio_vae=audio_vae,
            prompt=prompt,
            width=width,
            height=height,
            length=length,
            task_key="r2v" if kwargs.get("ref_images") or any(
                k.startswith(REF_IMAGE_KEY_PREFIX) for k in kwargs
            ) else "t2v",
            **kwargs,
        )
        return positive, latent


class MiniMaxH3MotionDirectorPlannerConditioning:
    """Official MiniMax H3 conditioning plus task_mode string for planning UIs."""

    @classmethod
    def INPUT_TYPES(cls):
        base = MiniMaxH3MotionDirectorConditioning.INPUT_TYPES()
        return base

    RETURN_TYPES = ("CONDITIONING", "LATENT", "STRING")
    RETURN_NAMES = ("positive", "latent", "task_mode")
    FUNCTION = "apply"
    CATEGORY = "MiniMaxH3"

    def apply(self, clip, vae, prompt, width, height, length, audio_vae=None, **kwargs):
        positive, _, latent, hint = run_minimax_conditioning(
            clip=clip,
            vae=vae,
            audio_vae=audio_vae,
            prompt=prompt,
            width=width,
            height=height,
            length=length,
            task_key="r2v" if kwargs.get("ref_images") or any(
                k.startswith(REF_IMAGE_KEY_PREFIX) for k in kwargs
            ) else "t2v",
            **kwargs,
        )
        return positive, latent, hint
