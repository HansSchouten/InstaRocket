import assert from "node:assert/strict";
import test from "node:test";

import { fixture } from "./component.mjs";

const voices = [
  ["nl_NL-pim-medium", "Pim", "Piper", "Nederlands", 0.382],
  ["en_voxcpm2-sophie", "Sophie", "VoxCPM2", "Engels", 23.41],
  ["nl_voxcpm2-daan", "Daan", "VoxCPM2", "Nederlands", 25.89],
  ["en_chatterbox-default", "Standaard", "Chatterbox", "Engels", null],
].map(([id, label, model, language, seconds]) => ({
  id,
  label,
  model,
  language,
  seconds,
  demo: seconds === null ? "" : "data:audio/mpeg;base64," + label,
}));

const [pim, sophie, daan, standard] = voices;
const overview = (t) => fixture(t, { project: "", draft: null, voices });

test("one picker for post types, ideas and blueprints, preserving the underlying form", (t) => {
  const ui = overview(t);
  const dialog = ui.get("#voicePicker");
  for (const [action, key] of [["editGroup", "first"], ["new"], ["editType", "bird"]]) {
    ui.action(action, key);
    const form = ui.get("#modal").innerHTML;
    assert.match(form, /<button [^>]+id="speaker"[^>]+data-action="pickVoice"/);
    assert.doesNotMatch(form, /<select id="speaker"/);
    assert.match(form, /Pim<\/span><small>Piper/);
    const trigger = ui.get("#speaker");
    trigger.value = pim.id;
    ui.action("pickVoice", "speaker");
    assert.equal(dialog.open, true);
    assert.doesNotMatch(dialog.innerHTML, /voiceExample|Hallo daar|Hi there/);
    assert.match(dialog.innerHTML, /Gemaakt in/);
    assert.doesNotMatch(dialog.innerHTML, /exclusief het laden van het model/);
    assert.match(dialog.innerHTML, /Chatterbox[\s\S]*VoxCPM2[\s\S]*Piper/);
    assert.match(ui.get("#voiceList").innerHTML, /Pim[\s\S]*0,38 s/);
    assert.doesNotMatch(ui.get("#voiceList").innerHTML, /Sophie/);
    ui.action("voiceModel", "VoxCPM2");
    assert.match(ui.get("#voiceList").innerHTML, /Sophie[\s\S]*23,4 s[\s\S]*Daan/);
    ui.action("chooseVoice", sophie.id);
    assert.equal(trigger.value, pim.id);
    ui.handlers.keydown({ key: "Escape" });
    ui.action("cancelVoice");
    assert.equal(dialog.open, false);
    assert.equal(ui.get("#modal").innerHTML, form);
    assert.equal(trigger.value, pim.id);
    ui.action("close");
  }
  assert.deepEqual(ui.sent, []);
});

test("switching tabs proposes each model's first voice and preserves manual picks until apply", (t) => {
  const lessac = { ...pim, id: "en_US-lessac-medium", label: "Lessac" };
  const oliver = { ...sophie, id: "en_voxcpm2-oliver", label: "Oliver" };
  const ui = fixture(t, { project: "", draft: null, voices: [standard, oliver, lessac, ...voices.slice(0, 3)] });
  ui.action("new");
  assert.match(ui.get("#modal").innerHTML, /Lessac<\/span><small>Piper/);
  const trigger = ui.get("#speaker");
  trigger.value = "";
  ui.action("pickVoice", "speaker");
  assert.match(ui.get("#voiceList").innerHTML, /Standaard/);
  ui.action("voiceModel", "Piper");
  assert.match(ui.get("#voiceList").innerHTML, /aria-pressed="true">\s*<span>Lessac/);
  ui.action("chooseVoice", pim.id);
  ui.action("voiceModel", "VoxCPM2");
  assert.match(ui.get("#voiceList").innerHTML, /aria-pressed="true">\s*<span>Oliver/);
  ui.action("voiceModel", "Piper");
  assert.match(ui.get("#voiceList").innerHTML, /aria-pressed="true">\s*<span>Pim/);
  ui.action("voiceModel", "VoxCPM2");
  assert.equal(trigger.value, "");
  ui.action("applyVoice");
  assert.equal(trigger.value, oliver.id);
  assert.deepEqual(ui.sent, []);
});

test("applied model and voice flow into the blueprint without touching its parent post", (t) => {
  const ui = fixture(t, { voices });
  ui.action("capture");
  ui.action("pickVoice", "speaker");
  ui.action("voiceModel", "Chatterbox");
  assert.match(ui.get("#voiceList").innerHTML, /Geen opname voor Standaard[^>]*disabled/);
  assert.match(ui.get("#voiceList").innerHTML, /class="voiceTime">—/);
  ui.action("chooseVoice", standard.id);
  ui.action("applyVoice");
  assert.match(ui.get("#speaker").innerHTML, /Standaard[\s\S]*Chatterbox/);
  ui.action("saveType");
  assert.equal(ui.sent[0].voice, standard.id);
  assert.equal(ui.sent[0].draft.voice, undefined);
});

