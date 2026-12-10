from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType, SimpleNamespace
import sys
import unittest

# Load the custom-node package under a stable import name without executing its
# ComfyUI-facing root __init__.py; these contract tests run outside ComfyUI.
ROOT = Path(__file__).resolve().parents[1]
PACKAGE = "motion_director_test_package"
package = ModuleType(PACKAGE)
package.__path__ = [str(ROOT)]
sys.modules.setdefault(PACKAGE, package)
for child in ("director", "lib"):
    module_name = f"{PACKAGE}.{child}"
    if module_name not in sys.modules:
        module = ModuleType(module_name)
        module.__path__ = [str(ROOT / child)]
        sys.modules[module_name] = module

from motion_director_test_package.director.anchor_ladder import (
    AnchorItem,
    anchor_item_fingerprint,
    parse_anchor_config,
    read_sidecar,
    snap_h3_length,
    write_sidecar,
)
from motion_director_test_package.director.context_links import resolve_reground_context_source
from motion_director_test_package.director.mixed_schema import collect_dependency_indices, expand_run_selection
from motion_director_test_package.director.mixed_schema import paired_video_audio_items


class MixedR2VAnchorContractTests(unittest.TestCase):
    def test_mixed_video_paired_audio_maps_to_official_slot_schema(self):
        rows = paired_video_audio_items([
            {"index": 0, "assetId": "video-a", "pairedAudioFile": "music/voice.wav",
             "pairedAudioAssetId": "audio-a", "pairedAudioSubfolder": "music"},
            {"index": 1, "assetId": "video-b", "videoFile": "clip.mp4"},
            {"slot": 2, "id": "video-c", "paired_audio_file": "ambient.wav"},
        ])
        self.assertEqual([row["index"] for row in rows], [0, 2])
        self.assertEqual(rows[0]["audioFile"], "music/voice.wav")
        self.assertEqual(rows[0]["assetId"], "audio-a")
        self.assertEqual(rows[0]["subfolder"], "music")
        self.assertEqual(rows[1]["audioFile"], "ambient.wav")
        self.assertEqual(rows[1]["assetId"], "paired-video-audio-video-c")

    def _segments(self):
        return [
            {
                "id": "root",
                "mode": "t2v",
                "prompt": "Establish the canonical character and scene.",
                "inputs": {},
                "continuity": {"visual": False, "audio": False},
            },
            {
                "id": "middle",
                "mode": "r2v",
                "prompt": "The character walks through the hall.",
                "inputs": {},
                "continuity": {"visual": True, "audio": False},
            },
            {
                "id": "reground",
                "mode": "r2v",
                "prompt": "The character turns toward the camera.",
                "inputs": {},
                "continuity": {"visual": True, "audio": False},
                "reground": True,
            },
        ]

    def test_reground_uses_chain_root_only_when_visual_context_is_active(self):
        self.assertEqual(
            resolve_reground_context_source(
                timeline_slot=2,
                reground=True,
                context_pipeline_active=True,
                apply_visual_context=True,
            ),
            (0, True),
        )
        self.assertEqual(
            resolve_reground_context_source(
                timeline_slot=2,
                reground=True,
                context_pipeline_active=True,
                apply_visual_context=False,
            ),
            (1, False),
        )
        self.assertEqual(
            resolve_reground_context_source(
                timeline_slot=2,
                reground=False,
                context_pipeline_active=True,
                apply_visual_context=True,
            ),
            (1, False),
        )

    def test_selective_run_includes_previous_and_chain_root_for_reground(self):
        segments = self._segments()
        self.assertEqual(collect_dependency_indices(segments, 2), (0, 1))
        self.assertEqual(expand_run_selection(segments, [2]), (0, 1, 2))

    def test_selective_run_does_not_add_chain_root_without_reground(self):
        segments = self._segments()
        segments[2]["reground"] = False
        segments[1]["continuity"] = {"visual": False, "audio": False}
        self.assertEqual(collect_dependency_indices(segments, 2), (1,))
        self.assertEqual(expand_run_selection(segments, [2]), (1, 2))

    def test_anchor_plan_creates_one_pose_per_boundary_and_snaps_h3_length(self):
        segments = [
            SimpleNamespace(prompt="Opening shot.", anchor_prompt="", anchor_in=None, anchor_out=None),
            SimpleNamespace(prompt="Closing shot.", anchor_prompt="Settled final pose.", anchor_in=None, anchor_out=None),
        ]
        plan = parse_anchor_config(
            {
                "anchors": {
                    "mode": "soft",
                    "chunkFrames": 20,
                    "seedBase": 900,
                    "beats": ["Opening pose", "Transition pose", "Final pose"],
                    "boundaries": [0, 2],
                }
            },
            segments,
        )
        self.assertIsNotNone(plan)
        self.assertTrue(plan.enabled)
        self.assertEqual(plan.chunk_frames, 22)
        self.assertEqual(len(plan.items), 3)
        self.assertEqual(plan.selected_indices, (0, 2))
        self.assertEqual([item.seed for item in plan.items], [900, 901, 902])
        self.assertEqual(snap_h3_length(20), 22)

    def test_anchor_sidecar_keeps_review_status_and_render_fingerprint(self):
        with TemporaryDirectory() as temp_dir:
            image_path = Path(temp_dir) / "A00_S900.png"
            image_path.write_bytes(b"placeholder-png")
            item = AnchorItem(
                index=0,
                seed=900,
                beat="Opening pose",
                chunk_frames=22,
                fingerprint="sha256-test-fingerprint",
            )
            write_sidecar(image_path, item, status="approved")
            sidecar = read_sidecar(image_path)
            self.assertEqual(sidecar.get("status"), "approved")
            self.assertEqual(sidecar.get("fingerprint"), "sha256-test-fingerprint")
            self.assertEqual(sidecar.get("index"), 0)

    def test_anchor_fingerprint_changes_when_boundary_prompt_changes(self):
        segments = [
            SimpleNamespace(
                index=0,
                timeline_index=0,
                task_key="r2v",
                prompt="The character enters.",
                anchor_prompt="",
                refs=[],
                ref_videos=[],
            )
        ]
        plan = SimpleNamespace(
            segments=segments,
            anchors=None,
            global_prompt="Anime cinematic style.",
            width=832,
            height=480,
            frame_rate=24.0,
        )
        anchor_plan = parse_anchor_config(
            {"anchors": {"mode": "soft", "beats": ["A clear opening pose", "A calm closing pose"]}},
            segments,
        )
        plan.anchors = anchor_plan
        item = anchor_plan.items[0]
        before = anchor_item_fingerprint(plan, item)
        item.beat = "A different opening pose"
        after = anchor_item_fingerprint(plan, item)
        self.assertNotEqual(before, after)


if __name__ == "__main__":
    unittest.main()
