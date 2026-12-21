// The interactive editor runs inside a Streamlit v2 component's shadow root.
// Local actions never call the backend model. Only explicit commands cross the bridge.
const projectKey = "instarocket.projectId";

function savedProject() {
  try {
    return globalThis.localStorage?.getItem(projectKey);
  } catch {
    return null;
  }
}

function rememberProject(id) {
  try {
    globalThis.localStorage?.setItem(projectKey, id);
  } catch {
    // The dashboard also works when the browser blocks storage.
  }
}

export default function mount({ parentElement, data, setTriggerValue }) {
  const root = parentElement.querySelector("#ir");
  if (root.studio) {
    root.studio(data, setTriggerValue);
    return;
  }
  if (data.delta) {
    setTriggerValue("event", { id: crypto.randomUUID(), action: "refresh" });
    return;
  }
  // Resolve the saved project before displaying any cards from the default project.
  if (data.workspace && !data.project && (!data.reply?.id || data.reply.action === "refresh")) {
    const saved = savedProject();
    const { projects, project_id } = data.workspace;
    if (saved && saved !== project_id && Object.hasOwn(projects, saved)) {
      setTriggerValue("event", {
        id: crypto.randomUUID(),
        action: "switch_project",
        project_id,
        target_project: saved,
      });
      return;
    }
  }
  const $ = (s) => root.querySelector(s),
    $$ = (s) => [...root.querySelectorAll(s)];
  const paths = {
    pen: "M14 5l5 5m-15 5L16 3q1-1 2 0l3 3q1 1 0 2L9 20l-6 1z",
    mic: "M9 5a3 3 0 016 0v6a3 3 0 01-6 0zM5 10v1a7 7 0 0014 0v-1M12 18v4M9 22h6",
    layers: "M2 7l10-5 10 5-10 5zM2 12l10 5 10-5M2 17l10 5 10-5",
    leaf: "M20 3C15 6 8 3 5 10a7 7 0 0 0 10 9C21 16 21 9 20 3ZM3 21l12-12",
    calendar: "M4 5h16v16H4zM8 3v4m8-4v4M5 10h14m-11 5h3",
    cut: "M4 5h16M8 5v14m-4 0h16M16 5v14M3 9h2m-2 5h2m14-5h2m-2 5h2",
    send: "M21 3 3 10l8 3 3 8 7-18Zm0 0L11 13",
    chart: "M4 20V10m7 10V4m7 16v-7",
    plus: "M12 5v14M5 12h14",
    export: "M12 15V3m-5 5 5-5 5 5M4 14v5a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-5",
    reset: "M3 5v6h6M3 11a9 9 0 1 1 2 7",
    phone: "M7 2h10q2 0 2 2v16q0 2-2 2H7q-2 0-2-2V4q0-2 2-2Zm4 17h2",
    prev: "M5 5v14m14 0L9 12l10-7z",
    next: "M19 5v14M5 5l10 7-10 7z",
    expand: "M9 4H4v5m11-5h5v5M4 15v5h5m6 0h5v-5",
    timeline: "M2 5h20M6 3v4m12-4v4M3 11h7v8H3zm11 0h7v8h-7z",
    undo: "m8 4-5 5 5 5M3 9h11a6 6 0 0 1 6 6v3",
    redo: "m16 4 5 5-5 5m5-5H10a6 6 0 0 0-6 6v3",
    history: "M3 4v6h6M3 10a9 9 0 1 1 2 8m7-11v5l3 2",
    log: "M9 5h12M9 12h12M9 19h12M3 5h1M3 12h1M3 19h1",
    film: "M3 4h18v16H3zM7 4v16M17 4v16M3 9h4m10 0h4M3 15h4m10 0h4",
    music:
      "M9 17V5l11-2v13M9 17a3.5 2.7 0 1 1-7 0 3.5 2.7 0 1 1 7 0M20 16a3.5 2.7 0 1 1-7 0 3.5 2.7 0 1 1 7 0",
    folder: "M3 6q0-2 2-2h5l2 3h7q2 0 2 2v9q0 2-2 2H5q-2 0-2-2z",
    down: "m6 9 6 6 6-6",
    up: "m6 15 6-6 6 6",
    left: "m15 6-6 6 6 6",
    right: "m9 6 6 6-6 6",
    close: "M6 6l12 12M6 18 18 6",
    ai: "M10 3c1.3 6 2 7 8 8-6 1-6.7 2-8 9-1.3-7-2-8-8-9 6-1 6.7-2 8-8Zm9-1v6m-3-3h6m-3 11v5m-2.5-2.5h5",
    web: "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M3 12h18m-9-9q-8 9 0 18 8-9 0-18Z",
    upload: "M4 3h16v18H4zM4 16l5-6 6 7 3-3 2 2M15 7h1",
    check: "m4 12 5 5L20 6",
    cloud: "M19 17a4.5 4.5 0 0 0-1.5-8.8A6 6 0 0 0 6 9a4 4 0 0 0-.5 8M9 16l3 3 6-7",
    audio: "M3 9h4l5-5v16l-5-5H3zM16 8q4 4 0 8m3-11q7 7 0 14",
    mute: "M3 9h4l5-5v16l-5-5H3zM16 9l6 6m-6 0 6-6",
    play: "M7 4v16l13-8Z",
    pause: "M6 5h4v14H6zm8 0h4v14h-4z",
    search: "M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0Zm-2 5.5 5 5",
    sliders: "M3 6h4m4 0h10M3 18h10m4 0h4M7 4h4v4H7zm6 12h4v4h-4Z",
    clock: "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 7v5l4 2",
    info: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M12 11v5m0-9v.25",
    copy: "M9 9h12v12H9zM5 15H3V3h12v2",
    grid: "M3 3h7v7H3zm11 0h7v7h-7zM3 14h7v7H3zm11 0h7v7h-7z",
    remove: "M4 7h16M7 7l1 14h8l1-14M10 4h4m-3 7v6m3-6v6",
    more: "M5 11.35a.65.65 0 1 1 0 1.3.65.65 0 1 1 0-1.3M12 11.35a.65.65 0 1 1 0 1.3.65.65 0 1 1 0-1.3M19 11.35a.65.65 0 1 1 0 1.3.65.65 0 1 1 0-1.3",
  };
  const icon = (n) =>
    `<svg aria-hidden="true" viewBox="0 0 24 24" fill="${["play", "pause", "next", "prev"].includes(n) ? "currentColor" : "none"}" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[n] || paths.upload}"/></svg>`;
  $$("[data-icon]").forEach((el) => (el.innerHTML = icon(el.dataset.icon)));
  const esc = (v) =>
    String(v ?? "").replace(
      /[&<>"']/g,
      (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c],
    );
  const btn = (act, text, symbol = "", type = "secondary", title = "") =>
    `<button data-action="${esc(act)}" class="${type}" ${title ? `title="${esc(title)}" aria-label="${esc(title)}"` : ""}>${symbol ? icon(symbol) : ""}${esc(text)}</button>`;
  const pad = (n) => String(n).padStart(2, "0");
  function tm(t, precise = false) {
    const ticks = precise ? Math.round(t * 100) : Math.floor(t) * 100;
    return pad(Math.floor(ticks / 6000)) + ":" + pad(Math.floor(ticks / 100) % 60)
      + (ticks % 100 ? "," + pad(ticks % 100) : "");
  }
  const seconds = (f) => (f / 30).toLocaleString("nl-NL", { maximumFractionDigits: 2 }) + " s";
  const num = (n) => n.toLocaleString("nl-NL"),
    clone = (x) => JSON.parse(JSON.stringify(x));
  const names = { web: "Webfoto", ai: "AI-beeld", upload: "Eigen foto" };
  let cfg = data,
    send = setTriggerValue,
    doc,
    idx = 0,
    mode = "editor",
    time = 0,
    playing = false,
    muted = false;
  let board = null,
    queue = [],
    pending = null,
    ownJob = null,
    saveTimer,
    pollTimer,
    toastTimer,
    drag = -1;
  let undo = [],
    redo = [],
    images = {},
    audio = null,
    rev,
    changed = false,
    zoomOpen = false,
    previous = "";
  let lastSnapshot = "",
    clock = 0;
  const cur = () => doc.scenes[idx],
    item = (s) => s.file ? cfg.library[s.file] : null;
  const usesMedia = (s) => !!s.file;
  const styleOf = (s) => ({ ...cfg.settings.blueprint?.scenes?.[s.uid - 1], ...s });
  const layouts = { standard: "Titel links", cover: "Grote titel", center: "Gecentreerd",
    quote: "Citaat", caption: "Tekst in kader", clean: "Minimalistisch" };
  const canShowText = (spec) => spec.screen_mode !== "off";
  const labelOf = (s) => (canShowText(styleOf(s)) && s.title) || styleOf(s).name || "Zonder titel";
  function previewLabel(s) {
    if (images["proof" + s.uid]?.still) return "AI-tussenbeeld";
    if (s.file) return s.choice ? "Gekozen beeld" : "Voorlopig beeld";
    return s.source === "graphic" ? "Grafische scène" : "Beeld ontbreekt nog";
  }
  function liveStatus() {
    const job = cfg.queue.find((j) => j.project_id === cfg.workspace.project_id &&
      j.project === cfg.project && ["produce", "build"].includes(j.action));
    const phase = $("#livePhase"), log = $("#liveTools button");
    phase.textContent = job?.state === "running" ? job.message || "Bezig"
      : job?.state === "pending" ? "In wachtrij"
      : job?.state === "failed" ? "Productie mislukt" : "Voorbeeld";
    phase.className = "taskDetail " + (job?.state || "");
    log.hidden = !job;
    if (job) log.dataset.key = job.project_id + "|" + job.id;
  }
  const offset = (i) => doc.scenes.slice(0, i).reduce((a, s) => a + s.frames, 0) / 30;
  const duration = () => offset(doc.scenes.length);
  const view = $("#canvas"),
    ctx = view.getContext("2d");
  const rendered = createRenderPreview(draw, refreshPreviews);
  function toast(msg, bad = false, undoPost = "") {
    const t = $("#toast");
    t.hidden = false;
    t.textContent = msg;
    if (undoPost)
      t.insertAdjacentHTML(
        "beforeend",
        `<button class="link" data-action="restorePost" data-key="${esc(undoPost)}">Ongedaan maken</button>`,
      );
    t.className = bad ? "error" : "";
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => (t.hidden = true), bad || undoPost ? 8000 : 3300);
  }
  function status() {
    $("#musicButton").innerHTML = icon("music") + (doc?.background_music ? "Muziek aan" : "Muziek uit");
    $("#saved").innerHTML = cfg.live_preview ? previewLabel(cur()) :
      changed ? "Opslaan…" : icon("cloud") + "Opgeslagen";
    $("[data-action=undo]").disabled = !undo.length;
    $("[data-action=redo]").disabled = !redo.length;
  }
  function flush() {
    if (cfg.player_open || pending || !queue.length) return;
    pending = queue.shift();
    pending.revision = rev;
    if (backgroundActions.includes(pending.action)) ownJob = pending;
    send("event", pending);
  }
  const backgroundActions = ["image", "text", "search", "render", "script", "revise"];
  const reads = ["post_covers", "post_details", "open_plan", "job_log"];
  const busy = () =>
    !!(pending && !["save", "poll", "refresh", ...reads].includes(pending.action)) ||
    queue.some((cmd) => !reads.includes(cmd.action));
  let spoken = null;
  function navigate(action, params = {}) {
    pause();
    if (changed) emit("save");
    emit(action, params, false);
  }
  const desk = data.workspace
    ? createWorkspace({
        root,
        $,
        $$,
        icon,
        esc,
        btn,
        popup,
        close,
        toast,
        emit,
        navigate,
        pause: () => {
          spoken?.pause();
          pause();
        },
        versionLabel,
        showPlan,
        pad,
        seconds,
        current: () => ({
          cfg,
          doc,
          busy: busy(),
        }),
        open: (project) => navigate("open", { project }),
        setVoice: (voice) => {
          if ((doc.voice || "") === voice) return;
          remember();
          doc.voice = voice;
          $("#listenArea").textContent = "";
          dirty();
        },
        listen: (voice, text) => {
          if (pending?.action === "listen" || queue.some((cmd) => cmd.action === "listen")) {
            toast("Er wordt al een scène ingesproken.");
            return;
          }
          spoken?.pause();
          $("#listenArea").textContent = "Scène wordt lokaal ingesproken…";
          emit("listen", { voice, text }, false);
        },
      })
    : null;
  function emit(action, params = {}, withDraft = true) {
    if (withDraft) clearTimeout(saveTimer);
    const cmd = {
      id: crypto.randomUUID(),
      action,
      project_id: cfg.workspace?.project_id,
      project: cfg.project,
      ...params,
    };
    if (withDraft && doc) cmd.draft = clone(doc);
    if (action === "save") queue = queue.filter((x) => x.action !== "save");
    queue.push(cmd);
    flush();
    return cmd.id;
  }
  function remember() {
    const snapshot = JSON.stringify(doc);
    if (snapshot !== undo.at(-1)) undo.push(snapshot);
    if (undo.length > 60) undo.shift();
    redo = [];
    previous = "";
  }
  function dirty() {
    changed = true;
    rendered.load("");
    status();
    clearTimeout(saveTimer);
    saveTimer = setTimeout(() => emit("save"), 480);
  }
  function undoChange(reverse) {
    const src = reverse ? redo : undo,
      dst = reverse ? undo : redo;
    if (!src.length) return;
    dst.push(JSON.stringify(doc));
    doc = JSON.parse(src.pop());
    idx = Math.min(idx, doc.scenes.length - 1);
    previous = "";
    dirty();
    refresh();
  }
  function photoButton(file, index = idx) {
    const im = cfg.library[file],
      title = im.title || names[im.kind] || file,
      yes = file === doc.scenes[index].file;
    return `<button title="${esc(title.slice(0, 100))}" class="photo ${yes ? "chosen" : ""}" data-action="photo" data-file="${esc(file)}" aria-pressed="${yes}"><img src="${im.src}" alt="${esc(title.slice(0, 80))}">${yes ? '<span class="tick">' + icon("check") + "</span>" : ""}</button>`;
  }
  function rows() {
    $("#count").textContent = doc.scenes.length;
    $("#rows").innerHTML = doc.scenes
      .map(
        (s, i) =>
          `<button class="row ${idx === i ? "chosen" : ""}" data-action="scene" data-i="${i}" draggable="true"><span class="num">${pad(i + 1)}</span><canvas class="sceneThumb" aria-hidden="true"></canvas><span class="text"><b>${esc(labelOf(s))}</b><small>${seconds(s.frames)}</small></span><span class="kind" title="${usesMedia(s) ? names[item(s).kind] : "Grafische scène"}">${icon(usesMedia(s) ? item(s).kind : "layers")}</span></button>`,
      )
      .join("");
  }
  function tracks() {
    $("#length").textContent = seconds(Math.round(duration() * 30));
    $("#end").textContent = tm(duration(), true);
    const minWidth = doc.scenes.length * 112;
    $(".trackbody").style.width = minWidth + "px";
    const ticks = Math.max(root.clientWidth < 700 ? 3 : 6, Math.floor(minWidth / 160));
    $("#ruler").innerHTML = Array.from(
      { length: ticks + 1 },
      (_, i) =>
        `<span style="left:${(100 * i) / ticks}%;transform:translateX(-${i === 0 ? 0 : i === ticks ? 100 : 50}%)">${tm(i * duration() / ticks, duration() < ticks || i === ticks)}</span>`,
    ).join("");
    $("#strip").innerHTML = doc.scenes
      .map(
        (s, i) =>
          `<button draggable="true" class="${idx === i ? "chosen" : ""}" data-action="scene" data-i="${i}" style="flex:${s.frames}" title="${esc(labelOf(s))}"><canvas aria-hidden="true"></canvas><span>${pad(i + 1)} &nbsp; ${esc(labelOf(s))}</span></button>`,
      )
      .join("");
    refreshPreviews();
  }
  async function waveform() {
    const wave = $("#wave"),
      c = wave.getContext("2d");
    c.clearRect(0, 0, wave.width, wave.height);
    if (!cfg.audio) return;
    const url = cfg.audio;
    try {
      const bytes = Uint8Array.from(atob(url.split(",")[1]), (c) => c.charCodeAt(0));
      const context = new OfflineAudioContext(1, 1, 16000);
      const samples = (await context.decodeAudioData(bytes.buffer)).getChannelData(0);
      if (url !== cfg.audio) return;
      c.fillStyle = "#78b7a9";
      for (let x = 0; x < wave.width; x += 6) {
        let max = 0;
        for (
          let i = Math.floor((x * samples.length) / wave.width);
          i < ((x + 6) * samples.length) / wave.width;
          i++
        )
          max = Math.max(max, Math.abs(samples[i] || 0));
        const h = Math.min(31, 2 + max * 39);
        c.fillRect(x, 33 - h, 3, 2 * h);
      }
    } catch {
      c.fillStyle = "#78b7a9";
      c.fillRect(0, 32, wave.width, 2);
    }
  }
  function inspector() {
    const s = cur(),
      meta = item(s);
    if (cfg.live_preview) {
      const fields = [
        ["Scène", labelOf(s)],
        ["Schermtekst", canShowText(s) && [s.kicker, s.title, s.line].filter(Boolean).join("\n")],
        ["Voice-over", doc.voice && s.voice_mode !== "off" && s.narration],
        ["Beeldregie", s.visual],
      ];
      $("#settings").innerHTML = `<div class="heading"><h2>Scène ${pad(idx + 1)}</h2>
        <span class="fine">${seconds(s.frames)}</span></div>` +
        fields.filter(([, value]) => value).map(([label, value]) =>
          `<div class="liveCopy"><h3>${label}</h3><p>${esc(value)}</p></div>`).join("");
      return;
    }
    const hasMedia = usesMedia(s);
    const style = styleOf(s);
    const matches = Object.keys(cfg.library).filter((f) => cfg.library[f].uid === s.uid);
    const recent = matches.filter((f) => cfg.library[f].added).reverse();
    const files = [
      ...new Set([
        s.file,
        ...recent,
        ...matches,
        ...doc.scenes.map((x) => x.file),
        ...Object.keys(cfg.library),
      ]),
    ].filter(Boolean).slice(0, 4);
    $("#settings").innerHTML = `<div class="heading"><h2>Scène ${pad(idx + 1)}</h2><div class="pair">
      ${btn("moveUp", "", "up", "flat", "Naar voren verplaatsen")}${btn("moveDown", "", "down", "flat", "Naar achteren verplaatsen")}${btn("duplicateScene", "", "copy", "flat", "Scène dupliceren")}${btn("remove", "", "remove", "flat", "Scène verwijderen")}</div></div>
      ${desk.select("layout", "Opmaak", layouts, style.layout || "standard")}
      <div class="field"><label for="title">Titel</label>
      <textarea id="title" rows="1" placeholder="Titel van de scène">${esc(s.title)}</textarea></div>
      <div class="field"><label for="line">Ondertitel</label>
      <textarea id="line" rows="2" placeholder="Tekst op het beeld">${esc(s.line)}</textarea></div>
      <div>
      <div class="subhead"><h3>Beeld</h3><div class="pair">${hasMedia ? btn("clearPhoto", "", "remove", "flat", "Afbeelding loskoppelen") : ""}${btn("gallery", "Alle beelden", "grid", "flat")}</div></div>
      <div class="field">${desk.select("shotType", "Productie", {
        base: hasMedia ? "Afbeelding" : "Grafisch", custom: "Vrije AI-productie"
      }, s.source === "custom" ? "custom" : "base")}</div>
      <div class="field" id="customVisual" ${s.source === "custom" ? "" : "hidden"}>
        <label for="visual">Beeldregie</label>
        <textarea id="visual" rows="4" placeholder="Wat moet AI in deze scène maken?">${esc(s.visual || "")}</textarea>
      </div>
      ${(s.references || []).map((r, i) => `<div class="mediaRef">
        ${icon(r.kind === "video" ? "film" : "music")}<span>${esc(r.title || r.page || r.url)}</span>
        <button data-action="removeRef" data-index="${i}" class="flat" title="Bron loskoppelen">${icon("close")}</button></div>`).join("")}
      <div class="pics">${files.map((f) => photoButton(f)).join("")}</div>
      <div class="actions">${btn("image", "AI-beeld", "ai", "aiBtn")}${btn("search", "Zoeken", "search")}${btn("file", "", "export", "secondary", "Foto uploaden")}</div>
      <input type="file" id="file" accept="image/png,image/jpeg,image/webp" hidden>
      </div>
      <div class="flex" style="justify-content:space-between"><span class="flex muted">${hasMedia ? icon(meta.kind) + " " + names[meta.kind] : icon("layers") + (s.source === "custom" ? " Vrije scène" : " Grafische scène")}</span>${btn("text", "Tekst met AI", "ai", "link")}</div>
      <div class="rule"></div>
      <div ${hasMedia ? "" : "hidden"}>
      <button data-action="adjust" class="disclosure"><span class="flex">${icon("sliders")} Beweging en uitsnede</span>${icon(zoomOpen ? "up" : "down")}</button>
      <div ${zoomOpen ? "" : "hidden"} style="margin:12px 0 16px">
        <select id="motion" aria-label="Camerabeweging">${Object.entries({
          auto: "Automatisch",
          in: "Inzoomen",
          out: "Uitzoomen",
          still: "Stilstaand",
        })
          .map(([v, t]) => `<option value="${v}" ${v === s.motion ? "selected" : ""}>${t}</option>`)
          .join("")}</select>
        ${["focus_x", "focus_y"].map((k, j) => `<label for="${k}" style="margin-top:12px">${j ? "Verticaal" : "Horizontaal"} focuspunt</label><input id="${k}" type="range" min="0" max="100" value="${s[k]}">`).join("")}
      </div></div>
      <div class="subhead" style="margin:10px 0 0"><div class="flex">${icon("clock")} Duur</div>
      <div class="flex">${btn("shorter", "−", "", "flat", "Scène inkorten")}<input id="sceneSeconds" type="number" step="any" min="0" value="${+(s.frames / 30).toFixed(4)}" aria-label="Scèneduur in seconden">s${btn("longer", "+", "", "flat", "Scène verlengen")}</div></div>`;
    $("[data-action=moveUp]").disabled = idx === 0;
    $("[data-action=moveDown]").disabled = idx === doc.scenes.length - 1;
    $("[data-action=remove]").disabled = doc.scenes.length === 1;
    $("[data-action=shorter]").disabled = s.frames <= 1;
  }
  function draw() {
    const p = Math.min(1, Math.max(0, ((time - offset(idx)) * 30) / cur().frames));
    $("#now").textContent = tm(time, duration() < 1 || time === duration());
    const fraction = time / duration();
    $("#cursor").style.left = (fraction * 100) + "%";
    const viewport = $(".timeViewport");
    if (viewport.scrollWidth > viewport.clientWidth) {
      const cursor = viewport.scrollWidth * fraction;
      if (cursor < viewport.scrollLeft || cursor > viewport.scrollLeft + viewport.clientWidth)
        viewport.scrollLeft = Math.max(0, cursor - viewport.clientWidth * 0.15);
    }
    paintScene(ctx, idx, p);
  }

  // The player, scene list and filmstrip all paint the same composition.
  let previewFrame = 0;
  function refreshPreviews() {
    if (previewFrame) return;
    previewFrame = requestAnimationFrame(() => {
      previewFrame = 0;
      if (!doc || mode !== "editor" || !root.isConnected) return;
      const thumbs = $$("#rows canvas"), clips = $$("#strip canvas");
      const height = 152, width = Math.max(1, Math.round(height * view.width / view.height));
      const sample = document.createElement("canvas");
      sample.width = width;
      sample.height = height;
      const sampleCtx = sample.getContext("2d");
      const clipHeight = $("#strip").clientHeight || 1;
      const widths = clips.map((c) => c.clientWidth);
      thumbs.forEach((thumb, i) => {
        thumb.width = width;
        thumb.height = height;
        paintScene(thumb.getContext("2d"), i, 0);
        const clip = clips[i];
        if (!clip || !widths[i]) return;
        // Repeat full frames along the time axis, sampling the camera motion.
        clip.height = height;
        clip.width = Math.max(1, Math.min(8192, Math.round(height * widths[i] / clipHeight)));
        const strip = clip.getContext("2d");
        const count = Math.ceil(clip.width / width);
        const left = Math.round((clip.width - count * width) / 2);
        for (let j = 0; j < count; ++j) {
          paintScene(sampleCtx, i, (j + 0.5) / count);
          strip.drawImage(sample, left + j * width, 0);
        }
      });
    });
  }
  new ResizeObserver(refreshPreviews).observe($("#strip"));

  function paintScene(ctx, index, p) {
    if (rendered.paint(ctx, index, ctx.canvas === view ? time : null, playing)) return;
    const W = ctx.canvas.width, H = ctx.canvas.height;
    const s = doc.scenes[index],
      movement = (s.uid - 1) % 6,
      proof = images["proof" + s.uid],
      im = s.file ? images[s.file] : images["bg" + s.uid],
      artwork = images["layer" + s.uid];
    const still = proof?.still && images["still" + s.uid];
    if (still?.naturalWidth) {
      ctx.drawImage(still, 0, 0, W, H);
      return;
    }
    if (!im?.naturalWidth || (proof && !artwork?.naturalWidth)) {
      ctx.fillStyle = "#22242d";
      ctx.fillRect(0, 0, W, H);
      return;
    }
    const u = 0.55 * p + (0.45 * (1 - Math.cos(Math.PI * p))) / 2,
      x = s.focus_x / 100,
      y = s.focus_y / 100;
    let z = [
      1.16 - 0.15 * u,
      1.02 + 0.14 * u,
      1 + 0.19 * u,
      1.125 - 0.11 * u,
      1.01 + 0.13 * u,
      1.19 - 0.14 * u,
    ][movement];
    let a = [x, x, x, 0.88 - 0.69 * u, 0.18 + 0.6 * u, 0.83 - 0.64 * u][movement],
      b = movement === 1 ? 1 - u : y;
    if (s.motion !== "auto") {
      z = s.motion === "still" ? 1 : s.motion === "in" ? 1 + 0.15 * u : 1.15 - 0.15 * u;
      a = x;
      b = y;
    }
    const w = im.naturalWidth,
      h = im.naturalHeight,
      cw = Math.min(w, (h * W) / H),
      ch = Math.min(h, (w * H) / W);
    const xx = Math.max(0, Math.min(w - cw, w * x - cw / 2)) + (cw - cw / z) * a;
    const yy = Math.max(0, Math.min(h - ch, h * y - ch / 2)) + (ch - ch / z) * b;
    ctx.drawImage(im, xx, yy, cw / z, ch / z, 0, 0, W, H);
    if (!proof) return;
    ctx.drawImage(artwork, 0, 0, W, H);
    if (cfg.live_preview && !s.file && s.source !== "graphic" && artwork.width === 1) {
      ctx.fillStyle = "#ffffffb8";
      ctx.textAlign = "center";
      ctx.font = "600 " + Math.min(W, H) * 0.045 + "px system-ui";
      ctx.fillText(labelOf(s), W / 2, H / 2, W * 0.86);
    }
  }
  function pause() {
    rendered.pause();
    playing = false;
    audio?.pause();
    $("#play").innerHTML = icon("play");
  }
  function seek(t) {
    time = Math.max(0, Math.min(t, duration()));
    let j = 0, end = doc.scenes[0].frames;
    while (j < doc.scenes.length - 1 && time >= end / 30) end += doc.scenes[++j].frames;
    if (j !== idx) {
      idx = j;
      previous = "";
      updateScene(false);
      const el = $(".row.chosen");
      el?.scrollIntoView({ block: "nearest" });
    }
    draw();
  }
  function tick() {
    if (!root.isConnected) {
      pause();
      return;
    }
    if (!playing) return;
    seek((performance.now() - clock) / 1000);
    if (time >= duration()) {
      pause();
      return;
    }
    requestAnimationFrame(tick);
  }
  function play() {
    if (playing) {
      pause();
      return;
    }
    if (time >= duration()) seek(0);
    playing = true;
    clock = performance.now() - time * 1000;
    if (audio) {
      audio.currentTime = time;
      audio.play().catch(() => {});
    }
    $("#play").innerHTML = icon("pause");
    tick();
  }
  function updateScene(rebuild = true) {
    if (rebuild) {
      rows();
      tracks();
    } else {
      for (const list of [$("#rows"), $("#strip")]) {
        list.querySelector(".chosen")?.classList.remove("chosen");
        list.children[idx]?.classList.add("chosen");
      }
    }
    inspector();
    status();
    draw();
  }
  function sizeCanvas() {
    if (view.width !== doc.width) view.width = doc.width;
    if (view.height !== doc.height) view.height = doc.height;
    view.style.aspectRatio = view.width + "/" + view.height;
    $("#format").textContent = desk.ratio(view.width, view.height) + " · " + view.width + " × " + view.height;
  }
  function dimensionsField(p) {
    return '<div class="formrow">' + ["width", "height"].map((key, i) =>
      `<div class="field"><label for="frame${key}">${i ? "Hoogte" : "Breedte"} in pixels</label>
      <input id="frame${key}" type="number" step="2" min="2" value="${p[key]}"></div>`).join("") + '</div>';
  }
  function canvasValues() {
    return { width: $("#framewidth").valueAsNumber, height: $("#frameheight").valueAsNumber };
  }
  function refresh() {
    sizeCanvas();
    pause();
    time = offset(idx);
    updateScene();
    if (mode !== "editor") panel(mode);
  }
  function choose(i) {
    pause();
    previous = "";
    idx = Math.max(0, Math.min(doc.scenes.length - 1, i));
    time = offset(idx);
    updateScene(false);
    $(".row.chosen")?.scrollIntoView({ block: "nearest" });
    $(".right").scrollTop = 0;
  }
  function replace(file, which = idx) {
    const scene = doc.scenes[which];
    if (!scene || (file !== null && !cfg.library[file]) || (scene.file === file && scene.source !== "custom")) return;
    pause();
    remember();
    idx = which;
    scene.file = file;
    scene.source = file ? cfg.library[file].kind : "graphic";
    scene.focus_x = scene.focus_y = 50;
    dirty();
    refresh();
  }
  function move(i, j) {
    if (i === j || !doc.scenes[i] || !doc.scenes[j]) return;
    remember();
    doc.scenes.splice(j, 0, doc.scenes.splice(i, 1)[0]);
    idx = j;
    dirty();
    refresh();
  }
  function popup(title, body, foot = "") {
    pause();
    board = null;
    $("#shade").hidden = false;
    $("#modal").innerHTML =
      `<div class="heading"><h2>${esc(title)}</h2>${btn("close", "", "close", "flat", "Sluiten")}</div>${body}${foot ? '<div class="foot">' + foot + "</div>" : ""}`;
    $("#modal").scrollTop = 0;
  }
  function close() {
    board = null;
    if ($("#voicePicker").open) $("#voicePicker").close();
    if ($("#trashConfirm").open) $("#trashConfirm").close();
    $("#shade").hidden = true;
    $("#modal").innerHTML = "";
  }
  function showGallery(files) {
    const list =
      files ||
      [...Object.keys(cfg.library)].sort(
        (a, b) => Number(cfg.library[b].uid === cur().uid) - Number(cfg.library[a].uid === cur().uid),
      );
    popup(
      files ? "Zoekresultaten" : "Alle projectbeelden",
      `<p class="description">Kies een foto voor scène ${pad(idx + 1)}.</p><div class="gallery">${list.map((f) => `<div>${photoButton(f)}<small>${esc(cfg.library[f].author || names[cfg.library[f].kind])}</small></div>`).join("")}</div>`,
    );
  }
  function promptBox(action) {
    const s = cur(),
      shot = cfg.shots[s.uid - 1] || { subject: s.title },
      web = action === "search",
      text = action === "text";
    const value = web
      ? shot.query || s.title
      : text
        ? s.title + " — " + s.line + " · " + shot.subject
        : item(s)?.added && item(s).kind === "ai"
          ? item(s).title
          : shot.subject;
    const desc = web
      ? "Kies een foto, video of geluid voor deze scène."
      : text
        ? "Codex schrijft alleen de titel en ondertitel van deze scène. Je kunt beide daarna aanpassen."
        : "Codex maakt één foto voor deze scène en selecteert die automatisch. De huidige foto blijft in je bibliotheek.";
    popup(
      (web ? "Media zoeken" : text ? "Tekst met AI" : "AI-beeld maken") + " · " + pad(idx + 1),
      `<p class="description">${desc}</p>
       ${web ? '<div class="field"><label for="mediaKind">Mediatype</label><select id="mediaKind"><option value="auto">Automatisch</option><option value="photo">Foto</option><option value="video">Video</option><option value="audio">Audio</option></select></div>' : ""}
       <label for="prompt">${web ? "Wat zoek je?" : text ? "Onderwerp en stijl" : "Wat wil je zien?"}</label>
       <textarea id="prompt" rows="${web ? 2 : 5}">${esc(value)}</textarea>
       ${text ? "" : `<label class="flex" style="margin-top:13px"><input type="checkbox" id="again">${web ? "Opnieuw zoeken bij dezelfde zoekwoorden" : "Ook bij een identieke prompt een nieuwe variant maken"}</label>`}`,
      `<span class="muted">Gebruikt je Codex-abonnement</span>${btn("do-" + action, web ? "Zoeken" : text ? "Schrijf tekst" : "Maak AI-beeld", web ? "search" : "ai", "primary")}`,
    );
  }
  function showPlan(plan, selected = 0) {
    if (!plan) return;
    const locked = plan.read_only;
    const at = (frames) => tm(frames / 30, true);
    const field = (id, label, value, rows = 2) =>
      `<div class="storyField"><label for="${id}">${label}</label>` +
      (locked ? `<p class="storyText">${esc(value || "—")}</p>` :
        `<textarea id="${id}" rows="${rows}">${esc(value)}</textarea>`) + "</div>";
    const steps = [], panes = [];
    function step(badge, label, info, body, preview = "") {
      const i = steps.length;
      steps.push(`<button data-action="storyStep" data-key="${i}" class="sceneStep"
        aria-pressed="${i === selected}" aria-controls="storyPane${i}">
        <span class="sceneIndex">${badge}</span>
        <span class="sceneLabel"><b>${esc(label)}</b><small>${esc(info)}</small>
        <span class="storyExcerpt" id="storyExcerpt${i}">${esc(preview)}</span></span></button>`);
      panes.push(`<section class="storyPane" id="storyPane${i}" ${i === selected ? "" : "hidden"}>${body}</section>`);
    }
    const sources = { custom: "Vrije AI-productie", graphic: "Grafisch", web: "Webfoto", ai: "AI-beeld" };
    const modes = { fixed: "Aan", off: "Uit", ai: "Automatisch" };
    let cursor = 0;
    plan.scenes.forEach((s, i) => {
      const start = cursor;
      cursor += s.frames;
      const name = s.name || s.role || s.subject || "Scène " + pad(i + 1);
      const visible = canShowText(s), spoken = plan.voice && s.voice_mode !== "off";
      const description = s.description ?? (s.source === "ai" ? s.image_prompt : s.query) ?? "";
      const tools = locked ? "" : `<div class="pair">
        ${i ? btn("storyUp", "", "up", "flat", "Naar voren") : ""}
        ${i + 1 < plan.scenes.length ? btn("storyDown", "", "down", "flat", "Naar achteren") : ""}
        ${btn("storyCopy", "", "copy", "flat", "Dupliceren")}
        ${plan.scenes.length > 1 ? btn("storyDelete", "", "remove", "flat", "Verwijderen") : ""}</div>`;
      const options = locked ? "" : `<div class="formrow">
        <div class="field"><label for="storyDuration${i}">Duur (sec.)</label>
        <input type="number" step="any" min="0" id="storyDuration${i}" value="${+(s.frames/30).toFixed(4)}"></div>
        ${desk.select("storyLayout"+i,"Opmaak",layouts,s.layout)}
        ${desk.select("storyKind"+i,"Beeldbron",sources,s.source)}</div>`;
      step(pad(i + 1), name, at(start) + " – " + at(cursor), `
        <div class="cardline"><h3>${esc(s.role || name)}</h3>${tools}</div>
        ${options}
        ${field("storyVisual"+i, "Beeldregie", s.visual, 3)}
        <div id="storyMedia${i}" ${["web", "ai"].includes(s.source) ? "" : "hidden"}>
          ${field("storySource"+i, "Beeldopdracht" + (s.existing ? " · bewaard" : ""), description)}
        </div>
        ${locked ? "" : `<div class="formrow">${desk.select("storyDisplay"+i,"Schermtekst",modes,s.screen_mode)}
          ${desk.select("storySpeech"+i,"Spraak",modes,s.voice_mode)}</div>`}
        ${!locked || visible ? field("storyTitle"+i, "Titel in beeld", s.title) + field("storyLine"+i, "Ondertitel", s.line) : ""}
        ${!locked || spoken ? field("storyVoice"+i, "Voice-over", s.narration, 3) : ""}`,
        (visible && s.title) || (spoken && s.narration) || (visible && s.line) || s.visual);
    });
    const music = plan.background_music ? "Muziek aan" : "Muziek uit";
    step(icon("music"), "Geluid en regie", music, locked
      ? field("", "Achtergrondmuziek", plan.background_music ? plan.music_track || plan.music_prompt || "AI kiest" : "Uit") +
        field("", "AI-regie", plan.finishing)
      : desk.voiceField("storySpeaker", "Voice-over", plan.voice || "") + desk.musicField(plan) + dimensionsField(plan) + desk.finishingField(plan));
    step(icon("send"), "Publicatie", "Caption en hashtags", "<h3>Publicatie</h3>" +
      field("storyCaption", "Caption", plan.caption, 10) + field("storyTags", "Hashtags", plan.hashtags, 3));
    popup(
      "Storyboard · " + plan.title,
      `<div id="storyboard">
        <div class="storyMeta">${esc(plan.blueprint_name || "Vrije opbouw")} · <span id="storyTotal">${at(cursor)}</span> · ${plan.width} × ${plan.height}
          ${locked ? "<span>Alleen lezen</span>" : btn("storyAdd", "Scène toevoegen", "plus", "flat")}
        </div>
        <div class="storySteps" role="group" aria-label="Scènes en instellingen">${steps.join("")}</div>
        ${panes.join("")}
      </div>`,
      locked ? "" : desk.removeButton(plan.name) +
        btn("save_plan", "Opslaan") + btn("build", "Post in wachtrij", "plus", "primary"),
    );
    board = plan;
    $(".storySteps [aria-pressed=true]")?.scrollIntoView({block: "nearest"});
  }
  function readPlan() {
    const scenes = board.scenes.map((s, i) => {
      const get = (key) => $("#story" + key + i).value;
      const frames = Math.round(Number(get("Duration")) * 30);
      return {
        ...s, frames: frames > 0 ? frames : s.frames,
        source: get("Kind"), layout: get("Layout"), description: get("Source"),
        title: get("Title"), line: get("Line"), narration: get("Voice"), visual: get("Visual"),
        voice_mode: get("Speech"), screen_mode: get("Display"),
      };
    });
    return { ...board, ...canvasValues(), scenes, voice: $("#storySpeaker").value, ...desk.musicValues(),
      finishing: $("#finishing").value, caption: $("#storyCaption").value, hashtags: $("#storyTags").value };
  }
  function restructurePlan(action) {
    const plan = readPlan(), rows = plan.scenes;
    let i = Math.min(rows.length - 1, +$(".storySteps [aria-pressed=true]").dataset.key);
    if (action === "storyAdd") rows.splice(++i, 0, {
      index: null, source: "custom", layout: "standard", frames: 120, screen_mode: "ai", voice_mode: "ai",
      title: "", line: "", narration: "", visual: "",
    });
    if (action === "storyCopy") {
      rows.splice(i + 1, 0, clone(rows[i]));
      i++;
    }
    if (action === "storyDelete") rows.splice(i, 1);
    if (action === "storyUp" || action === "storyDown") {
      const [row] = rows.splice(i, 1);
      i += action === "storyUp" ? -1 : 1;
      rows.splice(i, 0, row);
    }
    showPlan(plan, Math.min(i, rows.length - 1));
  }
  function submitPlan(action) {
    if (!board || board.read_only) return;
    if (busy()) return toast("Wacht even tot de vorige opdracht klaar is.");
    const { name, revision, scenes, voice, finishing, caption, hashtags } = readPlan();
    emit(action, { plan: name, plan_revision: revision, scenes, voice, finishing, caption, hashtags, ...canvasValues(),
      ...desk.musicValues() }, false);
  }
  function versionLabel(v) {
    return v === "original"
      ? "Originele video"
      : `${v.slice(6, 8)}-${v.slice(4, 6)}-${v.slice(0, 4)} · ${v.slice(9, 11)}:${v.slice(11, 13)}:${v.slice(13, 15)}`;
  }
  function videos() {
    if (desk) return desk.versions(desk.postById(cfg.project));
    return [...cfg.versions, "original"]
      .map(
        (v, i) =>
          `<button class="option" data-action="video" data-v="${esc(v)}">${icon("play")}<span class="filler">${versionLabel(v)}</span><small>${i === 0 && v !== "original" ? "Nieuwste · " : ""}MP4</small>${icon("right")}</button>`,
      )
      .join("");
  }
  function postText() {
    const web = [],
      ai = [];
    doc.scenes.forEach((s, i) => {
      const m = item(s);
      if (!m) return;
      if (m.kind === "web" && !web.some((line) => line.includes(m.page))) {
        web.push(`${pad(i + 1)} · ${m.title} — ${m.author} · ${m.page} · ${m.license} ${m.license_url}`);
      }
      if (m.kind === "ai") ai.push(i + 1);
    });
    let text = [doc.caption.trim(), doc.hashtags.trim().split(/\s+/).join(" ")].join("\n\n");
    const bits = [];
    if (web.length) bits.push("Foto’s bijgesneden en geanimeerd. Bronnen en licenties", ...web);
    if (doc.background_music && cfg.music_credit) bits.push(cfg.music_credit);
    if (ai.length) bits.push("AI-beeld via Codex in scène " + ai.join(", ") + ".");
    return text + "\n\n" + bits.join("\n");
  }
  function panel(name) {
    mode = name;
    spoken?.pause();
    pause();
    $("#editing").hidden = name !== "editor";
    $("#panel").hidden = name === "editor";
    $$("nav button").forEach((el) => el.classList.toggle("active", el.dataset.action === name));
    if (name === "editor") {
      updateScene();
      return;
    }
    if (name === "empty") {
      $("#panel").innerHTML =
        `<h1>Maak je eerste video</h1><p class="description">Begin met een prompt of ga verder met een storyboard.</p>${btn("new", "Nieuwe video", "plus", "primary")} ${btn("projects", "Projecten", "folder")}`;
      return;
    }
    if (name === "speech") {
      desk.speech(doc);
      return;
    }
    if (name === "post") {
      $("#panel").innerHTML =
        `<div class="cardline"><h1>Publicatie</h1>${desk ? desk.chip(desk.postById(cfg.project)) : ""}</div><div class="block">
        <div class="field"><label for="caption">Caption</label><textarea rows="4" id="caption">${esc(doc.caption)}</textarea></div>
        <div class="field"><label for="hashtags">Hashtags</label><input id="hashtags" value="${esc(doc.hashtags)}"></div>
        <div class="subhead"><h2>Bericht met credits</h2>${btn("copy", "Kopieer bericht", "copy")}</div><div class="credits">${esc(postText())}</div>
        <p class="description">Credits volgen de huidige fotokeuze. Controleer de bronpagina’s en licenties voor publicatie.</p></div>
        <div class="block"><h2>Gerenderde versies</h2>${videos()}</div>${desk?.removeButton(cfg.project) || ""}`;
      return;
    }
    const original = cfg.usage.filter((s) => s.origin),
      studio = cfg.usage.filter((s) => !s.origin);
    const sum = (arr, key) => arr.reduce((x, s) => x + s[key], 0);
    const list = cfg.usage.slice().reverse();
    $("#panel").innerHTML = `<h1>Verbruik</h1><div class="metrics">
      ${[
        ["Originele productie", num(sum(original, "total_tokens")) + " tokens"],
        ["Studio", num(sum(studio, "total_tokens")) + " tokens"],
        ["Totaal", num(sum(list, "total_tokens")) + " tokens"],
        ["API-schatting totaal", "USD " + sum(list, "estimated_usd").toFixed(4)],
      ]
        .map(([label, v]) => `<div class="metric"><small>${label}</small><b>${v}</b></div>`)
        .join("")}</div>
      <div class="block"><h2>Prompts en antwoorden</h2>
      <p class="description">${esc(cfg.settings.model)} · Bedragen zijn een API-vergelijking, inclusief geschatte beelduitvoer. Cache valt binnen de invoer. Ontbrekende metingen zijn uitgesloten.</p>
      <label class="flex"><input type="checkbox" id="showLocal"> Lokale stappen en eerdere pogingen tonen</label>
      ${list
        .map(
          (
            s,
          ) => `<details ${s.model ? "" : 'class="local" hidden'}><summary><span class="summaryLine"><small>${esc(new Date(s.start).toLocaleString("nl-NL"))}</small>${esc(s.name)}${s.status === "error" ? " · Onderbroken" : ""}<span>${s.usage_known ? num(s.total_tokens) : "?"} tokens &nbsp;·&nbsp; $${s.estimated_usd.toFixed(5)}</span></span></summary>
        <p>${s.seconds} s · Invoer ${num(s.input_tokens)} · Cache ${num(s.cached_input_tokens)} · Uitvoer ${num(s.output_tokens)}</p>
        ${s.events.map((e) => `<small>${esc(e.kind)} · ${esc(e.time)}</small><pre>${esc(e.text)}</pre>`).join("")}</details>`,
        )
        .join("")}</div>`;
  }
  function poll(delay = 2300) {
    clearTimeout(pollTimer);
    pollTimer = setTimeout(() => {
      if (!root.isConnected) return;
      if (pending && pending.action !== "job_log") poll();
      else emit("poll", {}, false);
    }, delay);
  }
  function result(res, request) {
    if (res.sources) {
      const links = res.sources.map((source, i) => {
        const url = [source.page, source.url].find((s) => /^https?:\/\//i.test(s));
        if (!url) return "";
        const caption = [source.author, source.license].filter(Boolean).join(" · ");
        return `<a class="sourceResult" target="_blank" rel="noopener noreferrer" href="${esc(url)}">
          <strong>${esc(source.title || url)}</strong><small>${esc(caption || url)}</small></a>
          <button data-reference="${i}" class="secondary">${icon("plus")}Gebruik in scène</button>`;
      });
      popup(res.media_kind === "video" ? "Videobronnen" : "Audiobronnen", links.join(""));
      $("#modal [data-reference]").forEach((button) => {
        button.onclick = () => {
          const index = doc.scenes.findIndex((s) => s.uid === res.uid);
          if (index < 0) return toast("Deze scène is intussen verwijderd.", true);
          const source = res.sources[+button.dataset.reference];
          remember();
          const scene = doc.scenes[index];
          scene.references = [...(scene.references || []), { ...source, kind: res.media_kind }];
          dirty();
          close();
          choose(index);
          toast("Bron toegevoegd. AI verwerkt die bij het renderen.");
        };
      });
      return;
    }
    if (res.lines) {
      if (rev !== cfg.revision || JSON.stringify(request.draft.scenes) !== JSON.stringify(doc.scenes)) {
        popup(
          "Voorstel voor voice-over",
          "<p>De montage is gewijzigd. Je tekst blijft staan.</p><pre>" +
            esc(res.lines.join("\n")) +
            "</pre>",
        );
        return;
      }
      remember();
      doc.voice ||= cfg.settings.voice || defaultPiper(cfg.voices);
      doc.scenes.forEach((s, i) => {
        s.narration = res.lines[i];
        if (s.narration) s.voice_mode = "fixed";
      });
      dirty();
      refresh();
      toast(
        res.cached
          ? "Bewaarde tekst hergebruikt"
          : "Spreektekst toegevoegd. Controleer de zinnen voor het renderen.",
      );
      return;
    }
    if (res.project) {
      emit("open", { project: res.project }, false);
      return;
    }
    if (res.plan) {
      desk?.openPlan(res.plan);
      return;
    }
    if (res.version) {
      toast(
        res.cached
          ? "Versie hergebruikt"
          : request.action === "revise"
            ? "Nieuwe versie klaar · je montage is behouden"
            : "Video klaar",
      );
      if ($("#shade").hidden) popup("Gerenderde versies", videos());
      return;
    }
    const which = doc?.scenes.findIndex((s) => s.uid === res.uid);
    if (which === undefined || which < 0) return;
    const before = request.draft?.scenes.find((s) => s.uid === res.uid);
    const now = doc.scenes[which];
    if (res.copy && (rev !== cfg.revision || before.title !== now.title || before.line !== now.line)) {
      popup(
        "Tekstvoorstel",
        `<p class="description">Deze scène is intussen gewijzigd. Je eigen tekst blijft staan.</p>
        <pre>${esc(res.copy.title)}\n${esc(res.copy.line)}</pre>`,
      );
      return;
    }
    if (res.files) {
      if (res.files.length === 1 && res.action !== "search") {
        if (rev !== cfg.revision || ["file", "focus_x", "focus_y"].some((k) => before[k] !== now[k])) {
          toast("Je hebt intussen iets gewijzigd. Het nieuwe beeld staat bij Alle beelden.");
          return;
        }
        if (res.files[0] !== now.file) replace(res.files[0], which);
        toast(res.cached ? "Bestaand beeld hergebruikt" : "Afbeelding geselecteerd");
      } else {
        choose(which);
        showGallery(res.files);
      }
    }
    if (res.copy) {
      remember();
      Object.assign(doc.scenes[which], res.copy, {screen_mode: "fixed"});
      idx = which;
      dirty();
      refresh();
      toast("Tekst aangepast. Met Ongedaan maken ga je terug.");
    }
  }
  function init() {
    root.classList.toggle("liveMontage", !!cfg.live_preview);
    $("#liveTools").hidden = !cfg.live_preview;
    doc = cfg.draft ? clone(cfg.draft) : null;
    idx = 0;
    time = 0;
    undo = [];
    redo = [];
    changed = false;
    previous = "";
    images = {};
    const name = doc ? cfg.title || labelOf(doc.scenes[0]) : "Projecten";
    $("#projects").innerHTML = "<span>" + esc(name) + "</span>" + icon("down");
    $("#audio").innerHTML = icon(muted ? "mute" : "audio");
    $("#render").disabled = !doc;
    $$("nav button").forEach((b) => (b.disabled = !doc));
    audio?.pause();
    audio = cfg.audio ? new Audio(cfg.audio) : null;
    if (audio) audio.muted = muted;
    spoken?.pause();
    desk?.setup();
    if (!doc) {
      mode = "home";
      if (!desk) panel("empty");
      return;
    }
    sizeCanvas();
    loadImages();
    panel("editor");
    waveform();
    status();
  }
  function loadImages() {
    cfg.proofs?.forEach((proof, i) => {
      const uid = cfg.draft.scenes[i].uid;
      images["proof" + uid] = proof;
      for (const [key, src] of [
        ["bg" + uid, proof.background],
        ["layer" + uid, proof.layer],
        ["still" + uid, proof.still],
      ]) {
        if (!src || images[key]?.src === src) continue;
        const img = new Image();
        images[key] = img;
        img.onload = () => {
          if (doc && cur()?.uid === uid) draw();
          refreshPreviews();
        };
        img.src = src;
      }
    });
    for (const [f, v] of Object.entries(cfg.library)) {
      if (images[f]?.src === v.src || !v.src) continue;
      const im = new Image();
      images[f] = im;
      im.onload = () => {
        if (doc && cur()?.file === f) draw();
        refreshPreviews();
      };
      im.src = v.src;
    }
  }
  function update(data, trigger) {
    send = trigger;
    const first = !lastSnapshot,
      switched =
        !data.delta &&
        (data.reply?.action === "home" ||
          cfg.project !== data.project ||
          cfg.workspace?.project_id !== data.workspace?.project_id);
    if (data.workspace && (first || cfg.workspace?.project_id !== data.workspace.project_id)) {
      rememberProject(data.workspace.project_id);
    }
    const audioChanged = !data.delta && cfg.audio !== data.audio;
    const finished = !switched && !data.delta && cfg.live_preview && !data.live_preview;
    cfg = data.delta ? { ...cfg, ...data } : data;
    if (switched) {
      ownJob = null;
      $("#toast").hidden = true;
      close();
    }
    lastSnapshot = cfg.project || "none";
    const reply = cfg.reply || {},
      job = cfg.job || {};
    if (switched || first || finished) {
      const position = time, resume = playing;
      rev = cfg.revision;
      init();
      if (finished && doc) {
        seek(position);
        if (resume && time < duration()) play();
      }
    } else if (doc && !data.delta) {
      loadImages();
      if (cfg.live_preview) {
        doc = clone(cfg.draft);
        sizeCanvas();
        seek(time);
        updateScene();
      }
      if (audioChanged) {
        audio?.pause();
        audio = cfg.audio ? new Audio(cfg.audio) : null;
        if (audio) {
          audio.muted = muted;
          if (playing) {
            audio.currentTime = time;
            audio.play().catch(() => {});
          }
        }
        waveform();
      }
    }
    else if (!doc && !data.delta && !reply.id) desk?.home();
    if (reply.action === "request_trash") desk?.askTrash(reply.post);
    if (pending && reply.id === pending.id) {
      const command = pending;
      pending = null;
      if (reply.error && reads.includes(command.action)) {
        if (["post_covers", "job_log"].includes(command.action)) desk?.reply(reply, command);
        else toast(reply.error, true);
      } else if (reply.error) {
        if ((command.action === "listen" || queue.some((cmd) => cmd.action === "listen")) && $("#listenArea"))
          $("#listenArea").textContent = "";
        queue = [];
        desk?.cancelRequests();
        if (ownJob?.id === reply.id) ownJob = null;
        if (command.action === "redesign" && $("#bpChange")?.open) {
          $("#bpChangeError").textContent = reply.error;
        } else toast(reply.error, true);
        $("#saved").textContent = "Controleer wijzigingen";
      } else {
        if (command.draft) rev = cfg.revision;
        if (command.draft && JSON.stringify(doc) === JSON.stringify(command.draft)) {
          changed = false;
          status();
        }
        if (reply.selected_draft) {
          close();
          remember();
          doc = clone(reply.selected_draft);
          idx = 0;
          dirty();
          refresh();
          toast("Versie in de montage geladen. Ongedaan maken is mogelijk.");
        }
        if (reply.files) result(reply, command);
        if (reply.wav && mode === "speech" && command.voice === doc.voice) {
          spoken?.pause();
          spoken = new Audio(reply.wav);
          spoken.controls = true;
          if ($("#listenArea")) $("#listenArea").replaceChildren(spoken);
          if (!$("#voicePicker").open)
            spoken.play().catch(() => toast("Druk op afspelen bij het stemvoorbeeld."));
        }
        desk?.reply(reply, command);
        if (reply.action === "save_plan") {
          if (board?.name === command.plan) close();
          if (!cfg.project) desk?.refreshHome();
          toast("Storyboard opgeslagen");
        }
        if (["metadata", "final"].includes(reply.action) && mode === "post") panel("post");
      }
    }
    // Live log reads have their own cadence. Do not postpone the queue's next update.
    if (reply.action === "job_log") {
      flush();
      return;
    }
    desk?.refreshQueue();
    if (cfg.live_preview) liveStatus();
    const waiting = cfg.queue?.some((j) => j.state === "pending" || j.state === "running");
    clearTimeout(pollTimer);
    if (!cfg.player_open && (waiting || job.running || desk?.watching())) poll();
    else if (!cfg.player_open && !cfg.project && cfg.workspace?.trash?.length) {
      // The server owns cleanup. Refresh an idle tab just after the next expiry.
      const expiry = Math.min(...cfg.workspace.trash.map((p) => Date.parse(p.expires_at)));
      const remaining = expiry - Date.now();
      poll(remaining > 0 ? remaining + 500 : 60000);
    }
    $("#progress").hidden = !job.running;
    $("#render").disabled = !!job.running || !doc;
    if (job.running) {
      $("#progress").textContent = job.started
        ? job.message + "  ·  " + Math.max(0, Math.floor(Date.now() / 1000 - job.started)) + " s"
        : "In de wachtrij";
    } else if (job.id && job.id === ownJob?.id) {
      const request = ownJob;
      ownJob = null;
      if (
        !first &&
        !switched &&
        job.project === cfg.project &&
        (!job.project_id || job.project_id === cfg.workspace?.project_id)
      ) {
        if (mode === "home") desk?.refreshHome();
        if (mode === "usage") panel("usage");
        if (job.error) toast(job.error, true);
        else if (job.result) result(job.result, request);
      }
    }
    if (!data.delta) rendered.load(doc && !changed ? cfg.render_preview : "", doc?.scenes);
    flush();
  }
  root.addEventListener("input", (e) => {
    const f = e.target.id;
    const story = board && /^story(Title|Line|Voice|Visual)(\d+)$/.exec(f);
    if (story) {
      const i = story[2];
      const mode = $(story[1] === "Voice" ? "#storySpeech" + i : "#storyDisplay" + i);
      if (mode && story[1] !== "Visual" && e.target.value) mode.value = "fixed";
      $("#storyExcerpt" + i).textContent =
        $("#storyTitle" + i)?.value || $("#storyVoice" + i)?.value || $("#storyLine" + i)?.value || $("#storyVisual" + i).value;
      return;
    }
    if (e.target.classList?.contains("narrate")) {
      if (previous !== f) {
        remember();
        previous = f;
      }
      const row = doc.scenes[+e.target.dataset.i];
      row.narration = e.target.value;
      row.voice_mode = "fixed";
      dirty();
      return;
    }
    if (!["title", "line", "visual", "layout", "motion", "focus_x", "focus_y", "caption", "hashtags"].includes(f)) return;
    if (previous !== f + idx) {
      remember();
      previous = f + idx;
    }
    if (f === "caption" || f === "hashtags") {
      doc[f] = e.target.value;
      $(".credits").textContent = postText();
    } else {
      cur()[f] = f.startsWith("focus") ? Number(e.target.value) : e.target.value;
      if (f === "title" || f === "line") {
        cur().screen_mode = "fixed";
        if (f === "title") {
          $(".row.chosen b").textContent = labelOf(cur());
          const clip = $("#strip .chosen");
          clip.title = labelOf(cur());
          clip.querySelector("span").textContent = pad(idx + 1) + "  " + labelOf(cur());
        }
      }
      draw();
      refreshPreviews();
    }
    dirty();
  });
  root.addEventListener("change", (e) => {
    desk?.change(e);
    if (board && !board.read_only && e.target.id.startsWith("storyKind")) {
      $("#storyMedia" + e.target.id.slice(9)).hidden = !["web", "ai"].includes(e.target.value);
    }
    if (board && !board.read_only && e.target.id.startsWith("storyDuration")) {
      let frames = 0;
      const steps = $(".storySteps .sceneStep");
      for (const [i, row] of readPlan().scenes.entries()) {
        const start = frames;
        frames += row.frames;
        steps[i].querySelector("small").textContent = tm(start / 30, true) + " – " + tm(frames / 30, true);
      }
      $("#storyTotal").textContent = tm(frames / 30, true);
      return;
    }
    if (e.target.id === "shotType") {
      remember();
      cur().source = e.target.value === "custom" ? "custom" : item(cur())?.kind || "graphic";
      dirty();
      refresh();
      return;
    }
    if (e.target.id === "sceneSeconds") {
      const frames = Math.round(e.target.valueAsNumber * 30);
      if (Number.isSafeInteger(frames) && frames >= 1 && frames !== cur().frames) {
        remember();
        cur().frames = frames;
        dirty();
        refresh();
      } else inspector();
      return;
    }
    if (e.target.id === "file" && e.target.files[0]) {
      const file = e.target.files[0];
      const uid = cur().uid,
        reader = new FileReader();
      reader.onload = () => emit("upload", { uid, bytes: reader.result.split(",")[1] });
      reader.readAsDataURL(file);
    }
    if (e.target.id === "showLocal") $$("details.local").forEach((el) => (el.hidden = !e.target.checked));
  });
  root.addEventListener("keydown", (e) => {
    if ($("#trashConfirm").open || $("#voicePicker").open || $("#bpChange")?.open) return;
    if (e.key === "Enter" && !e.isComposing && e.target.id === "groupName") {
      e.preventDefault();
      $("#modal .foot .primary")?.click();
      return;
    }
    if (e.key === "Escape") {
      close();
      $(".stage").classList.remove("large");
    }
    if (["INPUT", "TEXTAREA", "SELECT"].includes(e.target.tagName) || !doc) return;
    if (!cfg.live_preview && e.ctrlKey && e.key === "z") {
      e.preventDefault();
      undoChange(e.shiftKey);
    }
  });
  root.addEventListener("dragstart", (e) => {
    if (cfg.live_preview) {
      e.preventDefault();
      return;
    }
    const b = e.target.closest("button[data-i]");
    if (b) {
      drag = +b.dataset.i;
      e.dataTransfer.setData("text/plain", String(drag));
    }
  });
  root.addEventListener("dragover", (e) => {
    if (drag >= 0) e.preventDefault();
  });
  root.addEventListener("drop", (e) => {
    const b = e.target.closest("[data-action=scene]");
    if (b && drag >= 0) {
      e.preventDefault();
      move(drag, +b.dataset.i);
    }
    drag = -1;
  });
  root.addEventListener("dragend", () => (drag = -1));
  root.addEventListener("click", (e) => {
    if (e.target === $("#trashConfirm") || e.target === $("#voicePicker")) {
      e.target.close();
      return;
    }
    if (e.target === $("#shade")) {
      close();
      return;
    }
    if (e.target === view) {
      play();
      return;
    }
    if (e.target.closest("#ruler,#wave")) {
      pause();
      const r = $(".trackbody").getBoundingClientRect();
      seek(((e.clientX - r.left) * duration()) / r.width);
      return;
    }
    const b = e.target.closest("button[data-action]");
    if (!b || b.disabled) return;
    const a = b.dataset.action;
    if (a === "home") {
      navigate("home");
      return;
    }
    if (desk?.action(a, b)) return;
    if (a === "scene") {
      choose(+b.dataset.i);
      return;
    }
    if (["editor", "speech", "post", "usage"].includes(a)) {
      panel(a);
      return;
    }
    if (board && !board.read_only && ["storyAdd", "storyCopy", "storyDelete", "storyUp", "storyDown"].includes(a)) {
      restructurePlan(a);
      return;
    }
    if (a === "storyStep") {
      const active = +b.dataset.key;
      $$("#storyboard .sceneStep").forEach((el, i) => el.setAttribute("aria-pressed", i === active));
      $$("#storyboard .storyPane").forEach((el, i) => (el.hidden = i !== active));
      b.scrollIntoView?.({ block: "nearest", inline: "nearest" });
      return;
    }
    if (a === "save_plan" || a === "build") {
      submitPlan(a);
      return;
    }
    if (a === "close") {
      close();
      return;
    }
    if (a === "video") {
      close();
      emit("video", { version: b.dataset.v }, false);
      return;
    }
    if (a === "versions") {
      popup("Gerenderde versies", videos());
      return;
    }
    if (a === "undo" || a === "redo") {
      undoChange(a === "redo");
      return;
    }
    if (a === "prev" || a === "next") {
      choose(idx + (a === "next" ? 1 : -1));
      return;
    }
    if (a === "play") {
      play();
      return;
    }
    if (a === "mute") {
      muted = !muted;
      if (audio) audio.muted = muted;
      b.innerHTML = icon(muted ? "mute" : "audio");
      return;
    }
    if (a === "full") {
      $(".stage").classList.toggle("large");
      return;
    }
    if (a === "music" || a === "finishing") {
      const music = a === "music";
      popup(music ? "Muziek" : "AI-regie", music ? desk.musicField(doc) : dimensionsField(doc) + desk.finishingField(doc),
        btn(music ? "saveMusic" : "saveFinishing", "Toepassen", "check", "primary"));
      return;
    }
    if (a === "saveMusic" || a === "saveFinishing") {
      const values = a === "saveMusic" ? desk.musicValues() : { ...canvasValues(), finishing: $("#finishing").value.trim() };
      if (a === "saveFinishing" && [values.width, values.height].some((n) => !(n > 0) || n % 2 !== 0))
        return toast("Kies positieve, even pixelmaten.", true);
      if (Object.entries(values).some(([k, v]) => v !== doc[k])) {
        remember();
        Object.assign(doc, values);
        dirty();
        refresh();
      }
      close();
      return;
    }
    if (a === "removeRef") {
      remember();
      cur().references.splice(+b.dataset.index, 1);
      dirty();
      refresh();
      return;
    }
    if (a === "clearPhoto") return replace(null);
    if (a === "addScene" || a === "duplicateScene") {
      pause();
      remember();
      const uid = doc.scenes.reduce((last, s) => Math.max(last, s.uid), cfg.shots.length) + 1;
      const scene = a === "duplicateScene" ? clone(styleOf(cur())) : {
        file: null, source: "graphic", title: "", line: "", narration: "", focus_x: 50, focus_y: 50,
        frames: cur().frames, motion: "auto", layout: "standard",
      };
      doc.scenes.splice(++idx, 0, { ...scene, uid });
      dirty();
      refresh();
      choose(idx);
      return;
    }
    if (a === "gallery") {
      showGallery();
      return;
    }
    if (a === "photo") {
      close();
      replace(b.dataset.file);
      return;
    }
    if (a === "file") {
      $("#file").click();
      return;
    }
    if (a === "moveUp" || a === "moveDown") {
      move(idx, idx + (a === "moveUp" ? -1 : 1));
      return;
    }
    if (a === "remove") {
      if (doc.scenes.length === 1) return;
      remember();
      doc.scenes.splice(idx, 1);
      idx = Math.min(idx, doc.scenes.length - 1);
      dirty();
      refresh();
      toast("Scène verwijderd uit het concept. Ongedaan maken is mogelijk.");
      return;
    }
    if (a === "shorter" || a === "longer") {
      const frames = Math.max(1, cur().frames + (a === "shorter" ? -15 : 15));
      if (frames === cur().frames) return;
      remember();
      cur().frames = frames;
      dirty();
      refresh();
      return;
    }
    if (a === "adjust") {
      zoomOpen = !zoomOpen;
      inspector();
      if (zoomOpen) $(".right").scrollTop = $(".right").scrollHeight;
      return;
    }
    if (a === "restore") {
      popup(
        "Origineel herstellen",
        '<p class="description">Zet de scènes en publicatietekst van je concept terug. Je bewaarde versies blijven beschikbaar.</p>',
        btn("close", "Annuleren") + btn("confirm", "Herstellen", "reset", "primary"),
      );
      return;
    }
    if (a === "confirm") {
      close();
      remember();
      doc = clone(cfg.defaults);
      idx = 0;
      dirty();
      refresh();
      return;
    }
    if (a === "copy") {
      navigator.clipboard
        .writeText(postText())
        .then(() => toast("Bericht gekopieerd"))
        .catch(() => toast("Selecteer en kopieer de tekst handmatig.", true));
      return;
    }
    if (["image", "text", "search"].includes(a)) {
      promptBox(a);
      return;
    }
    if (
      cfg.job?.running ||
      queue.some((q) => backgroundActions.includes(q.action)) ||
      backgroundActions.includes(pending?.action)
    ) {
      toast("Wacht tot de lopende taak klaar is.");
      return;
    }
    if (a.startsWith("do-")) {
      const prompt = $("#prompt").value.trim();
      if (!prompt) {
        toast("Vul eerst een omschrijving in.");
        return;
      }
      emit(a.slice(3), {
        uid: cur().uid, prompt, again: !!$("#again")?.checked,
        ...(a === "do-search" && { media_kind: $("#mediaKind").value }),
      });
      close();
      return;
    }
    if (a === "render") {
      spoken?.pause();
      pause();
      emit("render");
      toast("Render aangevraagd");
      return;
    }
  });
  root.studio = update;
  update(data, setTriggerValue);
  // Reveal the resolved route once, never the default editor markup on first paint.
  $("#startup").hidden = true;
  $("header").hidden = false;
  $("main").hidden = false;
  root.ariaBusy = "false";
}
