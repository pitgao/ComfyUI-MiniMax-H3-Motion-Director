# Portions derived from ComfyUI-H3-Motion-Context
# Copyright (C) 2026 NikoDemon80 and contributors
# Modified for MiniMax H3 Motion Director, 2026-12-10
# Licensed under GNU GPL v3.0. See LICENSE and NOTICE.

"""Keep MiniMax H3 guide/reference payload rows aligned across ComfyUI APIs.

Prefer ComfyUI's native implementation when its behavior passes a runtime
probe. Install a compatibility wrapper only for a recognized legacy API.
Wrappers carry a stable marker so module reloads and cooperative third-party
wrappers cannot cause repeated patch stacking.
"""

from __future__ import annotations

import ast
import functools
import inspect
import logging
import textwrap

import comfy.model_base as model_base

from .runtime_compat import (
    PATCH_MARKER_ATTR,
    find_patch,
    has_var_keyword,
    install_idempotent_wrapper,
    signature_parameters,
)

_LOG = logging.getLogger("h3_motion_context")
_PATCH_ID = "motion-director.h3-payload"
_PATCH_VERSION = 2
_applied = False
_failure_reason = None
_mode = "uninitialized"


def merge_payload_latents(payload, keyframes, refs, frame_count=None):
    """Keep conditioning payload order identical to PackedLayout."""
    if not isinstance(payload, dict):
        raise TypeError("MiniMax H3 payload must be a dictionary")

    keyframes = keyframes or []
    refs = refs or []
    kf_video = [kf["latent"] for kf in keyframes if kf.get("latent") is not None]
    ref_video = [ref["latent"] for ref in refs if ref.get("latent") is not None]
    kf_audio = [kf["audio_latent"] for kf in keyframes if kf.get("audio_latent") is not None]
    ref_audio = [ref["audio_latent"] for ref in refs if ref.get("audio_latent") is not None]

    payload["cond_video_latents"] = kf_video + ref_video
    payload["cond_audio_latents"] = kf_audio + ref_audio
    if frame_count is not None:
        payload["frame_count"] = frame_count
    return payload


def _same_objects(left, right):
    return (
        isinstance(left, (list, tuple))
        and len(left) == len(right)
        and all(a is b for a, b in zip(left, right))
    )


def _native_latent_merge_works(cls):
    """Behaviorally verify the official helper's keyframe-before-ref ordering."""
    helper = getattr(cls, "_cond_latents", None)
    if not callable(helper):
        return False, "MiniMaxH3._cond_latents is missing"

    kfv, rfv, kfa, rfa = object(), object(), object(), object()
    try:
        result = helper(
            [{"latent": kfv, "audio_latent": kfa}],
            [{"latent": rfv, "audio_latent": rfa}],
        )
    except Exception as exc:
        return False, f"native _cond_latents probe raised {type(exc).__name__}: {exc}"

    if not isinstance(result, dict):
        return False, "native _cond_latents did not return a dictionary"
    if not _same_objects(result.get("cond_video_latents"), [kfv, rfv]):
        return False, "native video payload order/merge probe failed"
    if not _same_objects(result.get("cond_audio_latents"), [kfa, rfa]):
        return False, "native audio payload order/merge probe failed"
    return True, None


def _extra_conds_calls_native_merge(method):
    """AST-check that extra_conds puts _cond_latents(keyframes, refs) in payload."""
    try:
        source = textwrap.dedent(inspect.getsource(method))
        tree = ast.parse(source)
    except Exception as exc:
        return False, f"could not inspect MiniMaxH3.extra_conds: {exc}"

    class Visitor(ast.NodeVisitor):
        found = False

        def visit_Call(self, node):
            if (
                isinstance(node.func, ast.Attribute)
                and node.func.attr == "update"
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "payload"
            ):
                for child in ast.walk(node):
                    if (
                        isinstance(child, ast.Call)
                        and isinstance(child.func, ast.Attribute)
                        and child.func.attr == "_cond_latents"
                        and len(child.args) >= 2
                        and isinstance(child.args[0], ast.Name)
                        and child.args[0].id == "keyframes"
                        and isinstance(child.args[1], ast.Name)
                        and child.args[1].id == "refs"
                    ):
                        self.found = True
            self.generic_visit(node)

    visitor = Visitor()
    visitor.visit(tree)
    return visitor.found, None if visitor.found else (
        "extra_conds does not structurally merge _cond_latents(keyframes, refs) into payload"
    )


