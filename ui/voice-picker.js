function defaultPiper(voices) {
  return voices?.find((v) => v.model === "Piper")?.id ?? "";
}

// One native dialog serves both the montage and the forms in #modal.
// Previewing a recording never edits the draft or makes a synthesis request.
function createVoicePicker({ $, $$, icon, esc, btn, voices, setVoice, pause }) {
  const dialog = $("#voicePicker");
  const find = (id) => voices().find((v) => v.id === id);
  function label(id, withModel = false) {
    const voice = find(id);
    if (!voice) return id || "Geen voice-over";
    return withModel ? `${voice.model} · ${voice.label}` : voice.label;
  }
  let trigger, target, selected, model, player;
  const choices = new Map();

  function summary(id) {
    const voice = find(id);
    return `${icon(id ? "mic" : "mute")}<span>${esc(label(id))}</span>${voice ? `<small>${esc(voice.model)}</small>` : ""}${icon("right")}`;
  }
  function field(key, title, id) {
    return `<div class="field"><label id="${key}Label" for="${key}">${title}</label>
      <button type="button" class="voiceTrigger" id="${key}" value="${esc(id)}" data-action="pickVoice" data-key="${key}"
        aria-labelledby="${key}Label ${key}" aria-haspopup="dialog" aria-controls="voicePicker">${summary(id)}</button></div>`;
  }
  function update(button, id) {
    button.value = id;
    button.innerHTML = summary(id);
  }

  function timing(seconds) {
    if (!Number.isFinite(seconds)) return "—";
    const decimals = seconds < 1 ? 2 : 1;
    return (
      seconds.toLocaleString("nl-NL", { minimumFractionDigits: decimals, maximumFractionDigits: decimals }) +
      " s"
    );
  }
  function row(v) {
    const key = esc(v.id);
    const title = esc(v.demo ? "Beluister " + v.label : "Geen opname voor " + v.label);
    return `<div class="voiceRow">
      <button class="voicePlay" data-action="playVoice" data-key="${key}" aria-label="${title}" title="${title}" aria-pressed="false" ${v.demo ? "" : "disabled"}>${icon("play")}</button>
      <button class="voiceChoice" data-action="chooseVoice" data-key="${key}" aria-pressed="${v.id === selected}">
        <span>${esc(v.label)}<small>${esc(v.language)}</small></span>
        <span class="voiceTime">${timing(v.seconds)}</span>${icon("check")}
      </button>
    </div>`;
  }

  function stop() {
    if (!player) return;
    player.audio.pause();
    player.button.innerHTML = icon("play");
    player.button.setAttribute("aria-pressed", "false");
    player = null;
  }
  function play(button) {
    const again = player?.button.dataset.key === button.dataset.key;
    stop();
    const voice = find(button.dataset.key);
    if (again || !voice?.demo) return;
    const audio = new Audio(voice.demo);
    player = { audio, button };
    $("#voiceError").textContent = "";
    button.innerHTML = icon("pause");
    button.setAttribute("aria-pressed", "true");
    audio.onended = () => {
      if (player?.audio === audio) stop();
    };
    audio.play().catch(() => {
      if (player?.audio !== audio) return;
      stop();
      $("#voiceError").textContent = "Deze opname kon niet worden afgespeeld.";
    });
  }

  function highlight() {
    for (const b of $$('#voicePicker [data-action="chooseVoice"]'))
      b.setAttribute("aria-pressed", String(b.dataset.key === selected));
    $("#voiceApply").disabled = selected === trigger.value;
  }
  function showModel(name) {
    stop();
    model = name;
    $("#voiceError").textContent = "";
    for (const tab of $$('#voicePicker [role="tab"]')) {
      const active = tab.dataset.key === name;
      tab.tabIndex = active ? 0 : -1;
      tab.setAttribute("aria-selected", String(active));
      if (active) {
        $("#voiceList").setAttribute("aria-labelledby", tab.id);
        tab.focus({ preventScroll: true });
      }
    }
    const list = voices().filter((v) => v.model === name);
    selected = choices.get(name) ?? list[0]?.id ?? "";
    $("#voiceList").innerHTML =
      list.map(row).join("") || '<p class="description">Geen lokale stemmen beschikbaar.</p>';
    $("#voiceList").scrollTop = 0;
    highlight();
    $('#voiceList [aria-pressed="true"]')?.scrollIntoView?.({ block: "nearest" });
  }
  function open(key) {
    pause();
    target = key;
    trigger = $("#" + key);
    choices.clear();
    const active = find(trigger.value);
    if (active) choices.set(active.model, active.id);
    const models = ["Chatterbox", "VoxCPM2", "Piper"].filter((m) => voices().some((v) => v.model === m));
    dialog.innerHTML = `<div class="voiceBody">
      <div class="heading"><h2 id="voiceTitle">Stem kiezen</h2>${btn("cancelVoice", "", "close", "flat", "Sluiten")}</div>
      <div class="voiceTabs" role="tablist" aria-label="Lokaal stemmodel">${models
        .map(
          (m, i) =>
            `<button id="voiceTab${i}" role="tab" data-action="voiceModel" data-key="${esc(m)}" aria-controls="voiceList">${esc(m)}<small>${voices().filter((v) => v.model === m).length}</small></button>`,
        )
        .join("")}</div>
      <div class="voiceColumns"><span>Stem</span><span>Gemaakt in</span></div>
      <div id="voiceList" role="tabpanel"></div>
      <div id="voiceError" role="status"></div>
      <div class="foot">
        <button class="voiceOff" data-action="chooseVoice" data-key="">${icon("mute")}Geen voice-over</button>
        ${btn("cancelVoice", "Annuleren", "", "flat")}
        <button id="voiceApply" data-action="applyVoice" class="primary">Toepassen</button>
      </div>
    </div>`;
    dialog.showModal();
    showModel(active?.model || models[0]);
  }
  dialog.onclose = () => {
    // A previous close event can arrive just after the picker has reopened.
    if (!dialog.open) stop();
  };
  dialog.onkeydown = (e) => {
    if (e.target.dataset.action !== "voiceModel") return;
    const tabs = $$('#voicePicker [role="tab"]');
    const i = tabs.indexOf(e.target);
    const next = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: tabs.length - 1 }[e.key];
    if (next === undefined) return;
    e.preventDefault();
    showModel(tabs[(next + tabs.length) % tabs.length].dataset.key);
  };
  function action(a, b) {
    if (a === "pickVoice") open(b.dataset.key);
    else if (!dialog.open) return false;
    else if (a === "voiceModel") showModel(b.dataset.key);
    else if (a === "playVoice") play(b);
    else if (a === "chooseVoice") {
      selected = b.dataset.key;
      choices.set(model, selected);
      if (player && player.button.dataset.key !== selected) stop();
      highlight();
    } else if (a === "cancelVoice" || a === "applyVoice") {
      if (a === "applyVoice" && !$("#voiceApply").disabled && trigger === $("#" + target)) {
        update(trigger, selected);
        if (target === "voice") setVoice(selected);
      }
      stop();
      dialog.close();
    }
    return true;
  }
  return { field, update, action, label };
}
