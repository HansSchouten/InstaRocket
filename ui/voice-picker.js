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
  let trigger, target, selected, model, player, variants;
  const choices = new Map();
  const checked = new Set();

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
      <button class="voiceChoice" data-action="chooseVoice" data-key="${key}">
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
      b.setAttribute("aria-pressed", String(variants ? checked.has(b.dataset.key) : b.dataset.key === selected));
    if (!variants) return;
    const groups = [];
    for (const tab of $$('#voicePicker [role="tab"]')) {
      const name = tab.dataset.key;
      const list = voices().filter((v) => v.model === name && checked.has(v.id));
      if (list.length) groups.push(name + " · " + list.map((v) => v.label).join(", "));
    }
    $("#voiceSelection").textContent = groups.join("\n") || "Nog geen stemmen gekozen";
    const apply = $("#voiceApply");
    apply.disabled = !checked.size;
    apply.textContent = checked.size === 1 ? "1 variant in wachtrij" : checked.size + " varianten in wachtrij";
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
    if (!variants) selected = choices.get(name) ?? list[0]?.id ?? "";
    $("#voiceList").innerHTML =
      list.map(row).join("") || '<p class="description">Geen lokale stemmen beschikbaar.</p>';
    $("#voiceList").scrollTop = 0;
    highlight();
    $('#voiceList [aria-pressed="true"]')?.scrollIntoView?.({ block: "nearest" });
  }
  function open(key, batch = null) {
    pause();
    variants = batch;
    target = key;
    trigger = key ? $("#" + key) : null;
    choices.clear();
    checked.clear();
    const active = find(trigger?.value);
    const models = ["Chatterbox", "VoxCPM2", "Piper"].filter((m) => voices().some((v) => v.model === m));
    const initialModel = active?.model || models[0];
    if (trigger) choices.set(initialModel, trigger.value);
    dialog.innerHTML = `<div class="voiceBody">
      <div class="heading"><h2 id="voiceTitle">${variants ? "Stemvarianten" : "Stem kiezen"}</h2>${btn("cancelVoice", "", "close", "flat", "Sluiten")}</div>
      ${variants ? `${variants.source}<p class="description">Elke gekozen stem krijgt een eigen versie. Beeld en timing blijven gelijk.</p>` : ""}
      <div class="voiceTabs" role="tablist" aria-label="Lokaal stemmodel">${models
        .map(
          (m, i) =>
            `<button id="voiceTab${i}" role="tab" data-action="voiceModel" data-key="${esc(m)}" aria-controls="voiceList">${esc(m)}<small>${voices().filter((v) => v.model === m).length}</small></button>`,
        )
        .join("")}</div>
      <div class="voiceColumns"><span>Stem</span><span>Gemaakt in</span></div>
      <div id="voiceList" role="tabpanel"></div>
      ${variants ? '<div id="voiceSelection" aria-live="polite"></div>' : ""}
      <div id="voiceError" role="status"></div>
      <div class="foot">
        ${variants ? "" : `<button class="voiceOff" data-action="chooseVoice" data-key="">${icon("mute")}Geen voice-over</button>`}
        ${btn("cancelVoice", "Annuleren", "", "flat")}
        <button id="voiceApply" data-action="applyVoice" class="primary">Toepassen</button>
      </div>
    </div>`;
    dialog.showModal();
    showModel(initialModel);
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
      const id = b.dataset.key;
      if (variants) {
        if (!checked.delete(id)) checked.add(id);
      } else {
        selected = id;
        choices.set(model, id);
      }
      if (player && player.button.dataset.key !== id) stop();
      highlight();
    } else if (a === "cancelVoice" || a === "applyVoice") {
      if (a === "applyVoice" && variants) {
        if (!checked.size) return true;
        variants.apply([...checked]);
      } else if (a === "applyVoice" && selected !== trigger.value && trigger === $("#" + target)) {
        update(trigger, selected);
        if (target === "voice") setVoice(selected);
      }
      stop();
      dialog.close();
    }
    return true;
  }
  return { field, update, action, label, openVariants: (source, apply) => open(null, { source, apply }) };
}
