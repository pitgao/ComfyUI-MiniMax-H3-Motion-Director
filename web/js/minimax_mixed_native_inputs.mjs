import { mixedSegmentVisibleFrameCount } from "./minimax_mixed_state.mjs?boot=mixed_native_v8";

// Mixed segment input renderer using the Director's existing visual language.
// Deliberately uses the same bd-batch-*, bd-fl2v-* and bd-r2v-* classes as
// the standalone modes. Mixed-specific controls are limited to Segment Result.

const MAX_PICTURES = 9;
const MAX_VIDEOS = 3;
const MAX_AUDIOS = 3;
const pictureVisibility = new Map();
const resultAdvancedVisibility = new Map();
const NATIVE_STYLE_ID = "mmx-mixed-native-input-overrides-v3";

function ensureNativeStyles() {
    if (document.getElementById(NATIVE_STYLE_ID)) return;
    const style = document.createElement("style");
    style.id = NATIVE_STYLE_ID;
    style.textContent = `
.mmx-mixed-root .mmx-mixed-continuity-panel{width:100%;box-sizing:border-box;display:flex!important;flex-direction:row!important;align-items:center!important;justify-content:center!important;flex-wrap:nowrap!important;gap:14px!important;min-height:0!important;height:auto!important;padding:6px 10px!important;margin:0!important;overflow:visible!important}
.mmx-mixed-root .mmx-mixed-continuity-panel>b{margin:0!important;white-space:nowrap}
.mmx-mixed-root .mmx-mixed-continuity-panel .mmx-mixed-toggle{display:inline-flex!important;align-items:center!important;gap:6px!important;margin:0!important;padding:4px 8px!important;white-space:nowrap}
.bd-batch-src.mmx-mixed-native-slot,.bd-fl2v-slot.mmx-mixed-native-slot{position:relative!important}
.mmx-mixed-slot-tools{position:absolute;left:7px;right:7px;bottom:7px;z-index:8;display:flex;align-items:center;justify-content:center;flex-wrap:wrap;gap:5px;pointer-events:auto}
.mmx-mixed-slot-tools .bd-btn{flex:1 1 70px;min-width:0;padding:3px 5px;font-size:10px;white-space:nowrap;writing-mode:horizontal-tb!important;background:rgba(18,18,18,.88);backdrop-filter:blur(2px)}
.mmx-mixed-slot-tools .bd-btn.active{border-color:#4fff8f;color:#4fff8f;background:rgba(22,56,35,.92)}
.mmx-mixed-i2v-controls{display:flex;flex-direction:column;gap:5px;margin:0 0 6px;min-width:0}
.mmx-mixed-i2v-actions{display:flex;align-items:center;justify-content:flex-start;gap:8px;flex-wrap:wrap;min-height:28px}
.mmx-mixed-i2v-actions .mmx-mixed-slot-tools{position:static!important;left:auto!important;right:auto!important;bottom:auto!important;display:flex;justify-content:flex-start;gap:8px;flex-wrap:wrap;width:auto}
.mmx-mixed-i2v-actions .mmx-mixed-slot-tools .bd-btn{flex:0 0 auto;min-width:86px;padding:4px 10px;font-size:11px}
.mmx-mixed-i2v-advanced-host:empty{display:none}
.mmx-mixed-i2v-advanced-host .mmx-mixed-result-advanced{position:static;left:auto;right:auto;bottom:auto;width:100%;box-sizing:border-box;margin:0}
.mmx-mixed-result-summary{display:inline-flex;align-items:center;justify-content:center;max-width:calc(100% - 22px);padding:5px 8px;border:1px solid rgba(79,255,143,.55);border-radius:5px;background:rgba(12,30,20,.78);color:#bfffd4;font-size:11px;text-align:center;pointer-events:auto;cursor:pointer}
.mmx-mixed-result-advanced{position:absolute;left:7px;right:7px;bottom:38px;z-index:9;display:grid;grid-template-columns:minmax(110px,1fr) minmax(92px,auto) minmax(70px,100px) auto auto;gap:5px;align-items:center;padding:6px;border:1px solid #46515a;border-radius:6px;background:rgba(18,21,23,.96);box-shadow:0 4px 16px rgba(0,0,0,.45)}
.mmx-mixed-result-range{font-size:10px;color:#9aa5ad;white-space:nowrap;text-align:center}
.mmx-mixed-result-advanced .bd-select,.mmx-mixed-result-advanced input{min-width:0;width:100%;box-sizing:border-box}
.mmx-mixed-result-advanced input{background:#181818;border:1px solid #333;border-radius:4px;color:#eee;padding:5px 7px}
.mmx-mixed-frame-anchor{display:flex;align-items:center;gap:8px;flex-wrap:wrap;padding:7px 0;border-top:1px solid #333}.mmx-mixed-frame-anchor>b{min-width:170px}.mmx-mixed-frame-anchor input[type=text]{min-width:120px;max-width:180px;background:#181818;border:1px solid #333;border-radius:4px;color:#eee;padding:5px 7px}.mmx-mixed-frame-anchor .bd-select{max-width:210px}.mmx-mixed-frame-anchor img{flex:0 0 auto}
@media(max-width:760px){.mmx-mixed-root .mmx-mixed-continuity-panel{gap:7px!important}.mmx-mixed-result-advanced{grid-template-columns:1fr 90px}.mmx-mixed-result-advanced .bd-btn{grid-column:auto}}
`;
    document.head.appendChild(style);
}

function ensureInputs(seg) {
    seg.inputs = seg.inputs && typeof seg.inputs === "object" ? seg.inputs : {};
    seg.inputs.resultRefs = Array.isArray(seg.inputs.resultRefs) ? seg.inputs.resultRefs : [];
    return seg.inputs;
}

function identityKey(seg) {
    return seg.mode === "source_video" ? "identityPictures" : "pictures";
}

function descriptorName(item, fallback = "") {
    return String(item?.fileName || item?.name || item?.imageFile || item?.videoFile || item?.audioFile || fallback || "");
}

function indexed(items) {
    return (items || []).filter(Boolean).map((item, index) => ({ ...item, index }));
}

