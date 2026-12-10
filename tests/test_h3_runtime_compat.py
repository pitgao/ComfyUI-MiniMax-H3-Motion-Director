from functools import wraps
from pathlib import Path
from types import ModuleType
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = "motion_director_test_package"
package = sys.modules.get(PACKAGE)
if package is None:
    package = ModuleType(PACKAGE)
    package.__path__ = [str(ROOT)]
    sys.modules[PACKAGE] = package
patches_name = f"{PACKAGE}.patches"
if patches_name not in sys.modules:
    patches = ModuleType(patches_name)
    patches.__path__ = [str(ROOT / "patches")]
    sys.modules[patches_name] = patches

from motion_director_test_package.patches.runtime_compat import (
    PATCH_MARKER_ATTR,
    find_patch,
    install_idempotent_wrapper,
)


# h3_payload only needs comfy.model_base at import time. Supply a minimal
# stand-in when this contract suite runs outside a ComfyUI checkout.
if "comfy.model_base" not in sys.modules:
    comfy_module = sys.modules.get("comfy")
    if comfy_module is None:
        comfy_module = ModuleType("comfy")
        sys.modules["comfy"] = comfy_module
    model_base_module = ModuleType("comfy.model_base")
    model_base_module.MiniMaxH3 = object
    comfy_module.model_base = model_base_module
    sys.modules["comfy.model_base"] = model_base_module

from motion_director_test_package.patches import h3_payload

