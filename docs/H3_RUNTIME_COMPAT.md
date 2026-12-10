# H3 Runtime Compatibility

Motion Director does not select an H3 compatibility path from a ComfyUI version
number. It inspects the installed runtime and uses the native implementation
when its behavior can be verified.

## Startup decisions

### Payload merge

The payload adapter probes `MiniMaxH3._cond_latents` with unique sentinel
objects. It verifies that video and audio guide latents are emitted in the
required order:

1. keyframe guide latents;
2. reference video/audio latents.

It also parses the live `MiniMaxH3.extra_conds` implementation and verifies
that the helper result is merged into the H3 payload.

- If both checks pass, the native implementation is used and no payload wrapper
  is installed.
- If the native probe fails but the recognized legacy payload structure is
  present, a compatibility wrapper repairs the combined keyframe/reference
  lists.
- If the runtime is unfamiliar or cannot be inspected safely, no wrapper is
  installed. Motion Context reports the incompatibility instead of guessing.

### Packed layout

The layout adapter inspects the live `PackedLayout.__init__` signature and
runs a small construction self-test against the installed ComfyUI model code.
It distinguishes the legacy `frame_count` API from the native guide-index API,
then validates the guide position and Motion Audio Context reference span.

The adapter preserves Motion Director's private anchor markers while mapping
them to the current native guide representation. It does not modify ComfyUI
source files.

### Official H3 node calls

Calls to `MiniMaxH3ImageToVideo`, `MiniMaxH3ReferenceToVideo`, and
`MiniMaxH3AddGuide` are made against each node's live `execute` signature.
Keyword arguments are used whenever possible; positional-only inputs are
handled in their declared order.

If an API removes a populated input such as a reference video, audio, or
boundary image, execution stops with a clear compatibility error. The adapter
never silently drops a connected asset.

## Idempotency and coexistence

Every installed wrapper carries a stable marker containing its patch ID,
version, and capability mode. On repeated initialization, the adapter walks
the `__wrapped__` chain and reuses an existing wrapper rather than stacking a
second copy.

If another plugin has replaced an official method with an unrecognized
callable, the adapter fails closed instead of wrapping an unknown implementation.

## Startup diagnostics

The ComfyUI console reports:

- `PackedLayout=native-guides-layout-bridge` or `PackedLayout=legacy-layout`;
- `payload=native` or `payload=legacy-wrapper`.

The exact modes depend on the installed ComfyUI implementation. These labels
describe detected capabilities, not a required ComfyUI version.

## Scope and limitations

This design adapts to compatible signature and implementation changes. It
cannot safely infer arbitrary semantic changes or rename unknown inputs. When
ComfyUI changes the meaning or structure of H3 conditioning, the plugin stops
and reports the unrecognized API rather than generating with potentially
corrupted references or frame alignment.

The compatibility checks do not upgrade ComfyUI, Python, PyTorch, CUDA, or any
model files.