function refsFor(seg, role) {
    return ensureInputs(seg).resultRefs.filter((ref) => ref?.role === role);
}

function removeRoleRefs(seg, role) {
    ensureInputs(seg).resultRefs = seg.inputs.resultRefs.filter((ref) => ref?.role !== role);
}

function addResultRef(seg, role, sourceId) {
    const inputs = ensureInputs(seg);
    if (role !== "identity") removeRoleRefs(seg, role);
    inputs.resultRefs.push({ role, origin: "segment", segmentId: sourceId, frame: "last" });
}

function resultAdvancedKey(seg, role) {
    return `${seg?.id || "segment"}:${role}`;
}

function resultSourceIndex(ref, segmentIndex, segments) {
    const index = segments.findIndex((segment, i) => i < segmentIndex && String(segment?.id) === String(ref?.segmentId));
    return index >= 0 ? index : Math.max(0, segmentIndex - 1);
}

function resultSummary(ref, segmentIndex, segments, tr) {
    const sourceIndex = resultSourceIndex(ref, segmentIndex, segments);
    if (ref?.frame === "last" || ref?.frame == null) {
        return tr("mixed.resultSummaryLast", { n: sourceIndex + 1 });
    }
    return tr("mixed.resultSummaryFrame", { n: sourceIndex + 1, frame: ref.frame });
}

function resultMaxFrameIndex(sourceId, segmentIndex, segments, frameRate) {
    const index = segments.findIndex((segment, i) => i < segmentIndex && String(segment?.id) === String(sourceId));
    const sourceIndex = index >= 0 ? index : Math.max(0, segmentIndex - 1);
    const count = mixedSegmentVisibleFrameCount(segments[sourceIndex], frameRate || 24);
    return Math.max(0, count - 1);
}

function button(text, handler, { disabled = false } = {}) {
    const el = document.createElement("button");
    el.type = "button";
    el.className = "bd-btn";
    el.textContent = text;
    el.disabled = disabled;
    el.onclick = (event) => {
        event.preventDefault();
        event.stopPropagation();
        handler?.();
    };
    return el;
}

function appendDuration(head, seg, mutate, tr) {
    if (seg.mode === "source_video") return;
    const meta = document.createElement("div");
    meta.className = "bd-batch-head-meta";
    const row = document.createElement("label");
    row.className = "bd-batch-fc";
    const label = document.createElement("span");
    label.textContent = tr("mixed.duration");
    const input = document.createElement("input");
    input.type = "number";
    input.min = "0.1";
    input.step = "0.1";
    input.value = String(seg.duration ?? 5);
    input.onchange = () => mutate(() => {
        seg.duration = Math.max(0.1, Number(input.value) || 5);
    });
    row.append(label, input);
    meta.appendChild(row);
    head.appendChild(meta);
}

function appendCardHead(card, seg, segmentIndex, mutate, tr) {
    const head = document.createElement("div");
    head.className = "bd-batch-head";
    const title = document.createElement("b");
    title.textContent = tr("mixed.segment", { n: segmentIndex + 1 });
    head.appendChild(title);
    appendDuration(head, seg, mutate, tr);
    card.appendChild(head);
}

function appendPrompt(parent, seg, onPromptInput, tr) {
    const prompts = document.createElement("div");
    prompts.className = "bd-batch-prompts";
    const label = document.createElement("span");
    label.className = "bd-label";
    label.textContent = tr("mixed.prompt");
    const textarea = document.createElement("textarea");
    textarea.value = seg.prompt || "";
    textarea.placeholder = "";
    textarea.oninput = () => {
        seg.prompt = textarea.value;
        onPromptInput?.(textarea.value);
    };
    prompts.append(label, textarea);
    parent.appendChild(prompts);
    return { textarea, prompts };
}

function resultSelector(ref, segmentIndex, segments, mutate, tr) {
    const row = document.createElement("div");
    row.className = "mmx-mixed-native-result-row";
    const select = document.createElement("select");
    select.className = "bd-select";
    for (let index = 0; index < segmentIndex; index += 1) {
        const option = document.createElement("option");
        option.value = segments[index].id;
        option.textContent = tr("mixed.segment", { n: index + 1 });
        select.appendChild(option);
    }
    select.value = ref.segmentId || "";
    select.onchange = () => mutate(() => { ref.segmentId = select.value; });
    const frame = document.createElement("input");
    frame.type = "text";
    frame.value = String(ref.frame ?? "last");
    frame.title = tr("mixed.frameLast");
    frame.onchange = () => mutate(() => {
        const raw = String(frame.value || "last").trim().toLowerCase();
        ref.frame = raw === "last" ? "last" : Math.max(0, Number.parseInt(raw, 10) || 0);
    });
    const remove = button(tr("mixed.remove"), () => mutate(() => {
        ensureInputs(ref._segment || {}).resultRefs = [];
    }));
    // Caller replaces remove.onclick because ref alone does not own the segment.
    row.append(select, frame, remove);
    return { row, remove };
}

function appendResultRow(parent, seg, ref, segmentIndex, segments, mutate, tr) {
    const { row, remove } = resultSelector(ref, segmentIndex, segments, mutate, tr);
    remove.onclick = (event) => {
        event.preventDefault();
        event.stopPropagation();
        mutate(() => {
            ensureInputs(seg).resultRefs = seg.inputs.resultRefs.filter((item) => item !== ref);
        });
    };
    parent.appendChild(row);
}

async function chooseAndStore({ seg, kind, key, role, upload, mutate, status, tr }) {
    try {
        const descriptor = await upload(kind);
        if (!descriptor) return;
        mutate(() => {
            ensureInputs(seg)[key] = descriptor;
            if (role) removeRoleRefs(seg, role);
        });
        status?.(tr("mixed.ready"), "ok");
    } catch (error) {
        status?.(tr("mixed.error", { message: error?.message || error }), "error");
    }
}

