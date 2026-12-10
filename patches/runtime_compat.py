"""Runtime capability inspection and idempotent monkey-patch helpers.

The helpers deliberately fail closed: unknown third-party wrappers or unfamiliar
ComfyUI APIs are reported instead of being wrapped speculatively.
"""
from __future__ import annotations

import functools
import inspect
import os
from typing import Any, Callable

PATCH_MARKER_ATTR = "__motion_director_runtime_patch__"


def _raw_callable(value: Any) -> Any:
    if isinstance(value, (staticmethod, classmethod)):
        return value.__func__
    return value


def patch_chain(value: Any):
    """Yield a callable and its __wrapped__ chain without looping."""
    current = _raw_callable(value)
    seen: set[int] = set()
    while callable(current) and id(current) not in seen:
        seen.add(id(current))
        yield current
        current = getattr(current, "__wrapped__", None)


def find_patch(value: Any, patch_id: str):
    """Return (callable, marker) when this patch already exists in the chain."""
    for candidate in patch_chain(value):
        marker = getattr(candidate, PATCH_MARKER_ATTR, None)
        if isinstance(marker, dict) and marker.get("id") == patch_id:
            return candidate, marker
    return None, None


def _module_file_matches(func: Any, expected_module: str | None) -> bool:
    if not expected_module:
        return True
    module = getattr(func, "__module__", "") or ""
    if module != expected_module:
        return False
    code = getattr(func, "__code__", None)
    if code is None:
        return False
    filename = os.path.normcase(os.path.normpath(code.co_filename))
    expected_tail = os.path.normcase(os.path.join(*expected_module.split(".")) + ".py")
    return filename.endswith(expected_tail)


def install_idempotent_wrapper(
    owner: Any,
    attribute: str,
    *,
    patch_id: str,
    version: int,
    wrapper_factory: Callable[[Callable[..., Any]], Callable[..., Any]],
    expected_module: str | None = None,
    metadata: dict | None = None,
) -> tuple[str, str | None, dict | None]:
    """Install one wrapper, recognizing reloads and cooperative wrapper chains.

    Returns (status, reason, marker). Status is one of installed, already,
    wrapped, conflict, or missing. A wrapper chain containing this patch is
    never wrapped a second time.
    """
    try:
        current = inspect.getattr_static(owner, attribute)
    except AttributeError:
        return "missing", f"{owner!r}.{attribute} was not found", None

    existing, marker = find_patch(current, patch_id)
    if marker is not None:
        status = "already" if _raw_callable(current) is existing else "wrapped"
        return status, None, marker

    raw = _raw_callable(current)
    if not callable(raw):
        return "conflict", f"{attribute} is not callable", None
    if not _module_file_matches(raw, expected_module):
        actual = getattr(raw, "__module__", type(raw).__name__)
        return (
            "conflict",
            f"{attribute} is owned by {actual}, not the expected "
            f"{expected_module or 'ComfyUI implementation'}; refusing to stack a patch",
            None,
        )

    try:
        wrapper = wrapper_factory(raw)
    except Exception as exc:
        return "conflict", f"could not construct {attribute} wrapper: {exc}", None
    if not callable(wrapper):
        return "conflict", f"wrapper factory for {attribute} returned a non-callable", None

    marker = {
        "id": patch_id,
        "version": int(version),
        "metadata": dict(metadata or {}),
    }
    setattr(wrapper, PATCH_MARKER_ATTR, marker)
    if not hasattr(wrapper, "__wrapped__"):
        wrapper.__wrapped__ = raw
    setattr(owner, attribute, wrapper)
    return "installed", None, marker


def signature_parameters(func: Any) -> dict[str, inspect.Parameter]:
    """Read a callable signature, rejecting opaque/uninspectable callables."""
    return dict(inspect.signature(func).parameters)


def has_var_keyword(parameters: dict[str, inspect.Parameter]) -> bool:
    return any(p.kind is inspect.Parameter.VAR_KEYWORD for p in parameters.values())