test("arrow keys cycle through the model tabs without changing the saved voice", (t) => {
  const ui = overview(t);
  const query = ui.root.querySelectorAll;
  let active;
  const tabs = [standard.model, sophie.model, pim.model].map((key) => ({
    dataset: { action: "voiceModel", key },
    focus() {
      active = this;
    },
    setAttribute() {},
  }));
  ui.root.querySelectorAll = (selector) =>
    selector === '#voicePicker [role="tab"]' ? tabs : query(selector);
  ui.action("new");
  ui.get("#speaker").value = pim.id;
  ui.action("pickVoice", "speaker");
  assert.equal(active, tabs[2]);
  const press = (key) => ui.get("#voicePicker").onkeydown({ target: active, key, preventDefault() {} });
  press("ArrowRight");
  assert.equal(active, tabs[0]);
  assert.match(ui.get("#voiceList").innerHTML, /Standaard/);
  press("ArrowLeft");
  assert.equal(active, tabs[2]);
  assert.equal(ui.get("#voiceApply").disabled, true);
  assert.equal(ui.get("#speaker").value, pim.id);
  assert.deepEqual(ui.sent, []);
});

test("scene playback uses the selected voice and the editor can undo and disable speech", (t) => {
  const ui = fixture(t, { voices });
  ui.action("speech");
  assert.match(ui.get("#panel").innerHTML, /id="voice"[\s\S]*Geen voice-over/);
  ui.handlers.input({
    target: { id: "line0", value: "Hello!", dataset: { i: 0 }, classList: { contains: () => true } },
  });
  ui.action("pickVoice", "voice");
  ui.action("voiceModel", "VoxCPM2");
  ui.action("chooseVoice", sophie.id);
  ui.action("applyVoice");
  assert.match(ui.get("#voice").innerHTML, /Sophie[\s\S]*VoxCPM2/);
  ui.action("undo");
  assert.match(ui.get("#panel").innerHTML, /Geen voice-over/);
  ui.action("redo");
  assert.match(ui.get("#panel").innerHTML, /Sophie/);
  ui.action("hear", 0);
  ui.action("hear", 0);
  assert.equal(ui.sent.length, 1);
  assert.equal(ui.sent[0].action, "listen");
  assert.equal(ui.sent[0].voice, sophie.id);
  assert.equal(ui.sent[0].text, "Hello!");
  ui.action("pickVoice", "voice");
  ui.action("chooseVoice", "");
  ui.action("applyVoice");
  ui.update({ reply: { id: ui.sent[0].id, wav: "stale" } });
  assert.match(ui.get("#voice").innerHTML, /Geen voice-over/);
  ui.action("render");
  assert.equal(ui.sent[1].draft.voice, "");
  assert.equal(ui.sent[1].draft.scenes[0].narration, "Hello!");
});

test("samples play locally, one at a time, and stop on changing model or closing", (t) => {
  const ui = overview(t);
  const recordings = [];
  const original = globalThis.Audio;
  globalThis.Audio = class {
    constructor(src) {
      this.src = src;
      recordings.push(this);
    }
    async play() {
      this.playing = true;
    }
    pause() {
      this.playing = false;
    }
  };
  t.after(() => {
    if (original) globalThis.Audio = original;
    else delete globalThis.Audio;
  });
  function demo(key) {
    const button = ui.get("#" + key);
    button.dataset = { action: "playVoice", key };
    ui.handlers.click({ target: { closest: (selector) => selector === "button[data-action]" && button } });
  }
  ui.action("new");
  ui.get("#speaker").value = sophie.id;
  ui.action("pickVoice", "speaker");
  assert.match(ui.get("#voiceList").innerHTML, /Sophie/);
  demo(sophie.id);
  assert.equal(recordings[0].src, sophie.demo);
  assert.ok(recordings[0].playing);
  demo(daan.id);
  assert.equal(recordings[1].src, daan.demo);
  assert.equal(recordings[0].playing, false);
  assert.equal(recordings[1].playing, true);
  ui.action("voiceModel", "Piper");
  assert.equal(recordings[1].playing, false);
  demo(pim.id);
  ui.action("cancelVoice");
  assert.equal(recordings[2].playing, false);
  ui.action("pickVoice", "speaker");
  demo(sophie.id);
  const dialog = ui.get("#voicePicker");
  dialog.onclose();
  assert.equal(recordings[3].playing, true);
  dialog.close();
  dialog.onclose();
  assert.equal(recordings[3].playing, false);
  assert.equal(ui.get("#speaker").value, sophie.id);
  assert.deepEqual(ui.sent, []);
});