function appendIntegratedResultControls(slot, ctx, { role, staticKey, controlsHost = null, advancedHost = null }) {
    const { seg, segmentIndex, segments, mutate, upload, status, tr, frameRate } = ctx;
    const ref = refsFor(seg, role)[0] || null;
    const advancedKey = resultAdvancedKey(seg, role);
    const tools = document.createElement("div");
    tools.className = "mmx-mixed-slot-tools";

    const uploadButton = button(tr("mixed.upload"), () => {
        void chooseAndStore({ seg, kind: "image", key: staticKey, role, upload, mutate, status, tr });
    });
    const resultButton = button(tr("mixed.segmentResult"), () => mutate(() => {
        if (segmentIndex <= 0) return;
        delete ensureInputs(seg)[staticKey];
        addResultRef(seg, role, segments[segmentIndex - 1].id);
        resultAdvancedVisibility.set(advancedKey, false);
    }), { disabled: segmentIndex <= 0 });
    resultButton.classList.toggle("active", !!ref);
    tools.append(uploadButton, resultButton);
    (controlsHost || slot).appendChild(tools);

    if (!ref || !resultAdvancedVisibility.get(advancedKey)) return;
    const panel = document.createElement("div");
    panel.className = "mmx-mixed-result-advanced";

    const source = document.createElement("select");
    source.className = "bd-select";
    source.title = tr("mixed.resultSource");
    for (let index = 0; index < segmentIndex; index += 1) {
        const option = document.createElement("option");
        option.value = segments[index].id;
        option.textContent = tr("mixed.segment", { n: index + 1 });
        source.appendChild(option);
    }
    source.value = ref.segmentId || segments[Math.max(0, segmentIndex - 1)]?.id || "";
    let maxFrameIndex = resultMaxFrameIndex(source.value, segmentIndex, segments, frameRate);
    source.onchange = () => mutate(() => {
        ref.segmentId = source.value;
        const nextMax = resultMaxFrameIndex(source.value, segmentIndex, segments, frameRate);
        if (ref.frame !== "last") ref.frame = Math.min(nextMax, Math.max(0, Number.parseInt(ref.frame, 10) || 0));
    });

    const frameMode = document.createElement("select");
    frameMode.className = "bd-select";
    const last = document.createElement("option");
    last.value = "last";
    last.textContent = tr("mixed.resultLast");
    const indexedFrame = document.createElement("option");
    indexedFrame.value = "index";
    indexedFrame.textContent = tr("mixed.resultFrameIndex");
    frameMode.append(last, indexedFrame);
    frameMode.value = ref.frame === "last" || ref.frame == null ? "last" : "index";
    frameMode.onchange = () => mutate(() => {
        ref.frame = frameMode.value === "last"
            ? "last"
            : Math.min(maxFrameIndex, Math.max(0, ref.frame === "last" || ref.frame == null ? 0 : Number.parseInt(ref.frame, 10) || 0));
    });

    const frameIndex = document.createElement("input");
    frameIndex.type = "number";
    frameIndex.min = "0";
    frameIndex.max = String(maxFrameIndex);
    frameIndex.step = "1";
    frameIndex.title = `${tr("mixed.resultFrameIndex")} 0-${maxFrameIndex}`;
    frameIndex.disabled = frameMode.value === "last";
    frameIndex.value = frameMode.value === "last" ? "" : String(ref.frame);
    frameIndex.oninput = () => {
        if (frameMode.value === "last" || frameIndex.value === "") return;
        const value = Math.max(0, Number.parseInt(frameIndex.value, 10) || 0);
        if (value > maxFrameIndex) frameIndex.value = String(maxFrameIndex);
    };
    frameIndex.onchange = () => mutate(() => {
        ref.frame = Math.min(maxFrameIndex, Math.max(0, Number.parseInt(frameIndex.value, 10) || 0));
    });

    const range = document.createElement("span");
    range.className = "mmx-mixed-result-range";
    range.textContent = `0-${maxFrameIndex}`;

    const remove = button(tr("mixed.remove"), () => mutate(() => {
        removeRoleRefs(seg, role);
        resultAdvancedVisibility.delete(advancedKey);
    }));
    panel.append(source, frameMode, frameIndex, range, remove);
    (advancedHost || slot).appendChild(panel);
}

function renderT2v(container, ctx) {
    const { seg, segmentIndex, mutate, onPromptInput, tr } = ctx;
    const card = document.createElement("div");
    card.className = "bd-batch-card bd-batch-plain mmx-mixed-native-card";
    appendCardHead(card, seg, segmentIndex, mutate, tr);
    appendPrompt(card, seg, onPromptInput, tr);
    container.appendChild(card);
}

function renderI2v(container, ctx) {
    const { seg, segmentIndex, segments, mutate, upload, viewUrl, status, onPromptInput, tr } = ctx;
    const inputs = ensureInputs(seg);
    const card = document.createElement("div");
    card.className = "bd-batch-card bd-batch-source mmx-mixed-native-card";
    appendCardHead(card, seg, segmentIndex, mutate, tr);

    const media = document.createElement("div");
    media.className = "bd-batch-media";
    const source = document.createElement("div");
    source.className = "bd-batch-src mmx-mixed-native-slot";
    const item = inputs.startFrame || null;
    const ref = refsFor(seg, "i2v_start")[0] || null;
    if (item?.imageFile) {
        source.classList.add("has-img");
        const img = document.createElement("img");
        img.src = viewUrl(item);
        img.alt = descriptorName(item, tr("mixed.startFrame"));
        source.appendChild(img);
        const x = document.createElement("span");
        x.className = "x";
        x.textContent = "×";
        x.onclick = (event) => {
            event.stopPropagation();
            mutate(() => { delete ensureInputs(seg).startFrame; });
        };
        source.appendChild(x);
    } else if (ref) {
        const summary = document.createElement("span");
        summary.className = "mmx-mixed-result-summary";
        summary.textContent = resultSummary(ref, segmentIndex, segments, tr);
        summary.title = tr("mixed.resultAdvanced");
        summary.onclick = (event) => {
            event.preventDefault();
            event.stopPropagation();
            const key = resultAdvancedKey(seg, "i2v_start");
            resultAdvancedVisibility.set(key, !resultAdvancedVisibility.get(key));
            mutate(() => {});
        };
        source.appendChild(summary);
    } else {
        source.textContent = tr("mixed.startFrame");
    }
    source.onclick = (event) => {
        if (event.target.closest?.(".x, .mmx-mixed-result-summary")) return;
        void chooseAndStore({ seg, kind: "image", key: "startFrame", role: "i2v_start", upload, mutate, status, tr });
    };
    media.appendChild(source);
    card.appendChild(media);

    const { prompts } = appendPrompt(card, seg, onPromptInput, tr);
    prompts.classList.add("mmx-mixed-i2v-prompts");
    const controls = document.createElement("div");
    controls.className = "mmx-mixed-i2v-controls";
    const actions = document.createElement("div");
    actions.className = "mmx-mixed-i2v-actions";
    const advanced = document.createElement("div");
    advanced.className = "mmx-mixed-i2v-advanced-host";
    controls.append(actions, advanced);
    prompts.insertBefore(controls, prompts.firstChild);
    appendIntegratedResultControls(source, ctx, {
        role: "i2v_start",
        staticKey: "startFrame",
        controlsHost: actions,
        advancedHost: advanced,
    });
    container.appendChild(card);
}