class RuntimeCompatContractTests(unittest.TestCase):
    def test_install_is_idempotent_across_repeated_calls(self):
        class Target:
            calls = 0

            def method(self, value):
                self.calls += 1
                return value + 1

        def factory(original):
            def wrapped(self, value):
                return original(self, value) * 2
            return wrapped

        status, reason, marker = install_idempotent_wrapper(
            Target,
            "method",
            patch_id="test.patch",
            version=1,
            wrapper_factory=factory,
        )
        self.assertEqual(status, "installed")
        self.assertIsNone(reason)
        first_wrapper = Target.method

        status, reason, second_marker = install_idempotent_wrapper(
            Target,
            "method",
            patch_id="test.patch",
            version=1,
            wrapper_factory=factory,
        )
        self.assertEqual(status, "already")
        self.assertIs(Target.method, first_wrapper)
        self.assertEqual(marker, second_marker)

        target = Target()
        self.assertEqual(target.method(3), 8)
        self.assertEqual(target.calls, 1)

    def test_recognizes_patch_inside_cooperative_wrapper_chain(self):
        class Target:
            def method(self, value):
                return value + 1

        def factory(original):
            @wraps(original)
            def wrapped(self, value):
                return original(self, value) * 2
            return wrapped

        status, _, _ = install_idempotent_wrapper(
            Target,
            "method",
            patch_id="test.patch.chain",
            version=1,
            wrapper_factory=factory,
        )
        self.assertEqual(status, "installed")
        inner = Target.method

        @wraps(inner)
        def third_party(self, value):
            return inner(self, value) + 10

        Target.method = third_party
        found, marker = find_patch(Target.method, "test.patch.chain")
        self.assertIs(found, Target.method)
        self.assertEqual(marker["version"], 1)

        status, _, _ = install_idempotent_wrapper(
            Target,
            "method",
            patch_id="test.patch.chain",
            version=1,
            wrapper_factory=factory,
        )
        self.assertEqual(status, "already")
        self.assertIs(Target.method, third_party)
        self.assertEqual(Target().method(1), 14)

    def test_marker_is_stable_metadata_not_a_module_global_flag(self):
        class Target:
            def method(self):
                return "ok"

        status, _, _ = install_idempotent_wrapper(
            Target,
            "method",
            patch_id="test.patch.metadata",
            version=7,
            wrapper_factory=lambda original: (lambda *args, **kwargs: original(*args, **kwargs)),
            metadata={"capability": "native"},
        )
        self.assertEqual(status, "installed")
        marker = getattr(Target.method, PATCH_MARKER_ATTR)
        self.assertEqual(marker["id"], "test.patch.metadata")
        self.assertEqual(marker["version"], 7)
        self.assertEqual(marker["metadata"]["capability"], "native")


    def test_payload_merge_preserves_keyframe_then_reference_order(self):
        kfv, rfv, kfa, rfa = object(), object(), object(), object()
        payload = h3_payload.merge_payload_latents(
            {},
            [{"latent": kfv, "audio_latent": kfa}, {"latent": None}],
            [{"latent": rfv, "audio_latent": rfa}],
            frame_count=124,
        )
        self.assertEqual(payload["cond_video_latents"], [kfv, rfv])
        self.assertEqual(payload["cond_audio_latents"], [kfa, rfa])
        self.assertEqual(payload["frame_count"], 124)

    def test_native_payload_probe_checks_video_and_audio_order(self):
        class NativeH3:
            @staticmethod
            def _cond_latents(keyframes, refs):
                keyframes = keyframes or []
                refs = refs or []
                return {
                    "cond_video_latents": [
                        item["latent"] for item in keyframes if item.get("latent") is not None
                    ] + [
                        item["latent"] for item in refs if item.get("latent") is not None
                    ],
                    "cond_audio_latents": [
                        item["audio_latent"] for item in keyframes if item.get("audio_latent") is not None
                    ] + [
                        item["audio_latent"] for item in refs if item.get("audio_latent") is not None
                    ],
                }

            def extra_conds(self, **kwargs):
                payload = {}
                keyframes = kwargs.get("minimax_keyframes")
                refs = kwargs.get("minimax_refs")
                payload.update(self._cond_latents(keyframes, refs))
                out = {}
                out["minimax_payload"] = payload
                return out

        ok, reason = h3_payload._native_latent_merge_works(NativeH3)
        self.assertTrue(ok, reason)
        ok, reason = h3_payload._extra_conds_calls_native_merge(NativeH3.extra_conds)
        self.assertTrue(ok, reason)

    def test_native_payload_probe_rejects_reversed_order(self):
        class BrokenH3:
            @staticmethod
            def _cond_latents(keyframes, refs):
                return {
                    "cond_video_latents": [refs[0]["latent"], keyframes[0]["latent"]],
                    "cond_audio_latents": [refs[0]["audio_latent"], keyframes[0]["audio_latent"]],
                }

        ok, reason = h3_payload._native_latent_merge_works(BrokenH3)
        self.assertFalse(ok)
        self.assertIn("order/merge", reason)

    def test_legacy_payload_wrapper_repairs_combined_reference_payload(self):
        class PayloadBox:
            def __init__(self, cond):
                self.cond = cond

        class LegacyH3:
            def extra_conds(self, **kwargs):
                payload = {"unrelated": "preserved"}
                keyframes = kwargs.get("minimax_keyframes")
                refs = kwargs.get("minimax_refs")
                out = {}
                out["minimax_payload"] = PayloadBox(payload)
                return out

        supported, reason = h3_payload._legacy_api_is_supported(
            LegacyH3, LegacyH3.extra_conds
        )
        self.assertTrue(supported, reason)

        kfv, rfv, kfa, rfa = object(), object(), object(), object()
        wrapped = h3_payload._make_legacy_wrapper(LegacyH3.extra_conds)
        out = wrapped(
            LegacyH3(),
            {
                "minimax_keyframes": [{"latent": kfv, "audio_latent": kfa}],
                "minimax_refs": [{"latent": rfv, "audio_latent": rfa}],
                "minimax_frame_count": 124,
            },
        )
        payload = out["minimax_payload"].cond
        self.assertEqual(payload["cond_video_latents"], [kfv, rfv])
        self.assertEqual(payload["cond_audio_latents"], [kfa, rfa])
        self.assertEqual(payload["frame_count"], 124)
        self.assertEqual(payload["unrelated"], "preserved")

    def test_legacy_probe_rejects_unknown_payload_shape(self):
        class UnknownH3:
            def extra_conds(self, **kwargs):
                return {}

        supported, reason = h3_payload._legacy_api_is_supported(
            UnknownH3, UnknownH3.extra_conds
        )
        self.assertFalse(supported)
        self.assertIn("unrecognized legacy", reason)

if __name__ == "__main__":
    unittest.main()
