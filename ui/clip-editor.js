// A selection is a half-open range on the movie clock. It can cross any number of cuts.
function createClipEditor({ $, icon, esc, btn, tm, pad, seconds, emit, pause, seek,
                            toast, current, setPhoto, rendered, remove }) {
  const frame = t => Math.round(t * 30);
  const stamp = f => tm(f / 30, true);
  let interaction, range, geometry, shots = [], published = [], scans = [], scanning = false;
  const results = new Map();

  function bars() {
    const { cfg, total, scenes } = current();
    const clips = (cfg.clips || []).filter(c => !c.base);
    const layout = scenes.map(s => s.uid + ":" + s.frames).join(",");
    if (geometry !== layout) {
      range = null;
      published = scans = [];
      geometry = layout;
      const keep = new Set(scenes.map(s => s.uid));
      for (const uid of drafts.keys()) if (!keep.has(uid)) drafts.delete(uid);
      showShots();
    }
    highlight();
    const tape = $("#coverage");
    if (!total) return;
    const geom = c => {
      const start = Math.max(0, c.start), stop = Math.min(total, c.end);
      return `left:${start * 100 / total}%;width:${Math.max(0, stop - start) * 100 / total}%`;
    };
    tape.innerHTML = clips.map(c =>
      `<i class="${c.kind}${c.fragment ? " edited" : ""}" style="${geom(c)}"></i>`).join("");
    const pending = cfg.queue.find(j => j.action === "fragment" && j.project === cfg.project &&
      j.project_id === cfg.workspace.project_id && j.state === "running");
    if (pending) tape.insertAdjacentHTML("beforeend",
      `<i class="processing" style="${geom({ start: pending.start_frame / 30, end: pending.end_frame / 30 })}"></i>`);
    const status = $("#coverageText");
    status.textContent = "";
    if (!cfg.live_preview) return;
    const spans = clips.filter(c => c.kind === "video").sort((a,b) => a.start - b.start);
    let covered = 0, to = 0;
    for (const span of spans) {
      const end = Math.min(total, span.end);
      covered += Math.max(0, end - Math.max(to, span.start));
      to = Math.max(to, end);
    }
    if (covered) status.textContent = tm(covered, covered < 1) + " video beschikbaar";
  }

  function highlight(bounds = range) {
    const mark = $("#rangeMark");
    mark.hidden = !bounds;
    if (!bounds) return;
    const total = frame(current().total);
    mark.style.left = 100 * bounds.a / total + "%";
    mark.style.width = 100 * (bounds.b - bounds.a) / total + "%";
  }

  // Match the player's visible spans. A source may appear at several different
  // timeline positions, and an overlay can cover just part of a previous shot.
  function syncShots() {
    const { cfg, scenes, total } = current();
    if (scenes.some((s,i) => s.uid !== cfg.draft.scenes[i]?.uid || s.frames !== cfg.draft.scenes[i]?.frames)
        || scenes.length !== cfg.draft.scenes.length) return;
    published = (cfg.markers || []).map(c => ({
      a: Math.max(0, frame(c.start)), b: Math.min(frame(total), frame(c.end)), label: c.label,
    })).filter(c => c.a < c.b);
    const edges = new Set(published.flatMap(c => [c.a, c.b]));
    let at = 0;
    for (const scene of scenes) edges.add(at += scene.frames);
    const cuts = [...edges].sort((a,b) => a-b);
    scans = [];
    for (const {clip,start,end} of rendered.videoSpans()) {
      const shift = frame(clip.start) - frame(clip.offset || 0);
      let a = frame(start);
      for (const b of [...cuts.filter(t => t > a && t < frame(end)), frame(end)]) {
        if (b - a >= 2 && !published.some(c => c.a <= a && b <= c.b)) {
          const url = `${clip.src}/shots?start=${a-shift}&end=${b-shift}`;
          scans.push({url, shift, a, b});
        }
        a = b;
      }
    }
    const used = new Set(scans.map(s => s.url));
    for (const url of results.keys()) if (!used.has(url)) results.delete(url);
    showShots();
    scanNext();
  }

  // This request does not go through Streamlit, so edits, saves and playback
  // continue independently. Prefer the visible shot and scan one range at a time.
  async function scanNext() {
    if (scanning || !scans.length || !$("#shotTrack").isConnected) return;
    const at = frame(current().time);
    const waiting = scans.filter(s => !results.has(s.url));
    const next = waiting.find(s => s.a <= at && at < s.b) || waiting[0];
    if (!next) return;
    scanning = true;
    let items = [];
    try {
      const response = await fetch(next.url);
      if (response.ok) items = await response.json();
    } catch {
      // A preview can be replaced while its source is being scanned.
    } finally {
      scanning = false;
    }
    if (scans.some(s => s.url === next.url)) {
      results.set(next.url, items);
      if (items.length) showShots();
    }
    scanNext();
  }

  function showShots() {
    const full = frame(current().total);
    const estimated = scans.flatMap(({url,shift}) => (results.get(url) || []).map(c => ({
      a: frame(c.start) + shift, b: frame(c.end) + shift,
    })));
    shots = [...published, ...estimated].sort((a,b) => a.a - b.a);
    if (range?.shot) {
      range.shot = shots.findIndex(s => s.a === range.a && s.b === range.b) + 1;
      $("#clipHeading h2").textContent = range.shot ? "Shot " + pad(range.shot) : "Tijdvak";
    }
    $("#shotTrack").innerHTML = shots.map(({a,b,label}, i) => {
      const title = "Shot " + pad(i + 1) + (label ? " · " + label : "") + " · " + stamp(a) + " – " + stamp(b);
      return `<button data-action="pickShot" data-shot="${i}" title="${esc(title)}" aria-label="${esc(title)}"
        style="left:${a * 100 / full}%;width:${(b-a) * 100 / full}%"></button>`;
    }).join("");
  }

  function select(a,b,shot) {
    pause();
    range = {a, b, shot};
    seek(a / 30);
    range.uid = current().scene.uid;
    render();
    $(".right").scrollTop = 0;
  }

  const brief = $("#rangeBrief"), submit = $("[data-action=applyRange]");
  const drafts = new Map();
  let active, submitted;
  function update() {
    submit.disabled = !brief.value.trim() || !!submitted;
  }
  brief.oninput = () => {
    active.prompt = brief.value;
    update();
  };
  brief.onkeydown = e => {
    if ((e.ctrlKey || e.metaKey) && e.key === "Enter" && !e.isComposing) {
      e.preventDefault();
      submit.click();
    }
  };
  function draftFor(uid) {
    if (!drafts.has(uid)) drafts.set(uid, { prompt: "", media: [] });
    return drafts.get(uid);
  }
  function attachments() {
    const { cfg } = current();
    $("#clipAttachments").innerHTML = active.media.map((ref,i) => {
      const photo = cfg.library[ref.file];
      const title = photo?.title || ref.title || ref.file || ref.page || ref.url;
      const symbol = photo ? `<img src="${esc(photo.src)}" alt="">` : icon(ref.kind === "audio" ? "music" : "film");
      return `<div class="clipAttachment" title="${esc(title)}">${symbol}<span>${esc(title)}</span>
        ${photo && !range && !cfg.live_preview ? `<button data-action="usePhoto" data-index="${i}" class="flat"
          title="Direct als scènebeeld gebruiken" aria-label="Direct als scènebeeld gebruiken">${icon("layers")}</button>` : ""}
        <button data-action="detach" data-index="${i}" class="flat" aria-label="Bijlage verwijderen">${icon("close")}</button></div>`;
    }).join("");
  }
  function attach(ref, uid) {
    const draft = draftFor(uid);
    const key = r => r.file || r.url || r.page;
    if (!draft.media.some(r => key(r) === key(ref))) draft.media.push(ref);
    if (active === draft) {
      attachments();
      brief.focus();
    } else toast("Bijlage toegevoegd aan de prompt van de oorspronkelijke scène.");
  }
  function apply() {
    const { cfg, start, end } = current();
    const prompt = brief.value.trim();
    if (!prompt || submitted) return;
    const media = [...active.media];
    submitted = { draft: active, prompt, media, id: emit("fragment", {
      start: range?.a ?? start, end: range?.b ?? end, prompt, attachments: media,
      source_version: cfg.live_version,
    }, !cfg.live_preview) };
    update();
  }
  function accepted(reply) {
    if (submitted?.id !== reply.id) return;
    const { draft, prompt, media } = submitted;
    submitted = null;
    if (!reply.error) {
      if (draft.prompt.trim() === prompt && JSON.stringify(draft.media) === JSON.stringify(media)) {
        draft.prompt = "";
        draft.media = [];
        if (active === draft) {
          brief.value = "";
          attachments();
        }
      }
      toast("Wijziging in de wachtrij");
    }
    update();
  }
  function render() {
    const { cfg, scene, scenes, start, end, time, idx } = current();
    if (range && (time < range.a / 30 || time >= range.b / 30)) range = null;
    const draft = draftFor(range?.uid ?? scene.uid);
    if (active !== draft) {
      active = draft;
      brief.value = draft.prompt;
      $(".right").scrollTop = 0;
    }
    attachments();
    update();
    highlight();
    const a = range?.a ?? start, b = range?.b ?? end;
    const sceneName = "Scène " + pad(idx + 1);
    const heading = range ? range.shot ? "Shot " + pad(range.shot) : "Tijdvak" : sceneName;
    const actions = range ? btn("wholeScene", "", "close", "flat", "Hele scène selecteren")
      : cfg.live_preview ? "" :
        btn("moveUp", "", "up", "flat", "Naar voren verplaatsen") +
        btn("moveDown", "", "down", "flat", "Naar achteren verplaatsen") +
        btn("duplicateScene", "", "copy", "flat", "Scène dupliceren") +
        btn("remove", "", "remove", "flat", "Scène verwijderen");
    const duration = range || cfg.live_preview ? seconds(b-a) :
      `<div class="clipDuration">${btn("shorter", "−", "", "flat", "Scène inkorten")}
        <input id="sceneSeconds" type="number" step="any" min="0" value="${+((b-a) / 30).toFixed(4)}" aria-label="Scèneduur in seconden">s
        ${btn("longer", "+", "", "flat", "Scène verlengen")}</div>`;
    $("#clipHeading").innerHTML = `<div class="heading"><h2>${heading}</h2><div class="pair">${actions}</div></div>
      <div class="clipTiming"><span>${stamp(a)} – ${stamp(b)}</span>${duration}</div>`;
    if (!range && !cfg.live_preview) {
      const count = scenes.length;
      $("[data-action=moveUp]").disabled = idx === 0;
      $("[data-action=moveDown]").disabled = idx === count - 1;
      $("[data-action=remove]").disabled = count === 1;
      $("[data-action=shorter]").disabled = scene.frames <= 1;
    }
    $("[data-action=clipMedia]").hidden = !!cfg.live_preview;
  }
  function reset() {
    drafts.clear();
    active = submitted = range = null;
    shots = published = scans = [];
    results.clear();
    geometry = "";
  }

  function point(e) {
    const r = $(".trackbody").getBoundingClientRect();
    return frame(Math.max(0, Math.min(1, (e.clientX - r.left) / r.width)) * current().total);
  }
  function resize(edge, value) {
    const {a,b} = range;
    return edge === "a"
      ? {a: Math.max(0, Math.min(value, b - 1)), b}
      : {a, b: Math.min(frame(current().total), Math.max(value, a + 1))};
  }
  for (const handle of $("#rangeMark").children) {
    const edge = handle.dataset.edge;
    handle.onpointerdown = e => {
      if (!range || e.button !== 0) return;
      pause();
      handle.setPointerCapture(e.pointerId);
    };
    handle.onpointermove = e => {
      if (range && handle.hasPointerCapture(e.pointerId)) highlight(resize(edge, point(e)));
    };
    handle.onpointerup = e => {
      if (!range || !handle.hasPointerCapture(e.pointerId)) return;
      const {a,b} = resize(edge, point(e));
      select(a,b);
    };
    handle.onpointercancel = () => highlight();
    handle.onkeydown = e => {
      if (!range || !["ArrowLeft","ArrowRight"].includes(e.key)) return;
      e.preventDefault();
      const {a,b} = resize(edge, range[edge] + (e.key === "ArrowLeft" ? -1 : 1));
      select(a,b);
    };
  }
  for (const area of [$("#ruler"), $("#wave")]) {
    area.addEventListener("pointerdown", e => {
      if (e.button !== 0) return;
      pause();
      area.setPointerCapture(e.pointerId);
      interaction = { start: point(e), x: e.clientX };
    });
    area.addEventListener("pointermove", e => {
      if (!interaction || !area.hasPointerCapture(e.pointerId)) return;
      const n = point(e);
      highlight({a: Math.min(interaction.start,n), b: Math.max(interaction.start,n)});
    });
    area.addEventListener("pointerup", e => {
      if (!interaction) return;
      const {start,x} = interaction, end = point(e);
      if (Math.abs(e.clientX - x) > 4 && start !== end)
        select(Math.min(start,end), Math.max(start,end));
      else {
        seek(end / 30);
        render();
      }
    });
    area.addEventListener("lostpointercapture", () => {
      interaction = null;
      highlight();
    });
  }
  return {
    render, bars, reset, attach, syncShots, accepted,
    uid() { return range?.uid ?? current().scene.uid; },
    clearRange() { range = null; },
    action(a,b) {
      if (a === "pickShot") {
        const i = +b.dataset.shot, shot = shots[i];
        select(shot.a, shot.b, i + 1);
      }
      else if (a === "wholeScene") { range = null; render(); }
      else if (a === "applyRange") apply();
      else if (a === "usePhoto") {
        const [ref] = active.media.splice(+b.dataset.index,1);
        setPhoto(ref.file);
      }
      else if (a === "detach") { active.media.splice(+b.dataset.index,1); attachments(); }
      else if (a === "jumpEdit") { pause(); seek(+b.dataset.at); render(); }
      else if (a === "removeEdit") remove(b.dataset.key);
      else return false;
      return true;
    },
  };
}