function renderFl2vSlot(wrap, ctx, { role, staticKey, labelKey, tagClass }) {
    const { seg, segmentIndex, segments, mutate, upload, viewUrl, status, tr } = ctx;
    const inputs = ensureInputs(seg);
    const slot = document.createElement("div");
    slot.className = "bd-fl2v-slot mmx-mixed-native-slot";
    slot.dataset.slot = tagClass === "start" ? "start" : "end";
    const item = inputs[staticKey] || null;
    const ref = refsFor(seg, role)[0] || null;
    if (item?.imageFile) {
        slot.classList.add("has-img");
        const img = document.createElement("img");
        img.src = viewUrl(item);
        img.alt = descriptorName(item, tr(labelKey));
        const tag = document.createElement("span");
        tag.className = `tag ${tagClass}`;
        tag.textContent = tr(labelKey);
        slot.append(img, tag);
        wrap.classList.add("has-img");
        const x = document.createElement("button");
        x.type = "button";
        x.className = "x";
        x.textContent = "×";
        x.onclick = (event) => {
            event.stopPropagation();
            mutate(() => { delete ensureInputs(seg)[staticKey]; });
        };
        wrap.appendChild(x);
    } else {
        const ph = document.createElement("span");
        ph.className = ref ? "mmx-mixed-result-summary" : "ph";
        ph.textContent = ref ? resultSummary(ref, segmentIndex, segments, tr) : tr(labelKey);
        if (ref) {
            ph.title = tr("mixed.resultAdvanced");
            ph.onclick = (event) => {
                event.preventDefault();
                event.stopPropagation();
                const key = resultAdvancedKey(seg, role);
                resultAdvancedVisibility.set(key, !resultAdvancedVisibility.get(key));
                mutate(() => {});
            };
        }
        slot.appendChild(ph);
    }
    slot.onclick = (event) => {
        if (event.target.closest?.(".x, .mmx-mixed-slot-tools, .mmx-mixed-result-advanced")) return;
        void chooseAndStore({ seg, kind: "image", key: staticKey, role, upload, mutate, status, tr });
    };
    appendIntegratedResultControls(slot, ctx, { role, staticKey });
    wrap.appendChild(slot);
}

function renderFl2v(container, ctx) {
    const { seg, segmentIndex, mutate, onPromptInput, tr } = ctx;
    const detail = document.createElement("div");
    detail.className = "bd-fl2v-detail mmx-mixed-native-card";
    const head = document.createElement("div");
    head.className = "bd-fl2v-shot-row";
    const title = document.createElement("b");
    title.textContent = tr("mixed.segment", { n: segmentIndex + 1 });
    head.appendChild(title);
    const durLabel = document.createElement("span");
    durLabel.textContent = tr("mixed.duration");
    const duration = document.createElement("input");
    duration.type = "number";
    duration.min = "0.1";
    duration.step = "0.1";
    duration.value = String(seg.duration ?? 5);
    duration.onchange = () => mutate(() => { seg.duration = Math.max(0.1, Number(duration.value) || 5); });
    head.append(durLabel, duration);
    detail.appendChild(head);

    const slots = document.createElement("div");
    slots.className = "bd-fl2v-slots";
    const first = document.createElement("div");
    first.className = "bd-fl2v-slot-wrap";
    renderFl2vSlot(first, ctx, { role: "fl2v_first", staticKey: "firstFrame", labelKey: "mixed.firstFrame", tagClass: "start" });
    const last = document.createElement("div");
    last.className = "bd-fl2v-slot-wrap";
    renderFl2vSlot(last, ctx, { role: "fl2v_last", staticKey: "lastFrame", labelKey: "mixed.lastFrame", tagClass: "end" });
    slots.append(first, last);
    detail.appendChild(slots);
    appendPrompt(detail, seg, onPromptInput, tr);
    container.appendChild(detail);
}

function r2vSection(titleText, countText) {
    const section = document.createElement("div");
    section.className = "bd-r2v-section";
    const head = document.createElement("div");
    head.className = "bd-r2v-section-head";
    const title = document.createElement("span");
    title.className = "bd-r2v-section-title";
    title.textContent = titleText;
    const count = document.createElement("span");
    count.className = "bd-r2v-section-count";
    count.textContent = countText;
    head.append(title, count);
    section.appendChild(head);
    return section;
}

