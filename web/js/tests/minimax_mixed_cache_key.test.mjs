import assert from "node:assert/strict";
import fs from "node:fs";

const timeline = fs.readFileSync(new URL("../minimax_timeline.js", import.meta.url), "utf8");
const runtimeFix = fs.readFileSync(new URL("../zz_minimax_director_runtime_fix.js", import.meta.url), "utf8");
const mixedUi = fs.readFileSync(new URL("../minimax_mixed_ui.mjs", import.meta.url), "utf8");
const mixedUiV2 = fs.readFileSync(new URL("../minimax_mixed_ui_v2.mjs", import.meta.url), "utf8");

const MIXED_UI_KEY = "./minimax_mixed_ui.mjs?boot=mixed_issue16_v8";
const MIXED_UI_V2_KEY = "./minimax_mixed_ui_v2.mjs?boot=mixed_native_v15";
const NATIVE_INPUTS_KEY = "./minimax_mixed_native_inputs.mjs?boot=mixed_native_v22";
const INTERACTIONS_KEY = "./minimax_mixed_interactions.mjs?boot=issue16_v2";

function mixedUiImportKey(source) {
    const match = source.match(/from\s+["'](\.\/minimax_mixed_ui\.mjs\?boot=[^"']+)["']/);
    return match?.[1] || "";
}

assert.equal(
    mixedUiImportKey(timeline),
    MIXED_UI_KEY,
    "production timeline must import the current Mixed UI cache key",
);
assert.equal(
    mixedUiImportKey(runtimeFix),
    MIXED_UI_KEY,
    "runtime fix must use the same Mixed UI module identity as production",
);
assert.ok(
    mixedUi.includes(MIXED_UI_V2_KEY),
    "Mixed UI wrapper must import the current Mixed UI v2 cache key",
);
assert.ok(
    mixedUiV2.includes(NATIVE_INPUTS_KEY),
    "Mixed UI v2 must import the current native inputs cache key",
);
assert.ok(
    mixedUi.includes(INTERACTIONS_KEY),
    "Mixed UI wrapper must force-load the current Issue #16 interaction helper",
);

console.log("Mixed UI cache-key test passed");
