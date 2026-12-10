import assert from "node:assert/strict";
import fs from "node:fs";

const nativeSlots = fs.readFileSync(new URL("../minimax_image_batch.js", import.meta.url), "utf8");
const mixedSlots = fs.readFileSync(new URL("../minimax_mixed_native_inputs.mjs", import.meta.url), "utf8");
const audioUi = fs.readFileSync(new URL("../zz_minimax_audio_drive_ui.js", import.meta.url), "utf8");
const mixedUi = fs.readFileSync(new URL("../minimax_mixed_ui_v2.mjs", import.meta.url), "utf8");

// Native R2V uploads/replaces from the metadata/file-name area, while the
// thumbnail is reserved for playback when an existing media item is present.
assert.match(nativeSlots, /slot\.onclick = \(e\) => \{[\s\S]*?uploadSegVideo\(editor, index, i\);/);
assert.match(nativeSlots, /slot\.onclick = \(e\) => \{[\s\S]*?uploadSegAudio\(editor, index, i\);/);
assert.match(mixedSlots, /Match native R2V hit zones: thumbnail plays; the metadata\/filename[\s\S]*?area replaces the selected file/);
assert.match(mixedSlots, /if \(event\.target\.closest\?\.\("\.bd-r2v-thumb"\)\s*&&\s*\(item\?\.videoFile \|\| item\?\.previewImageUrl \|\| item\?\.previewImageFile \|\| item\?\.linked\)\)/);
assert.match(mixedSlots, /if \(event\.target\.closest\?\.\("\.bd-r2v-thumb"\) && \(item\?\.audioFile \|\| item\?\.fileName\)\)/);
assert.match(mixedSlots, /const descriptor = await upload\("video"\);/);
assert.match(mixedSlots, /const descriptor = await upload\("audio"\);/);

// Mixed keeps filename first and prompt token second in the native R2V label.
// The native R2V module also supplies the translated picture-slot tooltip.
assert.match(mixedSlots, /function promptReferenceToken\(kind, slotIndex\)/);
assert.match(mixedSlots, /function promptReferenceLabel\(kind, slotIndex, item\)/);
assert.match(mixedSlots, /function setNativeR2vVisibleLabel\(el, kind, slotIndex, item\)/);
assert.match(mixedSlots, /const pictureLabel = promptReferenceLabel\("Picture", slotIndex, item\)/);
assert.match(mixedSlots, /el\.title = r2vReferenceSlotTitle\(pictureLabel\)/);
assert.match(nativeSlots, /export function r2vReferenceSlotTitle\(label\)/);
assert.match(mixedSlots, /const displayToken = token\.replace\(" ", "\\u00a0"\)/);
assert.match(mixedSlots, /return name \? `\$\{name\} · \$\{displayToken\}` : displayToken/);
assert.match(mixedSlots, /\.bd-r2v-meta \.tag\{white-space:normal;overflow-wrap:anywhere\}/);
assert.match(mixedSlots, /\.bd-batch-ref \.cap\{white-space:normal;overflow-wrap:anywhere\}/);
assert.doesNotMatch(mixedSlots, /\.bd-r2v-meta \.tag\{[^}]*text-overflow:ellipsis/);
assert.doesNotMatch(mixedSlots, /\.bd-batch-ref \.cap\{[^}]*text-overflow:ellipsis/);
assert.match(mixedSlots, /labelOverride: promptReferenceToken\("Video", index\)[\s\S]*?setNativeR2vVisibleLabel\(el, "Video", index, item\)/);
assert.match(mixedSlots, /labelOverride: promptReferenceToken\("Audio", index\)[\s\S]*?setNativeR2vVisibleLabel\(el, "Audio", index, item\)/);
assert.doesNotMatch(mixedSlots, /appendPromptReferenceName|mmx-mixed-prompt-name/);
assert.match(nativeSlots, /labelOverride = null/);
assert.match(nativeSlots, /el\.title = file\s*\? t\("ref\.audioTitleFilled", \{ label, file \}\)/);
assert.match(nativeSlots, /el\.title = hasMedia\s*\? t\("ref\.videoTitleFilled", \{ label, file: titleFile \|\| label \}\)/);

// Empty thumbnail slots must remain upload targets; only existing media turns
// thumbnail clicks into playback/no-op. Metadata clicks still replace files.
assert.doesNotMatch(mixedSlots, /if \(event\.target\.closest\?\.\("\.bd-r2v-thumb"\)\) \{\s*if \(item\?\.videoFile\)/);
assert.doesNotMatch(mixedSlots, /if \(event\.target\.closest\?\.\("\.bd-r2v-thumb"\)\) \{\s*if \(item\?\.audioFile/);

// Mixed must re-render the timeline from the role state written by the selector,
// not wait for the Director's debounced timeline serialization.
assert.match(audioUi, /ctx\.refreshTimeline\?\.\(\);\s*commit\(editor, node\);\s*ctx\.refreshTimeline\?\.\(\);/);
assert.match(audioUi, /refreshTimeline = \(\) => \{[\s\S]*?ctx\.segmentSec = segmentDuration\(editor, segment\);[\s\S]*?renderTimeline\(audioSection, ctx\);/);
assert.match(audioUi, /if \(!rows\.length\) \{ panel\.hidden = true; return; \}\s*panel\.hidden = false;/);
assert.match(audioUi, /const items = Array\.isArray\(segment\.inputs\?\.referenceAudios\)/);
assert.match(mixedUi, /mountMixedAudioRoleUi\(\{/);
assert.match(audioUi, /function syncAudioRoleUi\(node\) \{[\s\S]*?if \(editor\.isMixedMode\?\.\(\)\) return false;/);
assert.match(audioUi, /if \(editor\.isMixedMode\?\.\(\)\) return false;[\s\S]*?const key = taskKey\(editor\);/);

console.log("Mixed R2V interaction parity contract passed");