function pictureSlot(ctx, key, item, slotIndex) {
    const { seg, mutate, upload, viewUrl, status, tr } = ctx;
    const el = document.createElement("div");
    el.className = "bd-batch-ref";
    if (item?.imageFile) {
        el.classList.add("has-img");
        const img = document.createElement("img");
        img.src = viewUrl(item);
        img.draggable = false;
        const cap = document.createElement("span");
        cap.className = "cap";
        cap.textContent = descriptorName(item, `${tr("mixed.identity")} ${slotIndex + 1}`);
        const x = document.createElement("span");
        x.className = "x";
        x.textContent = "×";
        x.onclick = (event) => {
            event.stopPropagation();
            mutate(() => {
                const values = Array.isArray(ensureInputs(seg)[key]) ? [...seg.inputs[key]] : [];
                values.splice(slotIndex, 1);
                seg.inputs[key] = indexed(values);
            });
        };
        el.append(img, cap, x);
    } else {
        const cap = document.createElement("span");
        cap.className = "cap";
        cap.textContent = `${tr("mixed.identity")} ${slotIndex + 1}`;
        el.appendChild(cap);
    }
    el.onclick = (event) => {
        if (event.target.closest?.(".x")) return;
        if ((Array.isArray(ensureInputs(seg)[key]) ? seg.inputs[key].length : 0) >= MAX_PICTURES && !item) return;
        void (async () => {
            try {
                const descriptor = await upload("image");
                if (!descriptor) return;
                mutate(() => {
                    const values = Array.isArray(ensureInputs(seg)[key]) ? [...seg.inputs[key]] : [];
                    if (slotIndex < values.length) values[slotIndex] = descriptor;
                    else values.push(descriptor);
                    seg.inputs[key] = indexed(values.slice(0, MAX_PICTURES));
                });
                status?.(tr("mixed.ready"), "ok");
            } catch (error) { status?.(tr("mixed.error", { message: error?.message || error }), "error"); }
        })();
    };
    return el;
}

function renderPictureSection(assets, ctx) {
    const { seg, segmentIndex, segments, mutate, tr } = ctx;
    const inputs = ensureInputs(seg);
    const key = identityKey(seg);
    inputs[key] = Array.isArray(inputs[key]) ? inputs[key] : [];
    const dynamic = refsFor(seg, "identity");
    const total = Math.min(MAX_PICTURES, inputs[key].length + dynamic.length);
    const section = r2vSection(tr("mixed.identity"), `${total}/${MAX_PICTURES}`);
    let visible = pictureVisibility.get(seg.id) || 3;
    visible = Math.max(3, Math.min(MAX_PICTURES, visible));
    pictureVisibility.set(seg.id, visible);
    const grid = document.createElement("div");
    grid.className = "bd-batch-refs";
    for (let index = 0; index < visible; index += 1) grid.appendChild(pictureSlot(ctx, key, inputs[key][index] || null, index));
    section.appendChild(grid);

    const actions = document.createElement("div");
    actions.className = "mmx-mixed-native-section-actions";
    const toggle = document.createElement("button");
    toggle.type = "button";
    toggle.className = "bd-r2v-pics-toggle";
    toggle.textContent = visible < MAX_PICTURES ? tr("mixed.expandMore", { n: Math.min(3, MAX_PICTURES - visible) }) : tr("mixed.collapse");
    toggle.onclick = (event) => {
        event.preventDefault();
        event.stopPropagation();
        pictureVisibility.set(seg.id, visible < MAX_PICTURES ? Math.min(MAX_PICTURES, visible + 3) : 3);
        mutate(() => {});
    };
    actions.appendChild(toggle);
    actions.appendChild(button(tr("mixed.segmentResult"), () => mutate(() => {
        if (segmentIndex <= 0 || total >= MAX_PICTURES) return;
        addResultRef(seg, "identity", segments[segmentIndex - 1].id);
    }), { disabled: segmentIndex <= 0 || total >= MAX_PICTURES }));
    section.appendChild(actions);
    for (const ref of dynamic) appendResultRow(section, seg, ref, segmentIndex, segments, mutate, tr);
    assets.appendChild(section);
}

function renderVideoAssetSlot(ctx, key, index) {
    const { seg, mutate, upload, viewUrl, status, tr } = ctx;
    const inputs = ensureInputs(seg);
    inputs[key] = Array.isArray(inputs[key]) ? inputs[key] : [];
    const item = inputs[key][index] || null;
    const el = document.createElement("div");
    el.className = `bd-batch-video${item?.videoFile ? " has-video" : ""}`;
    const thumb = document.createElement("div");
    thumb.className = "bd-r2v-thumb bd-r2v-thumb-video";
    const meta = document.createElement("div");
    meta.className = "bd-r2v-meta";
    const tag = document.createElement("span");
    tag.className = "tag";
    tag.textContent = `${tr("mixed.referenceVideo")} ${index + 1}`;
    meta.appendChild(tag);
    if (item?.videoFile) {
        const video = document.createElement("video");
        video.src = viewUrl(item);
        video.preload = "metadata";
        video.controls = true;
        video.playsInline = true;
        video.className = "bd-r2v-media";
        thumb.appendChild(video);
        const paired = document.createElement("div");
        paired.className = "mmx-mixed-paired-audio";
        paired.style.cssText = "display:flex;flex-direction:column;align-items:flex-start;gap:4px;margin:5px 0";
        const pairedButton = document.createElement("button");
        pairedButton.type = "button";
        pairedButton.className = "bd-btn bd-btn-secondary";
        pairedButton.textContent = item.pairedAudioFile ? "♪ 已绑定音轨" : "+♪ 绑定音轨";
        pairedButton.onclick = async (event) => {
            event.preventDefault();
            event.stopPropagation();
            try {
                const descriptor = await upload("audio");
                if (!descriptor) return;
                mutate(() => {
                    const values = [...(ensureInputs(seg)[key] || [])];
                    const current = values[index] || { ...item };
                    current.pairedAudioFile = descriptor.audioFile;
                    current.pairedAudioName = descriptor.fileName || descriptor.audioFile;
                    current.pairedAudioSubfolder = descriptor.subfolder || "";
                    current.pairedAudioAssetId = descriptor.assetId || "";
                    values[index] = current;
                    seg.inputs[key] = indexed(values.slice(0, MAX_VIDEOS));
                });
                status?.(tr("mixed.ready"), "ok");
            } catch (error) {
                status?.(tr("mixed.error", { message: error?.message || error }), "error");
            }
        };
        paired.appendChild(pairedButton);
        if (item.pairedAudioFile) {
            const pairedAudio = document.createElement("audio");
            pairedAudio.src = viewUrl({ audioFile: item.pairedAudioFile });
            pairedAudio.preload = "metadata";
            pairedAudio.controls = true;
            pairedAudio.style.cssText = "display:block;width:min(260px,100%);height:32px;margin:4px 0";
            paired.appendChild(pairedAudio);
            const unpair = document.createElement("button");
            unpair.type = "button";
            unpair.className = "bd-btn";
            unpair.textContent = "解除音轨";
            unpair.onclick = (event) => {
                event.preventDefault();
                event.stopPropagation();
                mutate(() => {
                    const values = [...(ensureInputs(seg)[key] || [])];
                    if (!values[index]) return;
                    delete values[index].pairedAudioFile;
                    delete values[index].pairedAudioName;
                    delete values[index].pairedAudioSubfolder;
                    delete values[index].pairedAudioAssetId;
                    seg.inputs[key] = indexed(values);
                });
            };
            paired.appendChild(unpair);
        }
        el.appendChild(paired);
        const x = document.createElement("span");
        x.className = "x";
        x.textContent = "×";
        x.onclick = (event) => {
            event.stopPropagation();
            mutate(() => {
                const values = [...(ensureInputs(seg)[key] || [])];
                values.splice(index, 1);
                seg.inputs[key] = indexed(values);
            });
        };
        el.appendChild(x);
    } else {
        thumb.textContent = "▶";
        const name = document.createElement("span");
        name.className = "name";
        name.textContent = tr("mixed.upload");
        meta.appendChild(name);
    }
    el.append(thumb, meta);
    el.onclick = (event) => {
        if (event.target.closest?.("video, audio, button, .x")) return;
        void (async () => {
            try {
                const descriptor = await upload("video");
                if (!descriptor) return;
                mutate(() => {
                    const values = [...(ensureInputs(seg)[key] || [])];
                    if (index < values.length) values[index] = descriptor; else values.push(descriptor);
                    seg.inputs[key] = indexed(values.slice(0, MAX_VIDEOS));
                });
                status?.(tr("mixed.ready"), "ok");
            } catch (error) { status?.(tr("mixed.error", { message: error?.message || error }), "error"); }
        })();
    };
    return el;
}

