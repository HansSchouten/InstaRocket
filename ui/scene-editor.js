// Camera, wording and sources belong to the scene and travel with it when moved.
function blueprintImages(template) {
  let ai = 0, web = 0, graphic = 0;
  for (const scene of template.scenes) {
    if (scene.source === "graphic") graphic++;
    else if (scene.source === "ai") ai++;
    else if (scene.source === "web") web++;
  }
  return [
    ai && (ai === 1 ? "1 AI-beeld" : ai + " AI-beelden"),
    web && (web === 1 ? "1 webfoto" : web + " webfoto’s"),
    graphic && (graphic === 1 ? "1 grafische scène" : graphic + " grafische scènes"),
  ].filter(Boolean).join(" · ");
}

function createSceneEditor({ $, icon, esc, select, pad, toast }, cut, type, cfg) {
  const fps = 30;
  const template = type || cfg.settings?.blueprint;
  const sources = {
    graphic: "Grafisch · zonder media", web: "Webfoto", ai: "AI-beeld",
  };
  const layouts = {
    cover: "Openingsbeeld", standard: "Titel links", center: "Titel gecentreerd",
    quote: "Citaat", caption: "Tekst in kader", countdown: "Aftellen", clean: "Zonder tekst",
  };
  const motions = { auto: "Automatisch", still: "Stilstaand", in: "Inzoomen", out: "Uitzoomen" };
  const transitions = { cut: "Direct", fade: "Overvloeien", smoothleft: "Naar links", smoothup: "Omhoog", hblur: "Vervagen" };
  const positions = { auto: "Automatisch", top: "Boven", center: "Midden", bottom: "Onder" };
  const modes = { ai: "AI-instructie", fixed: "Vaste tekst", off: "Uit" };
  const list = $("#roleList"), focus = $("#bpFocus"), main = $("#bpMain");
  const sceneName = (index) => "Scène " + pad(index + 1);
  const blank = (index) => ({
    index: null, name: sceneName(index), frames: 4 * fps, role: "", visual: "",
    source: "web", layout: "standard", motion: "auto", transition: "cut", text_position: "auto",
    screen_mode: "ai", kicker: "", onscreen: "", title: "", line: "",
    voice_mode: "ai", narration: "", speech: "", palette: [],
  });
  const rows = cut.scenes.map((scene, index) => {
    const sourceIndex = (scene.uid || index + 1) - 1;
    // Never turn a source montage's own title or narration into reusable instructions.
    const style = type ? scene : template?.scenes?.[sourceIndex] || {};
    const row = blank(index);
    for (const key of Object.keys(row)) {
      if (style[key] != null) row[key] = style[key];
    }
    row.index = Object.hasOwn(scene, "index") ? scene.index : index;
    row.frames = scene.frames || row.frames;
    row.motion = scene.motion || row.motion;
    row.text_position = scene.text_position || row.text_position;
    if (!type && !row.palette.length) delete row.palette; // Derive it from the captured image at save time.
    if (!type && ["web", "ai"].includes(row.source)) {
      const photo = cfg.library?.[scene.file];
      const generated = photo?.kind === "ai" && (photo.added || photo.uid !== scene.uid);
      row.source = scene.source || (generated ? "ai" : cfg.shots?.[sourceIndex]?.source || "web");
    }
    if (!Object.hasOwn(sources, row.source)) row.source = "web";
    if (!Object.hasOwn(layouts, row.layout)) row.layout = "standard";
    if (row.layout === "clean") row.screen_mode = "off";
    return row;
  });
  if (!rows.length) rows.push(blank(0));
  const palettes = rows.map((row) => row.palette);
  const screenModes = new WeakMap();
  let active = -1;

  const secondFormat = new Intl.NumberFormat("nl-NL", { minimumIntegerDigits: 2, maximumFractionDigits: 2 });
  function clock(frames) {
    return pad(Math.floor(frames / (60 * fps))) + ":" + secondFormat.format((frames % (60 * fps)) / fps);
  }
  function refreshTiming() {
    let start = 0;
    rows.forEach((s, i) => {
      $("#bpRange" + i).textContent = clock(start) + " – " + clock(start + s.frames);
      start += s.frames;
    });
    $("#bpTiming").innerHTML = icon("film") + `<span>${rows.length} ${rows.length === 1 ? "scène" : "scènes"}</span>
      <span aria-hidden="true">·</span><strong>${clock(start)}</strong>`;
  }
  function setLength(input, commit) {
    const frames = Math.round(input.valueAsNumber * fps);
    if (!Number.isSafeInteger(frames) || input.valueAsNumber < 0.3) {
      if (commit) {
        input.value = +(rows[active].frames / fps).toFixed(2);
        toast("Een scène duurt minimaal 0,3 seconden.", true);
      }
      return;
    }
    if (frames !== rows[active].frames) {
      rows[active].frames = frames;
      refreshTiming();
    }
    if (commit) input.value = +(frames / fps).toFixed(2);
  }

  function renderRail() {
    const old = $("#bpItems");
    const scroll = [old?.scrollLeft || 0, old?.scrollTop || 0];
    list.innerHTML = `<button class="sceneStep" data-action="bpSelect" data-key="-1"
      aria-label="Algemeen" aria-controls="bpGeneral" aria-pressed="${active === -1}">
      <span class="sceneIndex">${icon("sliders")}</span>Algemeen</button>
      <div class="bpSectionLabel">Scènes</div><div id="bpItems">` +
      rows.map((row, i) => `<button class="sceneStep bpItem" data-action="bpSelect" data-key="${i}"
        aria-keyshortcuts="Alt+ArrowUp Alt+ArrowDown"
        aria-controls="bpFocus" aria-pressed="${active === i}" draggable="true">
        <span class="sceneIndex">${pad(i + 1)}</span>
        <span class="sceneLabel"><b id="bpLabel${i}">${esc(row.name || sceneName(i))}</b>
          <small id="bpRange${i}"></small></span>
        <span class="bpGrip" aria-hidden="true" title="Versleep om te verplaatsen"></span>
      </button>`).join("") + "</div>";
    refreshTiming();
    $("#bpItems").scrollTo(...scroll);
  }

  function tool(action, symbol, label, disabled = false) {
    return `<button class="flat" data-action="${action}" title="${label}" aria-label="${label}"
      ${disabled ? "disabled" : ""}>${icon(symbol)}</button>`;
  }
  function renderPalette() {
    const row = rows[active], palette = row.palette || [];
    const colors = palette.length === 3 ? palette : [...palette, "#ff765c"];
    $("#bpPalette").innerHTML = colors.map((color, i) => {
      const add = i === palette.length;
      const label = add ? "Kleur toevoegen" : "Kleur " + (i + 1) + " wijzigen";
      return `<span class="bpColor${add ? " bpNewColor" : ""}" title="${label}">
        <input type="color" value="${esc(color)}" data-color="${i}" aria-label="${label}">
        ${add ? icon("plus") : ""}</span>`;
    }).join("") + (palette.length ? tool("bpClearPalette", "close", "Palet wissen") : "") +
      (row.index != null && palettes[row.index]?.length && row.palette !== palettes[row.index]
        ? tool("bpResetPalette", "undo", "Oorspronkelijk palet herstellen") : "");
  }

  function renderScene() {
    const row = rows[active];
    const input = (key, label, limit) => `<div class="field"><label for="bp-${key}">${label}</label>
      <input id="bp-${key}" maxlength="${limit}" value="${esc(row[key])}"></div>`;
    const area = (key, label, max = 4000, lines = 2) =>
      `<textarea id="bp-${key}" aria-label="${label}" rows="${lines}" maxlength="${max}">${esc(row[key])}</textarea>`;
    const selector = (key, label) => `<div class="bpModeHeading"><h3>${label}</h3>
      <div class="bpSwitch" role="group" aria-label="${label}">${Object.entries(modes).map(([v, name]) =>
        `<button data-action="bpMode" data-key="${key}" data-mode="${v}" aria-pressed="${row[key] === v}">${name}</button>`
      ).join("")}</div></div>`;
    focus.innerHTML = `<div class="bpTop">
      ${input("name", "Scènenaam", 80)}
      <div class="field"><label for="bpSeconds">Duur (sec.)</label>
        <input type="number" step="any" min="0.3" required id="bpSeconds" value="${+(row.frames / fps).toFixed(2)}"></div>
      <div class="bpTools">
        ${tool("bpUp", "up", "Omhoog verplaatsen (Alt + ↑)", !active)}
        ${tool("bpDown", "down", "Omlaag verplaatsen (Alt + ↓)", active === rows.length - 1)}
        ${tool("bpDuplicate", "copy", "Scène dupliceren")}
        ${tool("bpRemove", "remove", "Scène verwijderen", rows.length === 1)}
      </div>
    </div>
    <div class="bpControls">
      ${select("bp-layout", "Lay-out", layouts, row.layout)}
      ${select("bp-source", "Achtergrond", sources, row.source)}
      ${select("bp-motion", "Camera", motions, row.motion)}
      ${active ? select("bp-transition", "Inkomende overgang", transitions, row.transition) : ""}
    </div>
    <div class="bpPair">
      <div class="field"><label for="bp-role">Rol van de scène</label>${area("role", "Rol van de scène", 300, 3)}</div>
      <div class="field"><div class="bpVisualHeading"><label for="bp-visual">Beeldregie</label>
        <div id="bpPalette" role="group" aria-label="Kleurenpalet"></div></div>${area("visual", "Beeldregie", 4000, 3)}</div>
    </div>
    <div class="bpBlock">
      ${selector("screen_mode", "Schermtekst")}
      <div id="bpScreen">
        <div class="bpPair" id="bpLabels">
          ${input("kicker", "Bovenregel", 80)}
          ${select("bp-text_position", "Tekstpositie", positions, row.text_position)}
        </div>
        ${area("onscreen", "Instructie voor de schermtekst")}
        <div class="bpPair" id="bpTitles">${input("title", "Titel", 43)}${input("line", "Tweede regel", 80)}</div>
      </div>
    </div>
    <div class="bpBlock">
      ${selector("voice_mode", "Voice-over")}
      <button class="link" id="bpVoiceHint" data-action="bpSelect" data-key="-1">Kies een stem bij Algemeen</button>
      ${area("narration", "Instructie voor de voice-over")}
      ${area("speech", "Letterlijke spreektekst", 400)}
    </div>`;
    renderPalette();
    syncModes();
  }

  function syncModes() {
    const row = rows[active];
    for (const b of focus.querySelectorAll("[data-mode]"))
      b.setAttribute("aria-pressed", row[b.dataset.key] === b.dataset.mode);
    $("#bp-layout").value = row.layout;
    $("#bpScreen").hidden = row.screen_mode === "off";
    $("#bp-text_position").closest(".field").hidden = ["clean", "countdown"].includes(row.layout);
    $("#bp-onscreen").hidden = row.screen_mode !== "ai";
    $("#bpTitles").hidden = row.screen_mode !== "fixed";
    $("#bpVoiceHint").hidden = !!$("#speaker").value || row.voice_mode === "off";
    $("#bp-narration").hidden = row.voice_mode !== "ai";
    $("#bp-speech").hidden = row.voice_mode !== "fixed";
  }
  function show(index, rename = false) {
    const keepFocus = list.contains(document.activeElement);
    active = index;
    renderRail();
    $("#bpGeneral").hidden = active >= 0;
    focus.hidden = active < 0;
    if (active >= 0) renderScene();
    main.scrollTop = 0;
    const selected = list.querySelector('[aria-pressed="true"]');
    if (keepFocus) selected.focus({preventScroll: true});
    selected.scrollIntoView({ block: "nearest", inline: "nearest" });
    if (rename) {
      $("#bp-name").focus();
      $("#bp-name").select();
    }
  }
  function move(from, to) {
    if (from === to || !rows[from] || !rows[to]) return;
    rows.splice(to, 0, rows.splice(from, 1)[0]);
    show(to);
  }
  function action(name, key) {
    const row = rows[active];
    if (name === "bpSelect") {
      show(+key);
    } else if (name === "bpAdd") {
      rows.push(blank(rows.length));
      show(rows.length - 1, true);
    } else if (row) {
      if (name === "bpRemove" && rows.length > 1) {
        rows.splice(active, 1);
        show(Math.min(active, rows.length - 1));
      } else if (name === "bpDuplicate") {
        rows.splice(active + 1, 0, { ...row, index: type ? null : row.index, name: row.name.slice(0, 72) + " (kopie)" });
        show(active + 1, true);
      } else if (name === "bpUp" || name === "bpDown") {
        move(active, active + (name === "bpUp" ? -1 : 1));
      } else if (name === "bpClearPalette" || name === "bpResetPalette") {
        row.palette = name === "bpClearPalette" ? [] : palettes[row.index];
        renderPalette();
      }
    }
    return true;
  }
  focus.onclick = (event) => {
    const b = event.target.closest("[data-mode]");
    if (!b) return;
    const row = rows[active], key = b.dataset.key;
    row[key] = b.dataset.mode;
    if (key === "screen_mode" && row.layout === "clean" && row.screen_mode !== "off")
      row.layout = "standard";
    syncModes();
  };
  focus.oninput = ({ target }) => {
    const row = rows[active];
    if (target.id === "bpSeconds") return setLength(target, false);
    if (!target.id.startsWith("bp-")) return;
    const key = target.id.slice(3);
    if (key === "layout") {
      if (target.value === "clean") {
        screenModes.set(row, row.screen_mode);
        row.screen_mode = "off";
      } else if (row.layout === "clean") {
        row.screen_mode = screenModes.get(row) ?? "ai";
      }
    }
    row[key] = target.value;
    if (key === "name") $("#bpLabel" + active).textContent = row.name.trim() || sceneName(active);
    if (key === "layout") syncModes();
  };
  focus.onchange = ({ target }) => {
    if (target.id === "bpSeconds") setLength(target, true);
    if (target.dataset.color != null) {
      const row = rows[active], colors = [...(row.palette || [])];
      colors[+target.dataset.color] = target.value;
      row.palette = colors;
      renderPalette();
    }
  };

  list.onkeydown = (event) => {
    const step = event.target.closest(".sceneStep");
    if (!step || event.ctrlKey || event.metaKey) return;
    const index = +step.dataset.key;
    const next = {
      ArrowDown: index + 1, ArrowRight: index + 1,
      ArrowUp: index - 1, ArrowLeft: index - 1,
      Home: event.altKey ? 0 : -1, End: rows.length - 1,
    }[event.key];
    if (next === undefined) return;
    event.preventDefault();
    if (event.altKey) move(index, next);
    else if (next >= -1 && next < rows.length) show(next);
  };

  let dragging = -1, scrolling = 0;
  function clearMarker() {
    cancelAnimationFrame(scrolling);
    scrolling = 0;
    list.querySelector(".bpBefore, .bpAfter")?.classList.remove("bpBefore", "bpAfter");
  }
  function endDrag() {
    clearMarker();
    list.querySelector(".bpMoving")?.classList.remove("bpMoving");
    dragging = -1;
  }
  function destination({ clientX, clientY }, mark = false) {
    const items = $("#bpItems");
    if (!items) return null;
    const box = items.getBoundingClientRect();
    if (clientX < box.left || clientX > box.right || clientY < box.top || clientY > box.bottom) return null;
    const across = getComputedStyle(items).flexDirection === "row";
    const cursor = across ? clientX : clientY;
    // Include the gaps between consecutive scenes as drop targets.
    const before = Array.from(items.children).find((child) => {
      const rect = child.getBoundingClientRect();
      return cursor < (across ? rect.left + rect.width / 2 : rect.top + rect.height / 2);
    });
    if (mark) {
      (before || items.lastElementChild).classList.add(before ? "bpBefore" : "bpAfter");
      const start = across ? box.left : box.top, end = across ? box.right : box.bottom;
      const edge = Math.min(42, (end - start) / 3);
      const speed = Math.min(0, cursor - start - edge) + Math.max(0, cursor - end + edge);
      if (speed) scrolling = requestAnimationFrame(() => {
        const axis = across ? "scrollLeft" : "scrollTop";
        const last = items[axis];
        items[axis] += Math.sign(speed) * Math.ceil(Math.abs(speed) / 4);
        if (last !== items[axis] && dragging >= 0) {
          clearMarker();
          destination({ clientX, clientY }, true);
        }
      });
    }
    return before ? +before.dataset.key : rows.length;
  }
  list.ondragstart = (event) => {
    const item = event.target.closest(".bpItem");
    if (!item) return;
    dragging = +item.dataset.key;
    event.dataTransfer.effectAllowed = "move";
    event.dataTransfer.setData("application/x-instarocket-scene", String(dragging));
    item.classList.add("bpMoving");
  };
  list.ondragover = (event) => {
    if (dragging < 0) return;
    clearMarker();
    if (destination(event, true) == null) return;
    event.preventDefault();
    event.dataTransfer.dropEffect = "move";
  };
  list.ondragleave = (event) => {
    if (!list.contains(event.relatedTarget)) clearMarker();
  };
  list.ondrop = (event) => {
    if (dragging < 0) return;
    event.preventDefault();
    const point = destination(event), from = dragging;
    endDrag();
    if (point != null) move(from, point - Number(point > from));
  };
  list.ondragend = endDrag;
  show(-1);
  return {
    action,
    get active() { return active; },
    choices: {
      source: sources, layout: layouts, motion: motions, transition: transitions,
      text_position: positions, screen_mode: modes, voice_mode: modes,
    },
    save: () => rows.map((row, i) => ({ ...row, name: row.name.trim() || sceneName(i) })),
  };
}