def _legacy_api_is_supported(cls, method):
    try:
        params = signature_parameters(method)
        if not has_var_keyword(params):
            return False, "MiniMaxH3.extra_conds no longer accepts **kwargs"
        source = textwrap.dedent(inspect.getsource(method))
        tree = ast.parse(source)
    except Exception as exc:
        return False, f"could not inspect legacy MiniMaxH3.extra_conds: {exc}"

    required = ("minimax_keyframes", "minimax_refs", "minimax_payload")
    missing = [name for name in required if name not in source]
    if missing:
        return False, "unrecognized legacy extra_conds fields: " + ", ".join(missing)

    builds_payload_dict = False
    stores_payload_output = False
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            if isinstance(node.value, ast.Dict) and any(
                isinstance(target, ast.Name) and target.id == "payload"
                for target in node.targets
            ):
                builds_payload_dict = True
            for target in node.targets:
                if (
                    isinstance(target, ast.Subscript)
                    and isinstance(target.value, ast.Name)
                    and target.value.id == "out"
                    and isinstance(target.slice, ast.Constant)
                    and target.slice.value == "minimax_payload"
                ):
                    stores_payload_output = True

    if not builds_payload_dict or not stores_payload_output:
        return False, (
            "legacy extra_conds no longer exposes the recognized "
            "payload-dictionary output shape"
        )
    return True, None


def _make_legacy_wrapper(original):
    @functools.wraps(original)
    def patched_extra_conds(self, **kwargs):
        out = original(self, **kwargs)
        keyframes = kwargs.get("minimax_keyframes")
        refs = kwargs.get("minimax_refs")
        if not keyframes or not refs:
            return out

        cond = out.get("minimax_payload") if isinstance(out, dict) else None
        payload = getattr(cond, "cond", None) if cond is not None else None
        if payload is None and isinstance(cond, dict):
            payload = cond
        if not isinstance(payload, dict):
            raise RuntimeError(
                "Motion Director H3 payload compatibility: ComfyUI returned an "
                "unrecognized minimax_payload while keyframes and references "
                "coexist. Sampling was stopped to avoid misaligned conditioning."
            )

        expected_video = [
            item["latent"]
            for item in keyframes
            if item.get("latent") is not None
        ] + [
            item["latent"]
            for item in refs
            if item.get("latent") is not None
        ]
        expected_audio = [
            item["audio_latent"]
            for item in keyframes
            if item.get("audio_latent") is not None
        ] + [
            item["audio_latent"]
            for item in refs
            if item.get("audio_latent") is not None
        ]
        if not _same_objects(payload.get("cond_video_latents"), expected_video) or not _same_objects(
            payload.get("cond_audio_latents"), expected_audio
        ):
            merge_payload_latents(
                payload,
                keyframes,
                refs,
                frame_count=kwargs.get("minimax_frame_count"),
            )
        return out

    return patched_extra_conds


def apply_patch():
    global _applied, _failure_reason, _mode
    if _applied:
        return True

    cls = getattr(model_base, "MiniMaxH3", None)
    if cls is None:
        _failure_reason = "comfy.model_base.MiniMaxH3 was not found"
        _mode = "unsupported"
        return False

    try:
        current = inspect.getattr_static(cls, "extra_conds")
    except AttributeError:
        _failure_reason = "MiniMaxH3.extra_conds was not found"
        _mode = "unsupported"
        return False

    existing, marker = find_patch(current, _PATCH_ID)
    if marker is not None:
        _applied = True
        _mode = marker.get("metadata", {}).get("mode", "patched")
        _failure_reason = None
        _LOG.info(
            "h3_motion_context: H3 payload compatibility already installed "
            "(%s; wrapper chain recognized)",
            _mode,
        )
        return True

    method = getattr(cls, "extra_conds", None)
    try:
        params = signature_parameters(method)
        if not has_var_keyword(params):
            raise RuntimeError("MiniMaxH3.extra_conds no longer accepts **kwargs")
        native_ok, native_reason = _native_latent_merge_works(cls)
        if native_ok:
            structural_ok, structural_reason = _extra_conds_calls_native_merge(method)
            if structural_ok:
                _applied = True
                _mode = "native"
                _failure_reason = None
                _LOG.info(
                    "h3_motion_context: native H3 keyframe/reference payload merge "
                    "verified; no monkey patch installed"
                )
                return True
            native_reason = structural_reason or native_reason

        legacy_ok, legacy_reason = _legacy_api_is_supported(cls, method)
        if not legacy_ok:
            raise RuntimeError(
                native_reason or "native H3 merge was not verified"
            )
        status, reason, installed_marker = install_idempotent_wrapper(
            cls,
            "extra_conds",
            patch_id=_PATCH_ID,
            version=_PATCH_VERSION,
            wrapper_factory=_make_legacy_wrapper,
            expected_module="comfy.model_base",
            metadata={"mode": "legacy-wrapper"},
        )
        if status in ("installed", "already", "wrapped"):
            _applied = True
            _mode = "legacy-wrapper"
            _failure_reason = None
            _LOG.info(
                "h3_motion_context: legacy H3 payload compatibility active (%s)",
                status,
            )
            return True
        raise RuntimeError(reason or legacy_reason or f"wrapper install status: {status}")
    except Exception as exc:
        _failure_reason = str(exc)
        _mode = "unsupported"
        _LOG.warning(
            "h3_motion_context: payload compatibility could not be verified; "
            "no patch installed (%s)",
            exc,
        )
        return False


def is_applied():
    return _applied


def failure_reason():
    return _failure_reason


def patch_mode():
    return _mode