function renderAudioAssetSlot(ctx, key, index) {
    const { seg, mutate, upload, viewUrl, status, tr } = ctx;
    const inputs = ensureInputs(seg);
    inputs[key] = Array.isArray(inputs[key]) ? inputs[key] : [];
    const item = inputs[key][index] || null;
    const el = document.createElement("div");
    el.className = `bd-batch-audio${item?.audioFile ? " has-audio" : ""}`;
    el.dataset.mixedAudioIndex = String(index);
    const thumb = document.createElement("div");
    thumb.className = "bd-r2v-thumb";
    thumb.textContent = "♪";
    const meta = document.createElement("div");
    meta.className = "bd-r2v-meta";
    const tag = document.createElement("span");
    tag.className = "tag";
    tag.textContent = `${tr("mixed.referenceAudio")} ${index + 1}`;
    meta.appendChild(tag);
    if (item?.audioFile) {
        const name = document.createElement("span");
        name.className = "name";
        name.textContent = descriptorName(item, tr("mixed.referenceAudio"));
        meta.appendChild(name);
        const audio = document.createElement("audio");
        audio.src = viewUrl(item);
        audio.preload = "metadata";
        audio.controls = true;
        audio.style.cssText = "display:block;width:min(260px,100%);height:32px;margin:4px 0";
        audio.className = "mmx-mixed-audio-preview";
        el.appendChild(audio);
        const x = document.createElement("span");
        x.className = "x";
        x.textContent = "×";
        x.onclick = (event) => {
            event.stopPropagation();
            mutate(() => {
                const values = [...(ensureInputs(seg)[key] || [])];
                values.splice(index, 1);
                seg.inputs[key] = indexed(values);
            });
        };
        el.appendChild(x);
    } else {
        const name = document.createElement("span");
        name.className = "name";
        name.textContent = tr("mixed.upload");
        meta.appendChild(name);
    }
    el.append(thumb, meta);
    el.onclick = (event) => {
        if (event.target.closest?.("audio, .x")) return;
        void (async () => {
            try {
                const descriptor = await upload("audio");
                if (!descriptor) return;
                mutate(() => {
                    const values = [...(ensureInputs(seg)[key] || [])];
                    if (index < values.length) values[index] = descriptor; else values.push(descriptor);
                    seg.inputs[key] = indexed(values.slice(0, MAX_AUDIOS));
                });
                status?.(tr("mixed.ready"), "ok");
            } catch (error) { status?.(tr("mixed.error", { message: error?.message || error }), "error"); }
        })();
    };
    return el;
}

function renderReferenceVideoSection(assets, ctx) {
    const { seg, tr } = ctx;
    const items = Array.isArray(ensureInputs(seg).referenceVideos) ? seg.inputs.referenceVideos : [];
    const section = r2vSection(tr("mixed.referenceVideo"), `${items.length}/${MAX_VIDEOS}`);
    const grid = document.createElement("div");
    grid.className = "bd-batch-videos";
    for (let index = 0; index < MAX_VIDEOS; index += 1) grid.appendChild(renderVideoAssetSlot(ctx, "referenceVideos", index));
    section.appendChild(grid);
    assets.appendChild(section);
}

