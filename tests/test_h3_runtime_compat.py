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


if __name__ == "__main__":
    unittest.main()
