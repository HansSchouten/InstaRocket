// Local project browser, post settings and reusable types.
function createWorkspace({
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
  pause,
  open,
  current,
  versionLabel,
  showPlan,
  pad,
  seconds,
  listen,
  setVoice,
}) {
  const space = () => current().cfg.workspace;
  let indexedPosts, postIndex;
  function postById(id) {
    const { posts } = space();
    if (posts !== indexedPosts) {
      indexedPosts = posts;
      postIndex = new Map(posts.map((post) => [post.id, post]));
    }
    return postIndex.get(id);
  }
  const typeById = (id) => space().types.find((p) => p.id === id);
  const statuses = { concept: "Concept", ingepland: "Ingepland", geplaatst: "Geplaatst" };
  const picker = createVoicePicker({
    $, $$, icon, esc, btn,
    voices: () => current().cfg.voices || [],
    setVoice,
    pause,
  });
  const formats = {
    "1080x1920": "Instagram Reel · 9:16",
    "1080x1350": "Facebook-feed · 4:5",
    "1080x1080": "Vierkant · 1:1",
    "1920x1080": "YouTube-advertentie · 16:9",
    custom: "Eigen afmetingen",
  };
  const sources = { hybrid: "Hybrid · AI en web", web: "Alleen webfoto’s", ai: "Alleen AI-beelden" };
  const opt = (items, value) =>
    Object.entries(items)
      .map(([v, n]) => `<option value="${esc(v)}" ${v === value ? "selected" : ""}>${esc(n)}</option>`)
      .join("");
  const input = (key, label, value, max = 80, holder = "") =>
    `<div class="field"><label for="${key}">${label}</label><input id="${key}" value="${esc(value)}" maxlength="${max}" placeholder="${esc(holder)}"></div>`;
  const select = (key, label, items, value) =>
    `<div class="field"><label for="${key}">${label}</label><select id="${key}">${opt(items, value)}</select></div>`;
  const button = (action, key, content, cls = "flat", title = "") =>
    `<button class="${cls}" data-action="${action}" data-key="${esc(key)}" ${title ? `aria-label="${esc(title)}" title="${esc(title)}"` : ""}>${content}</button>`;
  const val = (k) => $("#" + k)?.value?.trim() || "";
  const pageSize = 24;
  const covers = new Map();
  let page = 0, loadingCovers = null, requestedPost = null;
  let folder = "",
    lastProject = "",
    jobFilter = "",
    createAfter = false,
    filter = "",
    section = "posts",
    returnScroll = null,
    editing = null,
    editingType = null,
    sceneEditor = null,
    version = "draft",
    queuedCapture = "";
  const ratio = (w, h) => {
    const gcd = (a, b) => (b ? gcd(b, a % b) : a);
    const unit = gcd(w, h);
    return w / unit + ":" + h / unit;
  };
  const chip = (p) =>
    button(
      "meta",
      p.id,
      `<em></em>${statuses[p.status]}${icon("down")}`,
      "state " + p.status,
      "Status wijzigen · " + statuses[p.status],
    );
  const durationLabel = (time) => {
    const seconds = (n) => Number(n.toFixed(2)).toLocaleString("nl-NL");
    if (time < 60) return seconds(time) + " s";
    const rest = seconds(time % 60);
    return Math.floor(time / 60) + " min" + (rest === "0" ? "" : " " + rest + " s");
  };
  const dimensions = (p) => `${ratio(p.width, p.height)} · ${durationLabel(p.duration)}`;
  const info = (p) => dimensions(p) + (p.voice ? " · " + esc(picker.label(p.voice)) : "");
  const groupById = (id) => space().groups.find((g) => g.id === id);
  const groupNames = () => Object.fromEntries(space().groups.map((g) => [g.id, g.name]));
  const groupPicker = (id) => select("group", "Posttype", groupNames(), id);
  const week = ["Maandag", "Dinsdag", "Woensdag", "Donderdag", "Vrijdag", "Zaterdag", "Zondag"];
  const colors = ["#ff987e", "#82d2c1", "#b2a1ed", "#8bbdff", "#e1bb73", "#e99cb9", "#a4cb85"];
  const dot = (id) =>
    `<span class="dot" style="background:${colors[space().groups.findIndex((g) => g.id === id) % colors.length] || colors[0]}"></span>`;
  const jobNames = {
    design: "Blueprint ontwerpen",
    redesign: "Blueprint aanpassen",
    plan: "Storyboard",
    produce: "Volledige post",
    revise: "Wijziging met prompt",
    build: "Productie",
    render: "Montage renderen",
    image: "AI-beeld",
    text: "Scènetekst",
    script: "Spreektekst",
    search: "Webfoto’s",
  };
  const states = { running: "Bezig", pending: "In wachtrij", succeeded: "Geslaagd", failed: "Mislukt" };
  const live = (job) => ["running", "pending"].includes(job.state);
  const jobs = () => current().cfg.queue || [];
  let indexedQueue, queueProject;
  const activeJobs = new Map(), latestJobs = new Map();
  function task(id) {
    const queue = jobs(), project = space().project_id;
    if (queue !== indexedQueue || project !== queueProject) {
      indexedQueue = queue;
      queueProject = project;
      activeJobs.clear();
      latestJobs.clear();
      for (const job of queue) {
        if (job.project_id !== project || !job.project) continue;
        if (!latestJobs.has(job.project)) latestJobs.set(job.project, job);
        if (live(job) && activeJobs.get(job.project)?.state !== "running")
          activeJobs.set(job.project, job);
      }
    }
    return activeJobs.get(id);
  }
  const postMenu = createPostMenu({ root, $, icon, esc, postById, task });
  const more = (key) =>
    `<button data-action="postMenu" data-key="${esc(key)}" class="flat" aria-label="Postacties" title="Postacties" aria-haspopup="menu" aria-controls="postMenu" aria-expanded="false">${icon("more")}</button>`;
  const removeButton = (key) =>
    button("askTrash", key, icon("remove") + "Verwijderen", "flat removePost", "Post verwijderen");
  function askTrash(key) {
    const p = postById(key);
    if (!p) return toast("Deze post is niet meer beschikbaar.", true);
    if (task(key)?.state === "running") return toast("Wacht tot de lopende taak klaar is.", true);
    postMenu.close();
    pause();
    // A native dialog keeps the underlying form and its unsaved fields intact on cancel.
    const dialog = $("#trashConfirm");
    dialog.dataset.key = key;
    $("#trashTitle").textContent = p.title;
    dialog.showModal();
  }
  const discarded = () => space().trash || [];
  function showTrash() {
    const list = discarded().map((p) => {
      const expiry = new Date(p.expires_at);
      const date = expiry.toLocaleString("nl-NL", { dateStyle: "medium", timeStyle: "short" });
      return `<div class="trashRow">${dot(p.folder)}
        <div><strong>${esc(p.title)}</strong><small>${esc(groupById(p.folder)?.name)} · ${statuses[p.status]}</small>
          <small>Wordt definitief verwijderd op ${esc(date)}</small></div>
        ${expiry <= new Date() ? "<small>Wordt opgeruimd</small>" : button("restorePost", p.id, icon("undo") + "Terugzetten", "secondary", "Terugzetten · " + p.title)}
      </div>`;
    });
    popup(
      "Prullenbak",
      `<p class="description">Verwijderde posts van ${esc(space().projects[space().project_id])} blijven hier 7 dagen staan. Daarna worden de post en alle bestanden van die post automatisch gewist.</p>
        <div id="trashList">${list.join("") || "De prullenbak is leeg."}</div>`,
    );
  }
  const stateTag = (j) =>
    `<span class="taskState ${j.state}">${icon({ running: "play", pending: "clock", succeeded: "check", failed: "close" }[j.state])}${states[j.state]}</span>`;
  const typeOptions = (id) =>
    Object.fromEntries(
      space()
        .types.filter((t) => t.folder === id)
        .map((t) => [t.id, t.name]),
    );
  function projectMark(id, name) {
    const initials = (name.match(/\p{Lu}/gu) || Array.from(name)).slice(0, 2).join("").toUpperCase();
    return `<span aria-hidden="true" class="projectMark" data-initials="${esc(initials)}"></span>`;
  }
  function projectBar() {
    const { projects, project_id: id } = space();
    const options = Object.entries(projects)
      .map(
        ([key, name]) =>
          `<option value="${esc(key)}" ${key === id ? "selected" : ""}>${projectMark(key, name)}<span class="projectName">${esc(name)}</span></option>`,
      )
      .join("");
    $("#projectBar").innerHTML = `<div class="projectSelect">
      <select id="activeProject" aria-label="Actief project">
        <button><selectedcontent></selectedcontent></button>
        ${options}
        <hr>
        <option class="projectAction" value=":rename">${icon("pen")}Project hernoemen</option>
        <option class="projectAction" value="+">${icon("plus")}Nieuw project</option>
      </select>${icon("down")}
    </div>`;
  }
  const planner = createPlanner({
    space,
    $,
    $$,
    icon,
    esc,
    button,
    btn,
    popup,
    close,
    toast,
    submit,
    week,
    colors,
    statuses,
    idea,
    home,
  });
  function queueView() {
    const { global_queue: global } = current().cfg;
    const queue = jobs();
    const ordered = [
      ...queue.filter((j) => j.state === "running").reverse(),
      ...queue.filter((j) => j.state === "pending").reverse(),
      ...queue.filter((j) => !live(j)),
    ];
    const succeeded = new Map();
    const jobKey = (job, action = job.action) => [job.project_id, job.project, action].join("|");
    for (const job of queue) {
      if (job.state !== "succeeded") continue;
      const key = jobKey(job);
      succeeded.set(key, Math.max(succeeded.get(key) || 0, job.created));
    }
    const pills = Object.entries({ "": "Alle", ...states })
      .map(([key, title]) =>
        button(
          "jobFilter",
          key,
          `${title}<span>${queue.filter((j) => !key || j.state === key).length}</span>`,
          "pill " + (jobFilter === key ? "sel" : ""),
        ),
      )
      .join("");
    const list = ordered
      .filter((j) => !jobFilter || j.state === jobFilter)
      .map((j) => {
        const date = new Date(1000 * (j.finished || j.started || j.created)).toLocaleString("nl-NL", {
          day: "numeric",
          month: "short",
          hour: "2-digit",
          minute: "2-digit",
        });
        const here = j.project_id === space().project_id;
        const p = here && postById(j.project);
        const recovered =
          j.project && j.state === "failed" &&
          (succeeded.get(jobKey(j)) > j.created ||
            (j.action === "produce" && succeeded.get(jobKey(j, "build")) > j.created));
        const detail =
          j.state === "failed"
            ? recovered ? "Bij een volgende poging geslaagd." : j.error
            : j.state === "running"
              ? j.message
              : "";
        const go = !here
          ? button(
              "goProject",
              j.project_id,
              icon("right"),
              "flat",
              "Naar " + space().projects[j.project_id],
            )
          : ["design", "redesign"].includes(j.action) && j.state === "succeeded"
            ? button("openDesign", j.id, icon("layers"), "flat", "Blueprintvoorstel openen")
          : p && !task(j.project)
            ? button(
                "enter",
                p.id,
                icon(p.stage === "ready" ? "cut" : "right"),
                "flat",
                p.stage === "ready" ? "Montage openen" : "Post openen",
              )
            : "";
        return `<article class="jobRow">${stateTag(j)}<div><h3>${esc(j.title || p?.title || j.project)}</h3><div class="fine">${esc(space().projects[j.project_id])} · ${esc(jobNames[j.action] || j.action)}</div>${detail ? `<p class="taskDetail ${j.state}">${esc(detail)}</p>` : ""}</div><time>${esc(date)}</time><div>${go}</div></article>`;
      })
      .join("");
    return `<div class="cardline"><h1>Wachtrij</h1><div class="queueSwitch">${button("scope", "local", "Dit project", global ? "flat" : "sel")}${button("scope", "all", "Alle projecten", global ? "sel" : "flat")}</div></div>
    <div class="filters">${pills}</div>
    <div class="jobs">${list || `<div class="noitems">${icon("clock")}<h2>${queue.length ? "Geen taken met deze status" : "Nog geen opdrachten"}</h2><p>${queue.length ? "Kies een ander filter." : "Nieuwe taken en afgeronde renders vind je hier terug."}</p></div>`}</div>
    ${current().cfg.older_jobs ? btn("olderJobs", "Oudere opdrachten laden", "history", "flat") : ""}`;
  }
  function refreshQueue() {
    const status = $("#designStatus") || $("#bpChange[open] #changeStatus");
    if (status?.dataset.job) {
      const job = jobs().find((j) => j.id === status.dataset.job);
      if (job?.state === "succeeded") {
        delete status.dataset.job;
        status.dataset.opening = job.id;
        status.textContent = "Voorstel openen…";
        emit("open_design", { design_id: job.id, automatic: true }, false);
      } else if (job?.state === "failed") {
        delete status.dataset.job;
        status.textContent = job.error;
        status.classList.add("failed");
        if (job.action === "redesign") changes.failed(job.error);
        else {
          $("#designBrief").readOnly = $("#group").disabled = false;
          $("#modal .foot").innerHTML = designButton();
        }
      } else if (job) {
        status.textContent = job.state === "pending" ? "In de wachtrij" : job.message + "…";
      }
    }
    for (const label of $$(".jobProgress")) {
      const job = task(label.closest("[data-post]").dataset.post);
      if (job?.state === "running") label.textContent = job.message || "Bezig";
    }
    const count = jobs().filter(live).length;
    $("#jobCount").hidden = !count;
    $("#jobCount").textContent = count;
    if (section === "jobs" && !current().cfg.project) {
      const view = $("#jobView");
      const content = queueView();
      if (view.lastView !== content) {
        view.innerHTML = content;
        view.lastView = content;
      }
    }
  }

  const versionOptions = (p) => (p.versions?.length ? p.versions : ["original"]);
  function versions(p) {
    const { cfg } = current();
    const inEditor = cfg.project === p.id;
    const list = versionOptions(p);
    return `<div class="versionList">${list
      .map((v, i) => {
        const key = p.id + "|" + v,
          picked = p.final === v;
        const source = inEditor ? cfg.snapshots?.[v] : p.history?.[v];
        const title = v === "original" ? "Origineel" : "Versie " + (list.length - i);
        const note = source?.prompt || (v === "original" ? (inEditor ? cfg.settings?.prompt : p.prompt) : "");
        return `<div class="versionRow ${picked ? "picked" : ""}">
      <div class="versionTop">${button("playVersion", key, icon("play") + title, "link", title + " afspelen")}<small>${v !== "original" ? esc(versionLabel(v)) : ""}</small>
      ${button("pickFinal", key, icon("check") + (picked ? "Definitief" : "Kies definitief"), picked ? "selectedFinal" : "flat", picked ? "Definitieve keuze wissen" : "Markeer als definitief")}</div>
      ${note ? `<details><summary>${esc(note.slice(0, 90))}${note.length > 90 ? "…" : ""}</summary><p>${esc(note)}</p></details>` : ""}
      <div class="variantTools">${button("fromVersion", key, icon("ai") + "Wijzig met prompt", "flat")}
      ${inEditor ? button("loadCut", v, icon("cut") + "Laden in montage", "flat", "Kopieer naar je bewerkbare montage") : ""}</div></div>`;
      })
      .join("")}</div>`;
  }
  function showVersions(p) {
    popup(
      "Versies · " + p.title,
      `<p class="description">Speel elke render af of kies welke op de postkaart opent. Je publicatiestatus blijft gelijk.</p>` +
        versions(p),
    );
  }
  function requestPost(post, next) {
    const action = next === showPlan ? "open_plan" : "post_details";
    requestedPost = { id: emit(action, { post }, false), next };
  }
  function openVersions(id) {
    if (id === current().cfg.project) showVersions(postById(id));
    else requestPost(id, showVersions);
  }
  function revisePost(p, base) {
    const inEditor = current().cfg.project === p.id;
    const options = inEditor ? { draft: "Huidige montage" } : {};
    const list = versionOptions(p);
    list.forEach((v, i) => {
      options[v] =
        (v === "original" ? "Origineel" : "Versie " + (list.length - i) + " · " + versionLabel(v)) +
        (p.final === v ? " · Definitief" : "");
    });
    popup(
      "Wijzigen met prompt",
      `<p class="description">${esc(p.title)}</p>` +
        select("revisionBase", "Begin met", options, base || (inEditor ? "draft" : p.version)) +
        `<div class="field"><label for="feedback">Wat wil je veranderen?</label><textarea rows="7" maxlength="32000" id="feedback" placeholder="Zet de titel van scène 3 bovenaan. Zoom iets verder naar links en maak de laatste zin van de caption persoonlijker. Laat de rest gelijk."></textarea></div>
      <p class="description">Codex past de gekozen versie aan en zet een nieuwe render in de wachtrij. De andere versies, je montage en je definitieve keuze blijven behouden.</p>`,
      button("submitRevision", p.id, icon("ai") + "Variant renderen", "primary"),
    );
    $("#feedback").focus();
  }
  function pager(total) {
    if (total <= pageSize) return "";
    const start = page * pageSize;
    const arrow = (step, label, name, disabled) =>
      `<button class="flat" data-action="postPage" data-key="${page + step}" aria-label="${label}" title="${label}" ${disabled ? "disabled" : ""}>${icon(name)}</button>`;
    return `<div class="postPager" role="group" aria-label="Pagina’s met posts">
      <span aria-live="polite">${start + 1}–${Math.min(start + pageSize, total)} van ${total}</span>
      ${arrow(-1, "Vorige pagina", "left", !page)}
      ${arrow(1, "Volgende pagina", "right", start + pageSize >= total)}
    </div>`;
  }
  function loadCovers() {
    if (section !== "posts" || current().cfg.project) return;
    const missing = new Map();
    for (const art of $$(".postgrid .postArt.ready")) {
      if (art.querySelector("img")) continue;
      const post = postById(art.dataset.key);
      if (!post) continue;
      const cached = covers.get(post.id);
      if (!cached || cached.version !== post.version) {
        missing.set(post.id, post.version);
      } else if (cached.src) {
        const image = new Image();
        image.alt = "";
        image.src = cached.src;
        const wash = image.cloneNode();
        wash.className = "wash";
        art.prepend(wash, image);
      }
    }
    if (!loadingCovers && missing.size) {
      loadingCovers = { versions: missing, id: emit("post_covers", { posts: [...missing.keys()] }, false) };
    }
  }
  function card(p) {
    const ready = p.stage === "ready",
      planned = p.stage === "plan",
      key = p.id;
    const job = task(key);
    const latest = latestJobs.get(key);
    const art =
      job && !ready
        ? stateTag(job)
        : ready
          ? ""
          : latest?.state === "failed" ? stateTag(latest)
          : `<span>${icon(planned ? "film" : "pen")}${planned ? "Storyboard" : "Idee"}</span>`;
    const hero = button(
      ready ? "watch" : "enter",
      key,
      art +
        (p.final ? `<span class="finalTag">${icon("check")}Definitief</span>` : "") +
        `${ready ? `<span class="overplay">${icon("play")}</span>` : ""}<small>${durationLabel(p.duration)}</small>`,
      "postArt " + p.stage + (ready ? " composed" : ""),
      ready ? "Video bekijken · " + p.title : p.title,
    );
    const date = p.when
      ? new Date(p.when).toLocaleString("nl-NL", {
          day: "numeric",
          month: "short",
          year: "numeric",
          hour: "2-digit",
          minute: "2-digit",
        })
      : p.planned_date
        ? new Date(p.planned_date + "T12:00").toLocaleDateString("nl-NL", {
            day: "numeric",
            month: "short",
            year: "numeric",
          })
        : "";
    return `<article class="postcard" data-post="${esc(key)}">${hero}<div class="cardpad">
      <div class="cardline">${button("enter", key, esc(p.title), "postTitle")}${chip(p)}</div>
      <div class="fine">${esc(groupById(p.folder)?.name)}${p.type_name && p.type_name !== groupById(p.folder)?.name ? " · " + esc(p.type_name) : ""} · ${info(p)}</div>
      ${date ? `<p class="schedule">${icon("calendar")} ${esc(date)}</p>` : ""}
      ${ready ? `<div class="versionLinks">${button("revisePost", key, icon("ai") + "Wijzig met prompt", "quickChange")}${button("allVersions", key, icon("history") + "Versies · " + versionOptions(p).length, "flat")}</div>` : ""}
      <div class="cardline actionsLine">${job
        ? button("enter", key, job.state === "running"
          ? icon("play") + `<span class="jobProgress">${esc(job.message || "Bezig")}</span>`
          : icon("clock") + "In wachtrij", "link", "Voortgang bekijken")
        : button("enter", key, icon(ready ? "cut" : planned ? "film" : "pen") +
          (ready ? "Montage" : planned ? "Hervatten" : "Idee bewerken"), "link")}
      <div>${button("variant", key, icon("copy"), "flat", "Variant maken")}${ready ? button("captureFrom", key, icon("layers"), "flat", "Blueprint maken") : ""}${more(key)}</div></div></div></article>`;
  }
  function typeCard(t) {
    const bars = t.scenes
      .map(
        (s) =>
          `<span style="flex:${s.frames};background:linear-gradient(160deg,${s.palette?.join(",") || "#695750,#28242d"})"></span>`,
      )
      .join("");
    return `<article class="postcard blueprintCard"><div class="typeArt">${bars}<b>${icon("layers")} ${t.scenes.length} ${t.scenes.length === 1 ? "scène" : "scènes"}</b></div>
      <div class="cardpad"><h2>${esc(t.name)}</h2>
      <div class="fine">${esc(groupById(t.folder)?.name)} · ${info(t)} · ${t.width} × ${t.height} px</div>
      <div class="cardline actionsLine">${button("useType", t.id, icon("plus") + "Gebruik blueprint", "link")}${button("editType", t.id, "Bewerken", "flat", "Bewerken · " + t.name)}</div></div></article>`;
  }
  function home() {
    postMenu.close();
    $$("[data-section]").forEach((b) => b.classList.toggle("active", section === b.dataset.section));
    if (section === "planner") {
      $("#home").innerHTML =
        `<div id="collection"><div class="collectionBody plannerBody">${planner.view()}</div></div>`;
      return;
    }
    const { groups, posts, types } = space();
    if (folder && !groupById(folder)) folder = "";
    const blue = section === "types",
      queueMode = section === "jobs";
    const inFolder = section !== "posts" ? [] : folder ? posts.filter((p) => p.folder === folder) : posts;
    const visible = filter ? inFolder.filter((p) => p.status === filter) : inFolder;
    if (section === "posts") page = Math.max(0, Math.min(page, Math.ceil(visible.length / pageSize) - 1));
    const shown = visible.slice(page * pageSize, (page + 1) * pageSize);
    const pagination = pager(visible.length);
    const counts = new Map();
    for (const item of blue ? types : posts)
      counts.set(item.folder, (counts.get(item.folder) || 0) + 1);
    const blueprints = types.filter((t) => !folder || t.folder === folder);
    const filters = Object.entries({ "": "Alle", ...statuses })
      .map(([key, title]) =>
        button(
          "filter",
          key,
          `${title}<span>${inFolder.filter((p) => !key || p.status === key).length}</span>`,
          "pill " + (filter === key ? "sel" : ""),
        ),
      )
      .join("");
    const groupButton = (id, name) =>
      button(
        "group",
        id,
        `${id ? dot(id) : icon("grid")}<span>${esc(name)}</span><small>${id ? counts.get(id) || 0 : (blue ? types : posts).length}</small>`,
        "group " + (!queueMode && folder === id ? "sel" : ""),
        name,
      );
    const heading = folder ? esc(groupById(folder).name) : blue ? "Blueprints" : "Alle posts";
    const help = blue
      ? `<button class="blueprintInfo" popovertarget="blueprintHelp" aria-label="Uitleg over blueprints">${icon("info")}</button>`
      : "";
    const actions = blue
      ? groups.length ? `<div class="postPageActions blueprintActions">
          ${posts.some((p) => p.stage === "ready") ? btn("selectSource", "Vanuit montage", "film", "flat") : ""}
          ${btn("newBlueprint", "Zelf maken", "plus")}
          ${btn("designPrompt", "Ontwerpen met AI", "ai", "primary")}
        </div>` : ""
      : `<div class="postPageActions">
          ${discarded().length ? btn("trash", "Prullenbak · " + discarded().length, "remove", "flat") : ""}
          ${inFolder.length ? `<button class="primary" data-action="new" id="newPost">${icon("plus")}Nieuwe post</button>` : ""}
        </div>`;
    const titleRow = `<div class="cardline"><h1>${heading}${help}${folder ? button("editGroup", folder, icon("sliders"), "flat", "Posttype bewerken") : ""}</h1>${actions}</div>
      ${blue ? `<div id="blueprintHelp" popover>Een blueprint bepaalt de opbouw en stijl van een reeks. Een storyboard werkt die uit voor één post.</div>` : ""}`;
    const content =
      () => `${inFolder.length ? `<div class="postFilters"><div class="filters">${filters}</div>${pagination}</div>` : ""}
      <div class="postgrid">${blue ? blueprints.map(typeCard).join("") : shown.map(card).join("")}
      ${!blue && !inFolder.length ? button("new", "", `<b>${icon("plus")}</b>Nieuwe post<small>Begin met een prompt of een blueprint</small>`, "addPost") : ""}</div>
      ${pagination}
      ${!blue && filter && inFolder.length && !visible.length ? `<div class="noitems">Geen posts met deze status. ${btn("clear", "Alle posts tonen", "right", "link")}</div>` : ""}`;
    const empty = () =>
      `<div class="noitems firstGroup">${icon("layers")}<h2>Je eerste posttype voor ${esc(space().projects[space().project_id])}</h2><p>Groepeer je posts per onderwerp of rubriek.</p>${btn("addGroup", "Nieuw posttype", "plus", "primary")}</div>`;
    $("#home").innerHTML = `<aside id="groups">
      <div class="projectLabel">Posttypes</div>
      <div class="folderList">${groupButton("", blue ? "Alle blueprints" : "Alle posts")}${groups.map((g) => groupButton(g.id, g.name)).join("")}</div>
      ${btn("addGroup", "Nieuw posttype", "plus", "flat addProject")}
    </aside>
    <div id="collection"><div class="collectionBody">${queueMode ? '<div id="jobView"></div>' : titleRow + (groups.length ? content() : empty())}</div></div>`;
    loadCovers();
    refreshQueue();
  }
  function homeScroll() {
    return {
      top: $("#collection").scrollTop,
      side: $("#groups")?.scrollTop ?? 0,
      left: $("#groups")?.scrollLeft ?? 0,
    };
  }
  function refreshHome({ top, side, left } = homeScroll()) {
    home();
    $("#collection").scrollTop = top;
    if ($("#groups")) {
      $("#groups").scrollTop = side;
      $("#groups").scrollLeft = left;
    }
  }
  function setup() {
    postMenu.close();
    const cfg = current().cfg,
      isHome = !cfg.project;
    if (lastProject !== space().project_id || cfg.reply?.action === "home") {
      if (lastProject !== space().project_id) covers.clear();
      requestedPost = null;
      page = 0;
      folder = filter = jobFilter = "";
      returnScroll = null;
      if (section !== "planner" || cfg.reply?.action !== "switch_project") {
        section = "posts";
        planner.reset();
      }
      lastProject = space().project_id;
      queuedCapture = "";
    } else if (!isHome && !$("#home").hidden && $("#collection")) {
      returnScroll = homeScroll();
    }
    $("#home").hidden = !isHome;
    $("#homeNav").hidden = !isHome;
    $("#projectBar").hidden = !isHome;
    $("nav").hidden = isHome;
    $(".tools").hidden = isHome;
    $("#editorPostMenu").setAttribute("data-key", cfg.project || "");
    $("#projects").hidden = isHome;
    $(".brand i").hidden = isHome;
    root.classList.toggle("atHome", isHome);
    if (isHome) {
      projectBar();
      $("#panel").hidden = true;
      $("#editing").hidden = true;
      if (returnScroll) refreshHome(returnScroll);
      else home();
      returnScroll = null;
    } else {
      const post = postById(cfg.project);
      $("#projects").innerHTML = icon("left") + "<span>" + esc(post?.title || cfg.title) + "</span>";
      $("#projects").title = "Terug naar posts";
      $("#projects").setAttribute("aria-label", "Terug naar posts");
    }
  }
  function projectName(key) {
    editing = key || "";
    popup(
      key ? "Project hernoemen" : "Nieuw project",
      input("groupName", "Projectnaam", space().projects[key] || "", 80, "Naam van je app of bedrijf"),
      btn("saveProject", key ? "Opslaan" : "Project aanmaken", "check", "primary"),
    );
    $("#groupName").focus();
  }
  function groupName(key, startIdea = false) {
    editing = key || "";
    createAfter = startIdea;
    const group = groupById(key);
    const choices = typeOptions(key);
    popup(
      key ? "Posttype bewerken" : "Nieuw posttype",
      (startIdea ? '<p class="description">Maak eerst een posttype aan. Daarna kun je je eerste post maken.</p>' : "") +
        input("groupName", "Naam van dit posttype", group?.name || "", 80, "Naam van je posttype") +
        (Object.keys(choices).length
          ? select(
              "defaultType",
              "Standaardblueprint",
              { "": "Vrije opbouw", ...choices },
              group.default_type,
            )
          : "") +
        `<details class="postDefaults"><summary>Instellingen voor vrije opbouw</summary><p class="description">Een gekozen blueprint gebruikt zijn eigen formaat, duur, beeldbron en stem.</p>${sizeFields(group?.defaults || {})}</details>` +
        (group
          ? select("destination", "Project", space().projects, space().project_id) +
            `<p class="description" id="moveNotice" hidden>Alle posts en blueprints van dit posttype verhuizen mee naar het gekozen project.</p>`
          : ""),
      btn("saveGroup", key ? "Opslaan" : "Posttype aanmaken", "check", "primary"),
    );
    $("#groupName").focus();
  }
  function weekday(day) {
    editing = day;
    popup(
      week[day] + " · Weekritme",
      `<p class="description">Kies welke posttypes elke ${week[day].toLowerCase()} terugkomen. Uitzonderingen op specifieke datums blijven behouden.</p>
    <div class="dayOptions">${space()
      .groups.map(
        (g) =>
          `<label><input type="checkbox" class="dayGroup" value="${esc(g.id)}" ${g.days.includes(day) ? "checked" : ""}>${dot(g.id)}${esc(g.name)}</label>`,
      )
      .join("")}</div>`,
      btn("saveDay", "Opslaan", "check", "primary"),
    );
  }
  function dateField(value, hidden = false) {
    return `<div class="field" id="plannedField" ${hidden ? "hidden" : ""}><label for="plannedDate">Plandatum · optioneel</label><input type="date" id="plannedDate" value="${esc(value)}"></div>`;
  }
  function metadata(p) {
    editing = p.id;
    popup(
      "Postinstellingen",
      input("postName", "Naam van de post", p.title, 120) +
        groupPicker(p.folder) +
        select("status", "Publicatiestatus", statuses, p.status) +
        dateField(p.planned_date || "", p.status !== "concept") +
        `<div class="field" id="whenField" ${p.status === "concept" ? "hidden" : ""}><label for="when">Datum en tijd · optioneel</label><input type="datetime-local" id="when" value="${esc(p.when)}"></div>
       <p class="description">Je beheert de planning hier zelf. InstaRocket plaatst niets automatisch.</p>`,
      removeButton(p.id) + btn("saveMeta", "Opslaan", "check", "primary"),
    );
  }
  const moods = { silent: "Geen muziek", calm: "Rustig", bright: "Licht", pulse: "Ritmisch" };
  function sizeFields(p, blueprint = false) {
    const w = p.width || 1080,
      h = p.height || 1920,
      key = w + "x" + h;
    const timing = blueprint
      ? select("bpMood", "Muziek", moods, p.mood || "calm")
      : `<div class="timefield field"><label for="duration">Duur (sec.)</label><input type="number" id="duration" value="${p.duration || 30}" min="0.3" step="any"></div>`;
    return `<div class="formrow">${select("shape", "Beeldformaat", formats, formats[key] ? key : "custom")}${timing}</div>
    <div id="pixels" class="formrow" ${formats[key] ? "hidden" : ""}>${["width", "height"].map((k, i) => `<div class="field"><label for="${k}">${i ? "Hoogte" : "Breedte"} in pixels</label><input type="number" min="360" max="2160" step="2" id="${k}" value="${i ? h : w}"></div>`).join("")}</div>
    <div class="formrow">${picker.field("speaker", "Voice-over", p.voice ?? defaultPiper(current().cfg.voices))}${blueprint ? "" : select("reelmode", "Beeldbron", sources, p.mode || "hybrid")}</div>`;
  }
  function params() {
    const [width, height] =
      val("shape") === "custom" ? [+val("width"), +val("height")] : val("shape").split("x").map(Number);
    return {
      width, height, voice: val("speaker"),
      ...($("#duration") ? { duration: +val("duration"), mode: val("reelmode") } : { mood: val("bpMood") }),
    };
  }
  function idea(p = {}, duplicate = false, type_id = "", date = "") {
    if (!space().groups.length) return groupName("", true);
    editing = duplicate ? "" : p.id || "";
    const selectedDay = section === "planner" && !p.id ? planner.defaults() : null;
    const planned = date || selectedDay?.date || (!duplicate && p.planned_date) || "";
    const target =
      typeById(type_id)?.folder ||
      p.folder ||
      selectedDay?.folder ||
      folder ||
      plannerGroups(space(), planned || plannerDate())[0]?.id ||
      space().groups[0].id;
    const choices = typeOptions(target);
    if (editing && p.type_id && !choices[p.type_id]) choices[p.type_id] = p.type_name + " · opgeslagen";
    const selected =
      type_id || (p.id ? (choices[p.type_id] ? p.type_id : "") : groupById(target).default_type);
    popup(
      duplicate ? "Variant maken" : editing ? "Postidee" : "Nieuwe post",
      `<div class="formrow">${groupPicker(target)}${select("postType", "Blueprint", { "": "Vrije opbouw", ...choices }, selected)}</div>` +
        '<div class="formrow">' +
        input(
          "postName",
          "Titel · optioneel",
          duplicate ? "" : p.title || "",
          120,
          "Titel van je post",
        ) +
        (!editing || p.status === "concept" ? dateField(planned) : "") +
        "</div>" +
        `<div id="typeSpecs"></div><div class="field"><label id="briefLabel" for="brief">Prompt</label><textarea rows="7" id="brief" maxlength="32000">${esc(p.prompt)}</textarea></div>
      <div id="customSpec">${sizeFields(p.id ? p : groupById(target).defaults || {})}</div>
      <details class="postDefaults" id="fallbackOptions"><summary>Extra AI-beelden bij ontbrekende webfoto’s</summary><div class="field"><label for="fallback">Maximum per post bij directe productie</label><input id="fallback" type="number" value="${typeById(selected)?.max_extra_ai ?? 2}" min="0" max="16" step="1"></div></details>`,
      (editing ? removeButton(editing) : "") +
        btn("saveIdea", "Idee opslaan", "", "flat") +
        btn("plan", "Alleen storyboard", "ai") +
        btn("produce", "Post in wachtrij", "plus", "primary"),
    );
    updateType();
  }
  function updateType() {
    const id = val("postType"),
      t = typeById(id);
    const original = postById(editing);
    const s = original?.type_id && original.type_id === id ? original : t;
    $("#briefLabel").textContent = s ? "Onderwerp en aanwijzingen voor deze post" : "Prompt";
    $("#brief").placeholder = s
      ? "Waar gaat deze post over? Geef concrete details voor het storyboard."
      : "Beschrijf je onderwerp, doelgroep en sfeer.";
    $("#customSpec").hidden = !!s;
    $("#fallbackOptions").hidden = (s?.mode || val("reelmode")) !== "hybrid";
    const counts = t ? blueprintImages(t) : "";
    $("#typeSpecs").innerHTML = s
      ? `<div class="briefcard">${icon("layers")} ${t ? t.scenes.length + (t.scenes.length === 1 ? " scène · " : " scènes · ") : ""}${dimensions(s)} · ${s.width} × ${s.height} px <small>${esc(picker.label(s.voice, true))}${counts ? " · " + counts : ""}</small></div>`
      : "";
  }
  const designButton = () => btn("startDesign", "Blueprint ontwerpen", "ai", "primary");
  function designPrompt() {
    popup(
      "Blueprint ontwerpen met AI",
      groupPicker(folder || space().groups[0].id) +
        `<div class="field"><label for="designBrief">Beschrijf de reeks</label>
        <textarea id="designBrief" rows="9" maxlength="32000" placeholder="Wat wil je dat de kijker ervaart? Beschrijf wat elke post gemeen heeft en wat per onderwerp mag veranderen."></textarea></div>
        <div id="designStatus" role="status" aria-live="polite"></div>`,
      designButton(),
    );
    $("#designBrief").focus();
  }
  function capture(t = null, proposal = null) {
    editingType = t;
    version = proposal ? "new" : "draft";
    const { cfg, doc } = current();
    const base = t || proposal;
    const target = groupById(base?.folder)?.id || queuedCapture || folder ||
      postById(cfg.project)?.folder || space().groups[0].id;
    const style = base || cfg.settings.blueprint || {};
    const specs = base ? { ...groupById(target).defaults, ...base } : {
      ...cfg.settings, mood: style.mood, voice: doc.voice ?? cfg.settings.voice ?? "",
    };
    const options = base ? null : {
      draft: "Huidige montage",
      ...Object.fromEntries(cfg.versions.map((v) => [v, versionLabel(v)])),
      original: "Origineel",
    };
    popup(
      t ? "Blueprint bewerken" : proposal?.name ? "Blueprintvoorstel" : "Blueprint maken",
      `<div id="bpShell">
        <div id="bpRail"><div id="roleList" role="group" aria-label="Onderdelen van de blueprint"></div>
          <button class="flat" data-action="bpAdd" id="bpAdd">${icon("plus")}Scène toevoegen</button>
        </div>
        <div id="bpMain"><div id="bpGeneral">` +
        `<div class="formrow">${input("typeName", "Naam van de blueprint", base?.name || "")}${t ? "" : groupPicker(target)}</div>` +
        (options ? select("fromVersion", "Neem de opbouw over van", options, version) : "") +
        sizeFields(specs, true) +
        `<div class="field"><label for="instructions">Stijl en vertelwijze</label><textarea rows="6" maxlength="32000" id="instructions">${esc(style.instructions || "")}</textarea></div>
        <div class="field"><label for="bpPublication">Instructies voor caption en hashtags</label><textarea rows="3" maxlength="8000" id="bpPublication">${esc(style.publication || "")}</textarea></div>
        </div><div id="bpFocus" hidden></div></div>
      </div>`,
      `<div id="bpTiming"></div>` +
        (!cfg.project ? btn("saveTypeAndUse", "Opslaan en post maken", "", "flat") : "") +
        btn("saveType", t ? "Wijzigingen opslaan" : "Blueprint opslaan", "check", "primary"),
    );
    editScenes(base);
    if (base) changes.mount();
  }
  function sourceCut() {
    const { doc, cfg } = current();
    return version === "draft" ? doc : version === "original" ? cfg.defaults : cfg.snapshots[version];
  }
  function editScenes(base = null) {
    sceneEditor = createSceneEditor(
      { $, icon, esc, select, pad, toast },
      base || sourceCut(), base, current().cfg,
    );
  }
  function blueprintDraft() {
    return {
      ...params(), name: $("#typeName").value, instructions: $("#instructions").value,
      publication: $("#bpPublication").value, scenes: sceneEditor.save(),
    };
  }
  function loadDraft(value, focus) {
    $("#typeName").value = value.name;
    $("#instructions").value = value.instructions;
    $("#bpPublication").value = value.publication;
    $("#bpMood").value = value.mood;
    picker.update($("#speaker"), value.voice);
    const key = value.width + "x" + value.height;
    $("#shape").value = formats[key] ? key : "custom";
    $("#pixels").hidden = !!formats[key];
    $("#width").value = value.width;
    $("#height").value = value.height;
    editScenes(value);
    if (focus >= 0) sceneEditor.action("bpSelect", focus);
  }
  const changes = createBlueprintReview({
    $, icon, esc, btn, toast, read: blueprintDraft, write: loadDraft,
    request: (data) => submit("redesign", {
      ...data, folder: editingType?.folder || val("group"),
      type_id: editingType?.id || "", revision_type: editingType?.revision_type,
    }),
    describe: (field, value) => {
      if (field === "frames") return durationLabel(value / 30);
      if (field === "palette") return value?.join(" · ");
      if (field === "voice") return picker.label(value, true);
      if (field === "mood") return moods[value];
      return sceneEditor.choices[field]?.[value] ?? value;
    },
  });
  function speech(doc) {
    $("#panel").innerHTML =
      `<div class="cardline"><h1>Voice-over</h1>${btn("writeScript", "Spreektekst met AI", "ai", "aiBtn")}</div>
    <div class="block">${picker.field("voice", "Stem voor deze post", doc.voice || "")}
    <p class="description">Beluister de stemmen via de stemkeuze of speel je eigen tekst per scène af. Een leeg veld laat de scène stil. De muziek wordt automatisch zachter tijdens de voice-over.</p>
    <div id="listenArea" role="status"></div></div>
    <div class="block">${doc.scenes
      .map(
        (s, i) => `<div class="speakline">
      <span>${pad(i + 1)}</span><div><label for="line${i}">${esc(s.title)} <small> · ${seconds(s.frames)} · circa ${Math.round((s.frames / 30) * 1.9)} woorden</small></label>
      <textarea class="narrate" rows="2" data-i="${i}" maxlength="400" id="line${i}" placeholder="Wat hoort de kijker?">${esc(s.narration)}</textarea></div>
      ${button("hear", i, icon("play"), "secondary", "Beluister scène " + (i + 1))}</div>`,
      )
      .join("")}</div>`;
  }
  function change(e) {
    switch (e.target.id) {
      case "activeProject": {
        requestedPost = null;
        const id = val("activeProject");
        $("#activeProject").value = space().project_id;
        if (id === "+") projectName("");
        else if (id === ":rename") projectName(space().project_id);
        else if (id !== space().project_id) emit("switch_project", { target_project: id }, false);
        break;
      }
      case "destination":
        $("#moveNotice").hidden = val("destination") === space().project_id;
        break;
      case "group":
        if ($("#postType")) {
          const id = val("group");
          $("#postType").innerHTML = opt(
            { "": "Vrije opbouw", ...typeOptions(id) },
            groupById(id)?.default_type,
          );
          $("#customSpec").innerHTML = sizeFields(groupById(id)?.defaults || {});
          $("#fallback").value = typeById(val("postType"))?.max_extra_ai ?? 2;
          updateType();
        }
        break;
      case "reelmode":
        if ($("#postType")) updateType();
        break;
      case "postType":
        $("#fallback").value = typeById(val("postType"))?.max_extra_ai ?? 2;
        updateType();
        break;
      case "shape":
        $("#pixels").hidden = val("shape") !== "custom";
        break;
      case "status": {
        const concept = val("status") === "concept";
        if (concept === $("#whenField").hidden) break;
        $("#whenField").hidden = concept;
        $("#plannedField").hidden = !concept;
        if (concept) $("#plannedDate").value = val("when").slice(0, 10);
        else if (val("plannedDate") && val("when").slice(0, 10) !== val("plannedDate"))
          $("#when").value = val("plannedDate") + (val("when").slice(10) || "T12:00");
        else if (!val("plannedDate")) $("#when").value = "";
        break;
      }
      case "fromVersion":
        version = val("fromVersion");
        picker.update($("#speaker"), sourceCut().voice || "");
        editScenes();
        break;
    }
  }
  function submit(a, params, withDraft = false) {
    if (current().busy) {
      toast("Wacht even tot de vorige opdracht klaar is.");
      return;
    }
    emit(a, params, withDraft);
  }
  function action(a, b) {
    requestedPost = null;
    const key = b.dataset.key;
    const { cfg, doc } = current();
    if (picker.action(a, b)) return true;
    if (a.startsWith("bp") && sceneEditor) return sceneEditor.action(a, key);
    if (section === "planner" && !cfg.project && planner.action(a, b)) return true;
    switch (a) {
      case "postMenu":
        postMenu.open(b);
        break;
      case "askTrash":
        askTrash(key);
        break;
      case "cancelTrash":
        $("#trashConfirm").close();
        break;
      case "confirmTrash": {
        const dialog = $("#trashConfirm");
        const post = dialog.dataset.key;
        if (!dialog.open) break;
        dialog.close();
        if (current().busy || task(post)?.state === "running") {
          toast("Wacht tot de vorige opdracht klaar is.", true);
          break;
        }
        if (!postById(post) || (cfg.project && cfg.project !== post)) {
          toast("Deze post is niet meer beschikbaar.", true);
          break;
        }
        navigate("trash_post", { post });
        break;
      }
      case "trash":
        showTrash();
        break;
      case "restorePost":
        if (discarded().some((p) => p.id === key)) submit("restore_post", { post: key });
        else toast("De post staat niet meer in de prullenbak.", true);
        break;
      case "projects":
        open("");
        break;
      case "posts":
      case "planner":
      case "types":
      case "jobs":
        section = a;
        page = 0;
        if (a === "planner") folder = "";
        filter = jobFilter = "";
        if (a !== "jobs" && cfg.global_queue) emit("queue_scope", { global_queue: false }, false);
        home();
        if (a === "jobs") emit("refresh", {}, false);
        break;
      case "olderJobs":
        emit("older_jobs", {}, false);
        return;
      case "scope":
        jobFilter = "";
        emit("queue_scope", { global_queue: key === "all" }, false);
        break;
      case "jobFilter":
        jobFilter = key;
        refreshQueue();
        break;
      case "group":
        folder = key;
        page = 0;
        if (section === "jobs") section = "posts";
        if (cfg.global_queue) emit("queue_scope", { global_queue: false }, false);
        filter = "";
        home();
        break;
      case "filter":
      case "clear":
        filter = key || "";
        page = 0;
        home();
        break;
      case "postPage":
        page = +key;
        refreshHome({ ...homeScroll(), top: 0 });
        break;
      case "goProject":
        emit("switch_project", { target_project: key }, false);
        break;
      case "saveProject":
        submit("project_name", { name: val("groupName"), target_project: editing });
        break;
      case "addGroup":
      case "editGroup":
        groupName(a === "editGroup" ? key : "");
        break;
      case "saveGroup":
        submit("group_name", {
          name: val("groupName"),
          folder: editing,
          default_type: val("defaultType"),
          defaults: params(),
          destination: val("destination") || space().project_id,
        });
        break;
      case "weekday":
        weekday(+key);
        break;
      case "saveDay":
        submit("weekday", { day: editing, folders: $$(".dayGroup:checked").map((el) => el.value) });
        break;
      case "new":
        idea();
        break;
      case "variant":
        requestPost(key, (post) => idea(post, true));
        break;
      case "useType":
        idea({}, false, key);
        break;
      case "saveIdea":
      case "plan":
      case "produce":
        submit(a === "saveIdea" ? "idea" : a, {
          post: editing,
          title: val("postName"),
          planned_date: val("plannedDate"),
          folder: val("group"),
          type_id: val("postType"),
          prompt: val("brief"),
          ...(a === "produce" && !$("#fallbackOptions").hidden ? { extra: +val("fallback") } : {}),
          ...params(),
        });
        break;
      case "enter": {
        const post = postById(key);
        if (task(key)) {
          section = "jobs";
          jobFilter = "";
          home();
          break;
        }
        if (post.stage === "ready") open(key);
        else requestPost(key, post.stage === "plan" ? showPlan : idea);
        break;
      }
      case "allVersions":
        openVersions(key || cfg.project);
        break;
      case "revisePost":
        revisePost(postById(key || cfg.project));
        break;
      case "fromVersion":
      case "pickFinal":
      case "playVersion": {
        const [project, version] = key.split("|");
        const p = postById(project);
        if (a === "fromVersion") revisePost(p, version);
        else if (a === "pickFinal")
          submit("final", { project, version: version === p.final ? "" : version });
        else {
          close();
          emit("video", { project, version }, false);
        }
        break;
      }
      case "submitRevision": {
        const prompt = val("feedback"),
          version = val("revisionBase");
        if (!prompt) {
          toast("Beschrijf eerst je wijziging.", true);
          break;
        }
        submit("revise", { project: key, version, prompt }, version === "draft");
        break;
      }
      case "loadCut":
        submit("load_version", { version: key });
        break;
      case "watch":
        emit("video", { project: key, version: postById(key).version }, false);
        break;
      case "meta":
        metadata(postById(key || cfg.project));
        break;
      case "saveMeta":
        submit("metadata", {
          post: editing,
          title: val("postName"),
          status: val("status"),
          planned_date: val("plannedDate"),
          when: val("when"),
          folder: val("group"),
        });
        break;
      case "changeBlueprint":
        changes.prompt(sceneEditor.active);
        break;
      case "designPrompt":
        designPrompt();
        break;
      case "startDesign": {
        const brief = val("designBrief");
        if (!brief) {
          $("#designBrief").focus();
          toast("Beschrijf eerst de reeks.", true);
          break;
        }
        submit("design", { brief, folder: val("group") });
        break;
      }
      case "openDesign":
        submit("open_design", { design_id: key });
        break;
      case "newBlueprint":
        capture(null, { scenes: [] });
        break;
      case "selectSource": {
        const sources = space().posts.filter((p) => p.stage === "ready");
        if (!sources.length) break;
        popup(
          "Kies een montage",
          sources
                .map((p) =>
                  button(
                    "captureFrom",
                    p.id,
                    icon("film") + esc(groupById(p.folder).name) + " · " + esc(p.title) + icon("right"),
                    "option",
                  ),
                )
                .join(""),
        );
        break;
      }
      case "captureFrom":
        queuedCapture = folder || postById(key).folder;
        close();
        open(key);
        break;
      case "capture":
        capture();
        break;
      case "editType":
        capture(typeById(key));
        break;
      case "saveTypeAndUse":
      case "saveType": {
        const t = editingType;
        if (!val("typeName")) {
          sceneEditor.action("bpSelect", "-1");
          toast("Geef de blueprint een naam.");
          $("#typeName").focus();
          break;
        }
        const fromPost = !t && version !== "new";
        const { scenes, ...settings } = blueprintDraft();
        submit(
          "blueprint",
          {
            ...settings,
            folder: t?.folder || val("group"),
            type_id: t?.id || "",
            revision_type: t?.revision_type,
            ...(fromPost ? { post: cfg.project, version, snapshot: version === "original" ? cfg.originalRevision : sourceCut().snapshot } : {}),
            scene_specs: scenes,
            use_after_save: a === "saveTypeAndUse",
          },
          fromPost,
        );
        break;
      }
      case "hear": {
        const voice = doc.voice;
        if (!voice) {
          toast("Kies eerst een stem.");
          break;
        }
        const text = doc.scenes[+key].narration;
        if (!text?.trim()) {
          toast("Vul eerst de spreektekst in.");
          break;
        }
        listen(voice, text);
        break;
      }
      case "writeScript":
        popup(
          "Spreektekst met AI",
          `<div class="field"><label for="direction">Extra regie · optioneel</label><textarea rows="6" maxlength="32000" id="direction" placeholder="Vertel alsof je zelf op pad bent. Korte, levendige zinnen."></textarea></div><p class="description">Codex gebruikt de postprompt en je huidige scèneteksten. Je kunt de nieuwe zinnen aanpassen of ongedaan maken. Dezelfde opdracht hergebruikt de bewaarde tekst.</p>
        <label><input type="checkbox" id="fresh"> Ook bij dezelfde opdracht een nieuwe tekst schrijven</label>`,
          btn("generateScript", "Schrijf voice-over", "ai", "primary"),
        );
        break;
      case "generateScript":
        submit("script", { direction: val("direction"), again: $("#fresh").checked }, true);
        break;
      default:
        return false;
    }
    return true;
  }
  function reply(r, command) {
    const { cfg } = current();
    if (r.action === "post_covers") {
      if (loadingCovers?.id !== command.id) return;
      const { versions } = loadingCovers;
      loadingCovers = null;
      if (command.project_id === space().project_id) {
        for (const [id, version] of versions) {
          covers.delete(id);
          covers.set(id, { version, src: r.covers?.[id] || "" });
        }
        while (covers.size > 3 * pageSize) covers.delete(covers.keys().next().value);
      }
      loadCovers();
      return;
    }
    if (r.action === "open_plan" || r.action === "post_details") {
      if (requestedPost?.id !== command.id || command.project_id !== space().project_id) return;
      const { next } = requestedPost;
      requestedPost = null;
      if (r.storyboard) return showPlan(r.storyboard);
      const post = postById(command.post);
      if (!post || r.details?.id !== post.id) return toast("Deze post is niet meer beschikbaar.", true);
      next({ ...post, ...r.details });
      return;
    }
    if (r.action === "redesign") {
      changes.waiting(r.id, command.brief);
      return;
    }
    if (r.action === "open_design" && r.kind === "redesign") {
      if (command.automatic) {
        if ($("#bpChange[open] #changeStatus")?.dataset.opening !== command.design_id) return;
        changes.review(r);
      } else {
        if (!space().groups.length) return toast("Maak eerst een posttype aan.", true);
        const type = typeById(r.type_id);
        const same = type && type.revision_type === r.revision_type;
        if (same) capture(type);
        else capture(null, { ...r.original, folder: r.proposal.folder });
        loadDraft(r.original, r.focus);
        changes.review(r, r.type_id && !same);
      }
      return;
    }
    if (r.action === "design") {
      const status = $("#designStatus");
      if (!status || val("designBrief") !== command.brief || val("group") !== command.folder) {
        toast("Ontwerp toegevoegd aan de wachtrij");
        return;
      }
      status.classList.remove("failed");
      status.dataset.job = r.id;
      $("#designBrief").readOnly = $("#group").disabled = true;
      $("#modal .foot").innerHTML = btn("close", "Verder op achtergrond", "clock");
      return;
    }
    if (r.action === "open_design") {
      if (command.automatic && $("#designStatus")?.dataset.opening !== command.design_id) return;
      if (!space().groups.length) return toast("Maak eerst een posttype aan.", true);
      capture(null, r.proposal);
      if (command.automatic && r.tokens != null) toast(`Ontwerp · ${r.tokens.toLocaleString("nl-NL")} tokens · API-schatting $${r.estimated_usd.toFixed(4)}`);
      return;
    }
    if (r.action === "trash_post" || r.action === "restore_post") {
      const removed = r.action === "trash_post";
      const keepTrashOpen = !removed && $("#trashList") && discarded().length;
      close();
      if (!cfg.project) refreshHome();
      if (keepTrashOpen) showTrash();
      if (removed) toast("Post naar de prullenbak verplaatst", false, r.post);
      else toast("Post teruggezet");
      return;
    }
    if (r.action === "final") {
      if (!cfg.project) refreshHome();
      openVersions(r.post || command.project || cfg.project);
      toast(r.final ? "Definitieve versie gekozen" : "Definitieve keuze gewist");
      return;
    }
    if (r.action === "revise") {
      close();
      if (!cfg.project) refreshHome();
      toast("Wijziging toegevoegd aan de wachtrij");
      return;
    }
    if (r.action === "open" && queuedCapture && cfg.project) {
      capture();
      queuedCapture = "";
      return;
    }
    if (["refresh", "poll", "queue_scope"].includes(r.action)) {
      if (!cfg.project && section !== "jobs" && !cfg.delta) {
        refreshHome();
        if (!$("#shade").hidden && $("#trashList")) showTrash();
      }
      return;
    }
    if (
      ![
        "switch_project",
        "project_name",
        "group_name",
        "weekday",
        "calendar_exception",
        "metadata",
        "idea",
        "blueprint",
        "plan",
        "produce",
        "build",
        "script",
      ].includes(r.action)
    )
      return;
    const stayInPlanner = section === "planner" && !cfg.project;
    // Saving an existing item must leave the originating list and its filters intact.
    const editingPost =
      r.action === "build" || (command.post && ["metadata", "idea", "plan", "produce"].includes(r.action));
    const stayInBlueprints = section === "types" && r.action === "blueprint";
    if (r.folder && !stayInPlanner && !stayInBlueprints && !editingPost) folder = r.folder;
    close();
    if (r.action === "blueprint") {
      section = "types";
      if (!cfg.project) refreshHome();
      else open("");
      if (command.use_after_save && !cfg.project) idea({}, false, r.type_id);
      else toast("Blueprint opgeslagen · 0 tokens");
    } else if (r.action !== "script") {
      if (!editingPost) {
        page = 0;
        const stayInTypes = section === "types" && r.action === "group_name";
        if (!stayInPlanner && !stayInTypes && r.action !== "weekday") section = "posts";
        filter = "";
      }
      if (cfg.global_queue && section !== "jobs") emit("queue_scope", { global_queue: false }, false);
      if (editingPost && !cfg.project) refreshHome();
      else setup();
      if (r.action === "group_name" && createAfter) {
        createAfter = false;
        idea();
        return;
      }
      if (["plan", "produce", "build"].includes(r.action))
        toast((r.action === "plan" ? "Storyboard" : "Productie") + " toegevoegd aan de wachtrij");
      else if (r.action !== "switch_project") toast("Opgeslagen · 0 tokens");
    }
  }
  return {
    setup,
    home,
    refreshHome,
    speech,
    change,
    action,
    reply,
    ratio,
    chip,
    askTrash,
    removeButton,
    postById,
    openPlan: (post) => requestPost(post, showPlan),
    cancelRequests: () => { loadingCovers = requestedPost = null; },
    versions,
    refreshQueue,
    watching: () => section === "jobs" && !current().cfg.project,
  };
}