function renderFrameAnchorSection(assets, ctx) {
    const { seg, segmentIndex, segments, mutate, upload, viewUrl, extractVideoFrame, status, tr } = ctx;
    const inputs = ensureInputs(seg);
    inputs.frameAnchors = inputs.frameAnchors && typeof inputs.frameAnchors === "object" ? inputs.frameAnchors : {};
    const panel = r2vSection("H3 首尾帧硬绑定", "");
    const videoToggle = document.createElement("label");
    videoToggle.className = "mmx-mixed-toggle";
    const videoEnabled = document.createElement("input");
    videoEnabled.type = "checkbox";
    videoEnabled.checked = inputs.referenceVideoEnabled !== false;
    videoEnabled.onchange = () => mutate(() => { ensureInputs(seg).referenceVideoEnabled = videoEnabled.checked; });
    const videoText = document.createElement("span");
    videoText.textContent = "将参考视频作为 H3 动作/镜头参考传入";
    videoToggle.append(videoEnabled, videoText);
    panel.appendChild(videoToggle);

    for (const edge of ["first", "last"]) {
        const config = inputs.frameAnchors[edge] || { enabled: false, source: "video" };
        inputs.frameAnchors[edge] = config;
        const row = document.createElement("div");
        row.className = "mmx-mixed-frame-anchor";
        const title = document.createElement("b");
        title.textContent = edge === "first" ? "首帧绑定（可见帧 0）" : "尾帧绑定（最后一个可见帧）";
        const enabledLabel = document.createElement("label");
        enabledLabel.className = "mmx-mixed-toggle";
        const enabled = document.createElement("input");
        enabled.type = "checkbox";
        enabled.checked = !!config.enabled;
        enabled.onchange = () => mutate(() => { ensureInputs(seg).frameAnchors[edge].enabled = enabled.checked; });
        enabledLabel.append(enabled, document.createTextNode("启用硬绑定"));
        const source = document.createElement("select");
        source.className = "bd-select";
        for (const pair of [["video", "从参考视频抽帧"], ["image", "上传独立图片"], ["anchor", "使用 Anchor Ladder 边界锚点"]]) {
            const option = document.createElement("option");
            option.value = pair[0]; option.textContent = pair[1]; source.appendChild(option);
        }
        source.value = config.source === "image" ? "image" : "video";
        source.onchange = () => mutate(() => { ensureInputs(seg).frameAnchors[edge].source = source.value; });
        row.append(title, enabledLabel, source);

        if (source.value === "anchor") {
            const boundary = document.createElement("select");
            boundary.className = "bd-select";
            for (let index = 0; index <= (segments?.length || 0); index += 1) {
                const option = document.createElement("option");
                option.value = String(index);
                option.textContent = "Anchor 边界 " + (index + 1);
                boundary.appendChild(option);
            }
            const fallback = segmentIndex + (edge === "last" ? 1 : 0);
            boundary.value = String(Math.max(0, Math.min(segments?.length || 0, Number(config.boundaryIndex ?? fallback))));
            boundary.onchange = () => mutate(() => {
                const target = ensureInputs(seg).frameAnchors[edge];
                target.boundaryIndex = Number(boundary.value);
                target.source = "anchor";
            });
            row.appendChild(boundary);
            const note = document.createElement("span");
            note.className = "bd-meta";
            note.textContent = "从对应 Anchor Ladder 边界图像进行 H3 硬帧绑定";
            row.appendChild(note);
        } else if (source.value === "video") {
            const videos = Array.isArray(inputs.referenceVideos) ? inputs.referenceVideos : [];
            const selector = document.createElement("select");
            selector.className = "bd-select";
            videos.forEach((video, index) => {
                const option = document.createElement("option");
                option.value = String(index);
                option.textContent = video?.fileName || video?.videoFile || ("参考视频 " + (index + 1));
                selector.appendChild(option);
            });
            selector.value = String(Math.max(0, Math.min(videos.length - 1, Number(config.videoIndex) || 0)));
            selector.disabled = videos.length === 0;
            selector.onchange = () => mutate(() => { ensureInputs(seg).frameAnchors[edge].videoIndex = Number(selector.value); });
            const time = document.createElement("input");
            time.type = "text";
            time.placeholder = edge === "last" ? "last（原视频真实尾帧）或秒数" : "秒数，例如 0";
            time.value = String(config.timeSec ?? (edge === "last" ? "last" : "0"));
            time.onchange = () => mutate(() => {
                const raw = String(time.value || "").trim().toLowerCase();
                const target = ensureInputs(seg).frameAnchors[edge];
                if (raw === "last") { target.frameIndex = "last"; delete target.timeSec; }
                else { target.timeSec = Math.max(0, Number(raw) || 0); delete target.frameIndex; }
            });
            const extract = button("抽取并预览", async () => {
                const video = videos[Number(selector.value)];
                if (!video) { status?.("请先上传参考视频。", "error"); return; }
                try {
                    const raw = String(time.value || "").trim().toLowerCase();
                    const result = await extractVideoFrame(video, raw === "last" ? { frameIndex: "last" } : { timeSec: Math.max(0, Number(raw) || 0) });
                    mutate(() => {
                        const target = ensureInputs(seg).frameAnchors[edge];
                        target.enabled = true;
                        target.source = "video";
                        target.videoIndex = Number(selector.value);
                        target.image = result;
                        target.sourceVideo = video.videoFile || video.fileName || "";
                        target.sourceVideoAssetId = video.assetId || video.asset_id || "";
                        if (raw === "last") { target.frameIndex = "last"; delete target.timeSec; }
                        else { target.timeSec = Math.max(0, Number(raw) || 0); delete target.frameIndex; }
                    });
                    status?.("已提取原视频帧 " + result.frameIndex + "（" + Number(result.timeSec).toFixed(3) + "s）。", "ok");
                } catch (error) { status?.(error?.message || String(error), "error"); }
            }, { disabled: videos.length === 0 });
            row.append(selector, time, extract);
        } else {
            const choose = button(config.image?.imageFile ? "更换图片" : "上传图片", async () => {
                try {
                    const image = await upload("image");
                    if (!image) return;
                    mutate(() => {
                        const target = ensureInputs(seg).frameAnchors[edge];
                        target.enabled = true; target.source = "image"; target.image = image;
                    });
                } catch (error) { status?.(error?.message || String(error), "error"); }
            });
            row.appendChild(choose);
        }
        if (source.value !== "anchor" && config.image?.imageFile) {
            const preview = document.createElement("img");
            preview.src = viewUrl(config.image);
            preview.alt = edge === "first" ? "首帧绑定预览" : "尾帧绑定预览";
            preview.style.cssText = "width:120px;height:68px;object-fit:contain;background:#111;border:1px solid #444;border-radius:4px";
            row.appendChild(preview);
            const info = document.createElement("span");
            info.className = "bd-meta";
            info.textContent = config.image.frameIndex != null ? ("源帧 " + config.image.frameIndex + " / " + Number(config.image.timeSec || 0).toFixed(3) + "s") : "独立上传图片";
            row.appendChild(info);
        }
        panel.appendChild(row);
    }
    assets.appendChild(panel);
}

function renderReferenceAudioSection(assets, ctx) {
    const { seg, tr } = ctx;
    const items = Array.isArray(ensureInputs(seg).referenceAudios) ? seg.inputs.referenceAudios : [];
    const section = r2vSection(tr("mixed.referenceAudio"), `${items.length}/${MAX_AUDIOS}`);
    const grid = document.createElement("div");
    grid.className = "bd-batch-audios";
    for (let index = 0; index < MAX_AUDIOS; index += 1) grid.appendChild(renderAudioAssetSlot(ctx, "referenceAudios", index));
    section.appendChild(grid);
    assets.appendChild(section);
}

function renderSourceVideoSection(assets, ctx) {
    const { seg, mutate, upload, probeVideo, viewUrl, status, tr } = ctx;
    const inputs = ensureInputs(seg);
    const source = inputs.sourceVideo || null;
    const section = r2vSection(tr("mixed.sourceVideo"), source?.videoFile ? "1/1" : "0/1");
    const grid = document.createElement("div");
    grid.className = "bd-batch-videos";
    const el = document.createElement("div");
    el.className = `bd-batch-video${source?.videoFile ? " has-video" : ""}`;
    const thumb = document.createElement("div");
    thumb.className = "bd-r2v-thumb bd-r2v-thumb-video";
    const meta = document.createElement("div");
    meta.className = "bd-r2v-meta";
    const tag = document.createElement("span");
    tag.className = "tag";
    tag.textContent = tr("mixed.sourceVideo");
    meta.appendChild(tag);
    if (source?.videoFile) {
        const video = document.createElement("video");
        video.src = viewUrl(source);
        video.preload = "metadata";
        video.controls = true;
        video.className = "bd-r2v-media";
        thumb.appendChild(video);
        const x = document.createElement("span");
        x.className = "x";
        x.textContent = "×";
        x.onclick = (event) => {
            event.stopPropagation();
            mutate(() => { delete ensureInputs(seg).sourceVideo; });
        };
        el.appendChild(x);
    } else {
        thumb.textContent = "▶";
        const name = document.createElement("span");
        name.className = "name";
        name.textContent = tr("mixed.uploadSourceVideo");
        meta.appendChild(name);
    }
    el.append(thumb, meta);
    el.onclick = (event) => {
        if (event.target.closest?.("video, .x")) return;
        void (async () => {
            try {
                const descriptor = await upload("video");
                if (!descriptor) return;
                const info = await probeVideo(descriptor.videoFile).catch(() => ({}));
                const duration = Math.max(0.1, Number(info?.duration_sec || info?.duration || 5) || 5);
                descriptor.range = { startSec: 0, endSec: duration };
                descriptor.durationSec = duration;
                mutate(() => { ensureInputs(seg).sourceVideo = descriptor; });
                status?.(tr("mixed.ready"), "ok");
            } catch (error) { status?.(tr("mixed.error", { message: error?.message || error }), "error"); }
        })();
    };
    grid.appendChild(el);
    section.appendChild(grid);
    if (source) {
        const range = document.createElement("div");
        range.className = "bd-fl2v-shot-row mmx-mixed-source-range";
        const startLabel = document.createElement("span");
        startLabel.textContent = tr("mixed.sourceStart");
        const start = document.createElement("input");
        start.type = "number";
        start.min = "0";
        start.step = "0.01";
        start.value = String(source.range?.startSec ?? 0);
        const endLabel = document.createElement("span");
        endLabel.textContent = tr("mixed.sourceEnd");
        const end = document.createElement("input");
        end.type = "number";
        end.min = "0.01";
        end.step = "0.01";
        end.value = String(source.range?.endSec ?? source.durationSec ?? 5);
        const commit = () => mutate(() => {
            const startSec = Math.max(0, Number(start.value) || 0);
            const endSec = Math.max(startSec + 0.01, Number(end.value) || startSec + 0.01);
            ensureInputs(seg).sourceVideo.range = { startSec, endSec };
        });
        start.onchange = commit;
        end.onchange = commit;
        range.append(startLabel, start, endLabel, end);
        section.appendChild(range);
    }
    assets.appendChild(section);
}

function renderR2vLike(container, ctx, { sourceVideo = false } = {}) {
    const { seg, segmentIndex, mutate, onPromptInput, tr } = ctx;
    const card = document.createElement("div");
    card.className = "bd-batch-card bd-batch-r2v mmx-mixed-native-card";
    appendCardHead(card, seg, segmentIndex, mutate, tr);
    const localTitle = document.createElement("div");
    localTitle.className = "bd-r2v-local-title";
    localTitle.textContent = sourceVideo ? tr("mixed.sourceVideo") : tr("mixed.identity");
    card.appendChild(localTitle);
    const body = document.createElement("div");
    body.className = "bd-batch-r2v-body";
    const assets = document.createElement("div");
    assets.className = "bd-batch-r2v-assets";
    const main = document.createElement("div");
    main.className = "bd-batch-r2v-main";
    if (sourceVideo) renderSourceVideoSection(assets, ctx);
    renderPictureSection(assets, ctx);
    if (!sourceVideo) {
        renderReferenceVideoSection(assets, ctx);
        renderFrameAnchorSection(assets, ctx);
    }
    renderReferenceAudioSection(assets, ctx);
    appendPrompt(main, seg, onPromptInput, tr);
    body.append(assets, main);
    card.appendChild(body);
    container.appendChild(card);
}

export function renderMixedNativeModeCard({
    container,
    segment: seg,
    segmentIndex,
    segments,
    mutate,
    upload,
    probeVideo,
    extractVideoFrame,
    viewUrl,
    status,
    onPromptInput,
    tr,
    frameRate = 24,
}) {
    if (!container || !seg) return;
    ensureNativeStyles();
    ensureInputs(seg);
    const ctx = { seg, segmentIndex, segments, mutate, upload, probeVideo, extractVideoFrame, viewUrl, status, onPromptInput, tr, frameRate };
    if (seg.mode === "t2v") renderT2v(container, ctx);
    else if (seg.mode === "i2v") renderI2v(container, ctx);
    else if (seg.mode === "fl2v") renderFl2v(container, ctx);
    else if (seg.mode === "r2v") renderR2vLike(container, ctx, { sourceVideo: false });
    else if (seg.mode === "source_video") renderR2vLike(container, ctx, { sourceVideo: true });
}
