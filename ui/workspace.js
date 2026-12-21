// Project browser, posts, post types and reusable blueprints.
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
  const blueprintById = (id) => space().blueprints.find((p) => p.id === id);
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
  const sources = { auto: "AI kiest vrij", hybrid: "Hybrid · AI en web", web: "Alleen webfoto’s", ai: "Alleen AI-beelden", graphic: "Grafisch" };
  const opt = (items, value) =>
    Object.entries(items)
      .map(([v, n]) => `<option value="${esc(v)}" ${v === value ? "selected" : ""}>${esc(n)}</option>`)
      .join("");
  const input = (key, label, value, holder = "") =>
    `<div class="field"><label for="${key}">${label}</label><input id="${key}" value="${esc(value)}" placeholder="${esc(holder)}"></div>`;
  const select = (key, label, items, value) =>
    `<div class="field"><label for="${key}">${label}</label><select id="${key}">${opt(items, value)}</select></div>`;
  const button = (action, key, content, cls = "flat", title = "") =>
    `<button class="${cls}" data-action="${action}" data-key="${esc(key)}" ${title ? `aria-label="${esc(title)}" title="${esc(title)}"` : ""}>${content}</button>`;
  const val = (k) => $("#" + k)?.value?.trim() || "";
  const pageSize = 24;
  const covers = new Map();
  let page = 0, loadingCovers = null, requestedPost = null;
  let groupFilter = "",
    lastProject = "",
    jobFilter = "",
    removal = null,
    filter = "",
    section = "posts",
    returnScroll = null,
    editing = null,
    editingBlueprint = null,
    sceneEditor = null,
    version = "draft",
    queuedCapture = null;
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
  const groupById = (id) => space().post_types.find((g) => g.id === id);
  const groupNames = () => Object.fromEntries(space().post_types.map((g) => [g.id, g.name]));
  const groupPicker = (id) => select("group", "Posttype", { "": "Zonder posttype", ...groupNames() }, id || "");
  const groupLabel = (id) => groupById(id)?.name || "Zonder posttype";
  const selectedGroup = () => groupById(groupFilter)?.id || null;
  const week = ["Maandag", "Dinsdag", "Woensdag", "Donderdag", "Vrijdag", "Zaterdag", "Zondag"];
  const colors = ["#ff987e", "#82d2c1", "#b2a1ed", "#8bbdff", "#e1bb73", "#e99cb9", "#a4cb85"];
  const dot = (id) =>
    `<span class="dot" style="background:${colors[space().post_types.findIndex((g) => g.id === id) % colors.length] || "var(--dim)"}"></span>`;
  const jobNames = {
    design: "Blueprint ontwerpen",
    redesign: "Blueprint aanpassen",
    plan: "Storyboard",
    produce: "Volledige post",
    revise: "Wijziging met prompt",
    fragment: "Fragment aanpassen",
    revoice: "Stemvariant",
    build: "Productie",
    render: "Montage renderen",
    image: "AI-beeld",
    script: "Spreektekst",
    search: "Media zoeken",
  };
  const states = { running: "Bezig", pending: "In wachtrij", succeeded: "Geslaagd", failed: "Mislukt" };
  const live = (job) => ["running", "pending"].includes(job.state);
  const producing = (job) => ["produce", "build", "fragment", "render", "revise"].includes(job?.action);
  const canPreview = (post, job) =>
    post?.stage === "plan" && producing(job) && (live(job) || job.state === "failed");
  const previewLabel = (job) => live(job) ? "Montage volgen" : "Montage bekijken";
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
      return `<div class="trashRow">${dot(p.post_type_id)}
        <div><strong>${esc(p.title)}</strong><small>${esc(groupLabel(p.post_type_id))} · ${statuses[p.status]}</small>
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
  const jobLog = createJobLog({ $, emit, popup, btn, icon, esc, live, stateTag });
  const jobTitle = (j) => j.title || (j.project_id === space().project_id && postById(j.project)?.title) || j.project || jobNames[j.action];
  const jobCaption = (j) => `${space().projects[j.project_id]} · ${jobNames[j.action] || j.action}` +
    (j.action === "revoice" ? " · " + picker.label(j.voice, true) : "");
  const logKey = (j) => j.project_id + "|" + j.id;
  function openJobResult({ id, action, project, result_version, start_frame }) {
    if (action === "design" || action === "redesign") return submit("open_design", { design_id: id });
    const post = postById(project);
    if (!post) return toast("Deze post is niet meer beschikbaar.", true);
    if (action === "fragment") return open(project, start_frame);
    if (action === "plan" || post.stage === "plan") return requestPost(project, showPlan);
    if (post.stage === "ready") return emit("video", { project, version: result_version || post.version }, false);
    requestPost(project, idea);
  }
  function blueprintOptions(post) {
    const choices = { "": "Vrije opbouw" };
    if (editing && post.blueprint_name) choices.snapshot = post.blueprint_name + " · opgeslagen versie";
    for (const bp of space().blueprints)
      choices[bp.id] = bp.name + " · " + groupLabel(bp.post_type_id);
    return choices;
  }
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
    const jobKey = (job, action = job.action) =>
      [job.project_id, job.project, action, action === "revoice" ? job.voice : ""].join("|");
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
            : j.state === "running" || (j.action === "revoice" && j.state === "pending")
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
          : p?.stage === "plan"
            ? button("openStoryboard", p.id, icon("film"), "flat", "Storyboard bekijken")
              + (canPreview(p, j) ? button("previewPlan", p.id, icon("cut"), "flat", previewLabel(j)) : "")
          : p?.stage === "ready" && live(j) && producing(j)
            ? button("previewPlan", p.id, icon("cut"), "flat", "Montage volgen")
          : p?.stage === "ready" && j.action === "revoice"
            ? button("allVersions", p.id, icon("history"), "flat", "Versies bekijken")
          : p && !task(j.project)
            ? button(
                "enter",
                p.id,
                icon(p.stage === "ready" ? "cut" : "right"),
                "flat",
                p.stage === "ready" ? "Montage openen" : "Post openen",
              )
            : "";
        const done = j.state === "succeeded";
        const label = !done ? "Logboek openen" : j.action === "revoice" ? "Stemvariant afspelen · " + picker.label(j.voice, true)
          : j.project ? "Post openen" : "Blueprintvoorstel openen";
        return `<article class="jobRow">
          ${button(done ? "jobResult" : "jobLog", logKey(j), "", "jobTarget", label + " · " + jobTitle(j))}
          ${stateTag(j)}
          <div><h3>${esc(jobTitle(j))}</h3><div class="fine">${esc(jobCaption(j))}</div>
            ${detail ? `<p class="taskDetail ${j.state}">${esc(detail)}</p>` : ""}</div>
          <time>${esc(date)}</time>
          <div class="jobActions">${button("jobLog", logKey(j), icon("log") + "Logboek")}${go}</div>
        </article>`;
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
    for (const label of $$("#home [data-post] .jobProgress")) {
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
    return `<div class="versionList" data-project="${esc(p.id)}">${versionRows(p)}</div>`;
  }
  function versionRows(p, count) {
    const { cfg } = current();
    const inEditor = cfg.project === p.id;
    const list = versionOptions(p);
    return list.slice(0, count)
      .map((v, i) => {
        const key = p.id + "|" + v,
          picked = p.final === v;
        const source = inEditor ? (v === "original" ? cfg.defaults : cfg.snapshots?.[v]) : p.history?.[v];
        const title = v === "original" ? "Origineel" : "Versie " + (list.length - i);
        const note = source?.prompt || (v === "original" ? (inEditor ? cfg.settings?.prompt : p.prompt) : "");
        return `<div class="versionRow ${picked ? "picked" : ""}">
      <div class="versionTop">${button("playVersion", key, icon("play") + title, "link", title + " afspelen")}<small>${v !== "original" ? esc(versionLabel(v)) : ""}</small>
      ${button("pickFinal", key, icon("check") + (picked ? "Definitief" : "Kies definitief"), picked ? "selectedFinal" : "flat", picked ? "Definitieve keuze wissen" : "Markeer als definitief")}</div>
      ${source ? `<div class="fine">${icon(source.voice ? "mic" : "mute")} ${esc(picker.label(source.voice, true))}</div>` : ""}
      ${note ? `<details><summary>${esc(note.slice(0, 90))}${note.length > 90 ? "…" : ""}</summary><p>${esc(note)}</p></details>` : ""}
      <div class="variantTools">${button("fromVersion", key, icon("ai") + "Wijzig met prompt", "flat")}
      ${button("voiceVariants", key, icon("mic") + "Stemvarianten")}
      ${inEditor ? button("loadCut", v, icon("cut") + "Laden in montage", "flat", "Kopieer naar je bewerkbare montage") : ""}</div></div>`;
      })
      .join("");
  }
  function refreshVersions() {
    for (const list of $$("#panel:not([hidden]) .versionList, #modal .versionList")) {
      const post = postById(list.dataset.project);
      if (!post || versionOptions(post).length <= list.childElementCount) continue;
      // Completed renders arrive newest first. Keep expanded notes and controls in place.
      const prepend = (p) => {
        if (list.isConnected)
          list.insertAdjacentHTML("afterbegin", versionRows(p, versionOptions(p).length - list.childElementCount));
      };
      if (current().cfg.project === post.id) prepend(post);
      else if (!requestedPost) requestPost(post.id, prepend);
    }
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
  function sourceOptions(p, includeDraft = false) {
    const options = includeDraft ? { draft: "Huidige montage" } : {};
    const list = versionOptions(p);
    list.forEach((v, i) => {
      options[v] =
        (v === "original" ? "Origineel" : "Versie " + (list.length - i) + " · " + versionLabel(v)) +
        (p.final === v ? " · Definitief" : "");
    });
    return options;
  }
  function voiceVariants(p, base) {
    const source = select("voiceBase", "Bronversie", sourceOptions(p), base || p.final || p.version || "original");
    picker.openVariants(source, (voices) =>
      emit("voice_variants", { project: p.id, version: val("voiceBase"), voices }, false),
    );
  }
  function revisePost(p, base) {
    const inEditor = current().cfg.project === p.id;
    popup(
      "Wijzigen met prompt",
      `<p class="description">${esc(p.title)}</p>` +
        select("revisionBase", "Begin met", sourceOptions(p, inEditor), base || (inEditor ? "draft" : p.version)) +
        `<div class="field"><label for="feedback">Wat wil je veranderen?</label><textarea rows="7" id="feedback" placeholder="Zet de titel van scène 3 bovenaan. Zoom iets verder naar links en maak de laatste zin van de caption persoonlijker. Laat de rest gelijk."></textarea></div>`,
      button("submitRevision", p.id, icon("ai") + "Variant renderen", "primary"),
      "Codex past de gekozen versie aan en zet een nieuwe render in de wachtrij. De andere versies, je montage en je definitieve keuze blijven behouden.",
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
    const production = producing(job);
    const preview = canPreview(p, job || latest);
    const actionLabel = preview ? previewLabel(job || latest) : "Storyboard bekijken";
    const previewAction = ready && production ? button("previewPlan", key, icon("cut"), "flat", "Montage volgen")
      : !preview ? "" : job
      ? button("openStoryboard", key, icon("film"), "flat", "Storyboard bekijken")
      : button("jobLog", logKey(latest), icon("log"), "flat", "Logboek openen");
    const art =
      preview || (job && planned)
        ? `<span class="storyOpen">${icon(preview ? "cut" : "film")}${actionLabel}</span>${stateTag(job || latest)}`
        : job && !ready
        ? stateTag(job)
        : ready
          ? ""
          : latest?.state === "failed" ? stateTag(latest)
          : `<span>${icon(planned ? "film" : "pen")}${planned ? "Storyboard" : "Idee"}</span>`;
    const hero = button(
      ready ? "watch" : preview ? "previewPlan" : "enter",
      key,
      art +
        (p.final ? `<span class="finalTag">${icon("check")}Definitief</span>` : "") +
        `${ready ? `<span class="overplay">${icon("play")}</span>` : ""}<small>${durationLabel(p.duration)}</small>`,
      "postArt " + p.stage + (ready ? " composed" : ""),
      ready ? "Video bekijken · " + p.title : planned ? actionLabel + " · " + p.title : p.title,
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
      <div class="fine">${esc(groupLabel(p.post_type_id))}${p.blueprint_name && p.blueprint_name !== groupById(p.post_type_id)?.name ? " · " + esc(p.blueprint_name) : ""} · ${info(p)}</div>
      ${date ? `<p class="schedule">${icon("calendar")} ${esc(date)}</p>` : ""}
      <div class="cardline actionsLine">${job
        ? button(production ? "jobLog" : "jobs", production ? logKey(job) : key, job.state === "running"
          ? icon("play") + `<span class="jobProgress">${esc(job.message || "Bezig")}</span>`
          : icon("clock") + "In wachtrij", "link", production ? "Logboek openen" : "Voortgang bekijken")
        : button("enter", key, icon(ready ? "cut" : planned ? "film" : "pen") +
          (ready ? "Montage" : planned ? "Hervatten" : "Idee bewerken"), ready ? "primary openMontage" : "link")}
      <div>${previewAction}
        ${ready ? button("allVersions", key, icon("history") + "<span>Versies · </span>" + versionOptions(p).length, "flat cardVersions", "Versies bekijken") : ""}
        ${button("variant", key, icon("copy"), "flat", "Variant maken")}${ready ? button("captureFrom", key, icon("layers"), "flat", "Blueprint maken") : ""}${more(key)}</div></div></div></article>`;
  }
  function blueprintCard(t) {
    const bars = t.scenes
      .map(
        (s) =>
          `<span style="flex:${s.frames};background:linear-gradient(160deg,${s.palette?.join(",") || "#695750,#28242d"})"></span>`,
      )
      .join("");
    return `<article class="postcard blueprintCard"><div class="typeArt">${bars}<b>${icon("layers")} ${t.scenes.length} ${t.scenes.length === 1 ? "scène" : "scènes"}</b></div>
      <div class="cardpad"><h2>${esc(t.name)}</h2>
      <div class="fine">${esc(groupLabel(t.post_type_id))} · ${info(t)} · ${t.width} × ${t.height} px</div>
      <div class="cardline actionsLine">${button("useBlueprint", t.id, icon("plus") + "Gebruik blueprint", "link")}${button("editBlueprint", t.id, "Bewerken", "flat", "Bewerken · " + t.name)}</div></div></article>`;
  }
  function pageHeading(title, topic, description) {
    if (!description) return `<h1>${esc(title)}</h1>`;
    return `<h1>${esc(title)}<button class="pageInfo" popovertarget="pageHelp" aria-label="Uitleg over ${topic}">${icon("info")}</button></h1>
      <div id="pageHelp" popover>${esc(description)}</div>`;
  }
  function home() {
    postMenu.close();
    $$("[data-section]").forEach((b) => b.classList.toggle("active", section === b.dataset.section));
    if (section === "planner") {
      $("#home").innerHTML =
        `<div id="collection"><div class="collectionBody plannerBody">${planner.view()}</div></div>`;
      return;
    }
    const { post_types: groups, posts, blueprints } = space();
    if (groupFilter && groupFilter !== ":none" && !groupById(groupFilter)) groupFilter = "";
    if (section === "postTypes") {
      $("#home").innerHTML = `<div id="collection"><div class="collectionBody postTypesBody">${postTypesView()}</div></div>`;
      return;
    }
    const blue = section === "blueprints",
      queueMode = section === "jobs";
    const items = blue ? blueprints : posts;
    const counts = new Map();
    for (const item of items) {
      const key = item.post_type_id || ":none";
      counts.set(key, (counts.get(key) || 0) + 1);
    }
    if (groupFilter === ":none" && !counts.has(groupFilter)) groupFilter = "";
    const activeType = selectedGroup();
    const filtered = !groupFilter ? items : items.filter((item) => item.post_type_id === activeType);
    const inFolder = section === "posts" ? filtered : [];
    const visible = filter ? inFolder.filter((p) => p.status === filter) : inFolder;
    if (section === "posts") page = Math.max(0, Math.min(page, Math.ceil(visible.length / pageSize) - 1));
    const shown = visible.slice(page * pageSize, (page + 1) * pageSize);
    const pagination = pager(visible.length);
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
        `${id ? dot(id) : icon("grid")}<span>${esc(name)}</span><small>${id ? counts.get(id) || 0 : items.length}</small>`,
        "group " + (!queueMode && groupFilter === id ? "sel" : ""),
        name,
      );
    const heading = groupFilter ? groupLabel(groupFilter) : blue ? "Blueprints" : "Alle posts";
    const help = blue ? "Een blueprint is een sjabloon voor de opbouw, timing en stijl van je video." : "";
    const actions = blue
      ? `<div class="postPageActions blueprintActions">
          ${posts.some((p) => p.stage === "ready") ? btn("selectSource", "Vanuit montage", "film", "flat") : ""}
          ${btn("newBlueprint", "Zelf maken", "plus")}
          ${btn("designPrompt", "Ontwerpen met AI", "ai", "primary")}
        </div>`
      : `<div class="postPageActions">
          ${discarded().length ? btn("trash", "Prullenbak · " + discarded().length, "remove", "flat") : ""}
          ${inFolder.length ? `<button class="primary" data-action="new" id="newPost">${icon("plus")}Nieuwe post</button>` : ""}
        </div>`;
    const titleRow = `<div class="cardline">${pageHeading(heading, "blueprints", help)}${actions}</div>`;
    const content =
      () => `${inFolder.length ? `<div class="postFilters"><div class="filters">${filters}</div>${pagination}</div>` : ""}
      <div class="postgrid">${blue ? filtered.map(blueprintCard).join("") : shown.map(card).join("")}
      ${!blue && !inFolder.length ? button("new", "", `<b>${icon("plus")}</b>Nieuwe post<small>Begin met een prompt of een blueprint</small>`, "addPost") : ""}</div>
      ${pagination}
      ${!blue && filter && inFolder.length && !visible.length ? `<div class="noitems">Geen posts met deze status. ${btn("clear", "Alle posts tonen", "right", "link")}</div>` : ""}`;
    $("#home").innerHTML = `<aside id="groups" aria-label="Filter op posttype">
      <div class="folderList">${groupButton("", blue ? "Alle blueprints" : "Alle posts")}${groups.map((g) => groupButton(g.id, g.name)).join("")}
        ${counts.has(":none") ? groupButton(":none", "Zonder posttype") : ""}</div>
    </aside>
    <div id="collection"><div class="collectionBody">${queueMode ? '<div id="jobView"></div>' : titleRow + content()}</div></div>`;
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
      groupFilter = filter = jobFilter = "";
      returnScroll = null;
      if (section !== "planner" || cfg.reply?.action !== "switch_project") {
        section = "posts";
        planner.reset();
      }
      lastProject = space().project_id;
      queuedCapture = null;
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
      $("#projects").title = post?.title || cfg.title || "Terug naar posts";
      $("#projects").setAttribute("aria-label", "Terug naar posts");
    }
  }
  function projectName(key) {
    editing = key || "";
    popup(
      key ? "Project hernoemen" : "Nieuw project",
      input("groupName", "Projectnaam", space().projects[key] || "", "Naam van je app of bedrijf"),
      btn("saveProject", key ? "Opslaan" : "Project aanmaken", "check", "primary"),
    );
    $("#groupName").focus();
  }
  function postTypeCounts(id) {
    const count = (rows) => rows.filter((item) => item.post_type_id === id).length;
    return {
      name: groupLabel(id),
      posts: count(space().posts),
      blueprints: count(space().blueprints),
      trash: count(space().trash),
    };
  }
  function postTypesView() {
    const rows = space().post_types.map(({ id, name }) => {
      const counts = postTypeCounts(id);
      const link = (action, count, label) =>
        button(action, id, `${count}${icon("right")}`, "flat typeCount", label + " · " + name);
      return `<tr>
        <th scope="row">${button("editGroup", id, dot(id) + "<span>" + esc(name) + "</span>", "flat typeLabel", "Bewerken · " + name)}</th>
        <td>${link("groupPosts", counts.posts, "Posts")}</td>
        <td>${link("groupBlueprints", counts.blueprints, "Blueprints")}</td>
        <td><div class="typeTools">
          ${button("editGroup", id, icon("pen"), "flat", "Bewerken · " + name)}
          ${button("askDeleteGroup", id, icon("remove"), "flat typeDelete", "Verwijderen · " + name)}
        </div></td>
      </tr>`;
    }).join("");
    const heading = pageHeading("Posttypes", "posttypes", "Met posttypes groepeer je posts en blueprints zodat je ze makkelijk terugvindt.");
    return `<div class="cardline">${heading}${btn("addGroup", "Nieuw posttype", "plus", "primary")}</div>
      ${rows ? `<table class="postTypeList" aria-label="Posttypes">
        <thead><tr><th>Naam</th><th>Posts</th><th>Blueprints</th><th aria-label="Acties"></th></tr></thead>
        <tbody>${rows}</tbody></table>` : '<p class="noitems">Dit project heeft nog geen posttypes.</p>'}`;
  }
  function groupName(key) {
    editing = key;
    popup(
      key ? "Posttype bewerken" : "Nieuw posttype",
      input("groupName", "Naam van dit posttype", groupById(key)?.name || ""),
      (key ? button("askDeleteGroup", key, icon("remove") + "Verwijderen", "flat removePost") : "") +
        btn("saveGroup", key ? "Opslaan" : "Posttype aanmaken", "check", "primary"),
    );
    $("#groupName").focus();
  }
  function askDeleteGroup(key) {
    const counts = postTypeCounts(key);
    removal = { post_type_id: key, confirmation: counts };
    const number = (n, label) => `${n} ${label}${n === 1 ? "" : "s"}`;
    const linked = [number(counts.posts, "post"), number(counts.blueprints, "blueprint")];
    if (counts.trash) linked.push(number(counts.trash, "post") + " in de prullenbak");
    popup(
      "Posttype verwijderen?",
      `<div class="typeWarning"><p>Weet je zeker dat je <strong>${esc(counts.name)}</strong> wilt verwijderen?</p>
        <b>${linked.join(" · ")}</b>
        <p>Posts en blueprints blijven bewaard zonder posttype. Dit posttype verdwijnt ook uit de planner.</p></div>`,
      btn("close", "Annuleren", "", "flat") + btn("deleteGroup", "Posttype verwijderen", "remove", "danger"),
    );
    $("#modal .foot .flat").focus();
  }
  function weekday(day) {
    editing = day;
    popup(
      week[day] + " · Weekritme",
      `<p class="description">Kies welke posttypes elke ${week[day].toLowerCase()} terugkomen. Uitzonderingen op specifieke datums blijven behouden.</p>
    <div class="dayOptions">${space()
      .post_types.map(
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
      input("postName", "Naam van de post", p.title) +
        groupPicker(p.post_type_id) +
        select("status", "Publicatiestatus", statuses, p.status) +
        dateField(p.planned_date || "", p.status !== "concept") +
        `<div class="field" id="whenField" ${p.status === "concept" ? "hidden" : ""}><label for="when">Datum en tijd · optioneel</label><input type="datetime-local" id="when" value="${esc(p.when)}"></div>
       <p class="description">Je beheert de planning hier zelf. InstaRocket plaatst niets automatisch.</p>`,
      removeButton(p.id) + btn("saveMeta", "Opslaan", "check", "primary"),
    );
  }
  function musicField(p) {
    const track = p.music_track || "";
    const names = new Set([...(current().cfg.music_tracks || []), track].filter(Boolean));
    const tracks = Object.fromEntries([...names].map((name) => [name, name]));
    return `<div id="musicControl">
      <label class="musicSwitch" for="musicEnabled">Achtergrondmuziek
        <input id="musicEnabled" type="checkbox" role="switch" ${p.background_music ? "checked" : ""}>
      </label>
      <div id="musicOptions" ${p.background_music ? "" : "hidden"}>
        <div class="musicSelect">
          ${select("musicTrack", "Nummer", { "": "AI laten zoeken", ...tracks }, track)}
          <input type="file" id="musicUpload" accept="audio/*" hidden>
          ${btn("chooseMusic", "Uploaden", "export", "secondary")}
        </div>
        <div class="field" id="musicDirection" ${track ? "hidden" : ""}>
          <label for="musicPrompt">Muziekstijl · optioneel</label>
          <textarea id="musicPrompt" rows="2" placeholder="Laat AI passende muziek kiezen">${esc(p.music_prompt || "")}</textarea>
        </div>
      </div>
    </div>`;
  }
  function musicValues() {
    return { background_music: $("#musicEnabled").checked, music_track: val("musicTrack"), music_prompt: val("musicPrompt") };
  }
  function finishingField(p) {
    return `<div class="field"><label for="finishing">Vrije AI-regie · optioneel</label>
      <textarea rows="3" id="finishing" placeholder="Wat moet AI zelf bouwen of aanpassen bij het renderen?">${esc(p.finishing || "")}</textarea></div>`;
  }
  function sizeFields(p, blueprint = false) {
    const w = p.width || 1080,
      h = p.height || 1920,
      key = w + "x" + h;
    const timing = blueprint
      ? ""
      : `<div class="timefield field"><label for="duration">Duur (sec.)</label><input type="number" id="duration" value="${p.duration || 30}" min="0" step="any"></div>`;
    return `<div class="formrow">${select("shape", "Beeldformaat", formats, formats[key] ? key : "custom")}${timing}</div>
    <div id="pixels" class="formrow" ${formats[key] ? "hidden" : ""}>${["width", "height"].map((k, i) => `<div class="field"><label for="${k}">${i ? "Hoogte" : "Breedte"} in pixels</label><input type="number" min="2" step="2" id="${k}" value="${i ? h : w}"></div>`).join("")}</div>
    <div class="formrow">${picker.field("speaker", "Voice-over", p.voice ?? defaultPiper(current().cfg.voices))}${blueprint ? "" : select("reelmode", "Beeldbron", sources, p.mode || "auto")}</div>${musicField(p)}${finishingField(p)}`;
  }
  function params() {
    const [width, height] =
      val("shape") === "custom" ? [+val("width"), +val("height")] : val("shape").split("x").map(Number);
    return {
      width, height, voice: val("speaker"),
      ...($("#duration") ? { duration: +val("duration"), mode: val("reelmode") } : {}),
      ...musicValues(), finishing: val("finishing"),
    };
  }
  function idea(p = {}, duplicate = false, blueprint_id = "", date = "") {
    editing = duplicate ? "" : p.id || "";
    const selectedDay = section === "planner" && !p.id ? planner.defaults() : null;
    const planned = date || selectedDay?.date || (!duplicate && p.planned_date) || "";
    const target = "post_type_id" in p ? p.post_type_id
      : blueprint_id ? blueprintById(blueprint_id)?.post_type_id
      : selectedDay ? selectedDay.post_type_id : selectedGroup();
    const choices = blueprintOptions(p);
    const selected = blueprint_id || (editing && p.blueprint_name ? "snapshot" : p.blueprint_id || "");
    popup(
      duplicate ? "Variant maken" : editing ? "Postidee" : "Nieuwe post",
      `<div class="formrow">${groupPicker(target)}${select("blueprintChoice", "Blueprint", choices, selected)}</div>` +
        '<div class="formrow">' +
        input(
          "postName",
          "Titel · optioneel",
          duplicate ? "" : p.title || "",
          "Titel van je post",
        ) +
        (!editing || p.status === "concept" ? dateField(planned) : "") +
        "</div>" +
        `<div id="blueprintSpecs"></div><div class="field"><label id="briefLabel" for="brief">Prompt</label><textarea rows="7" id="brief">${esc(p.prompt)}</textarea></div>
      <div id="customSpec">${sizeFields(p)}</div>`,
      (editing ? removeButton(editing) : "") +
        btn("saveIdea", "Idee opslaan", "", "flat") +
        btn("plan", "Alleen storyboard", "ai") +
        btn("produce", "Post in wachtrij", "plus", "primary"),
    );
    updateBlueprint();
  }
  function updateBlueprint() {
    const id = val("blueprintChoice"),
      t = blueprintById(id);
    const original = postById(editing);
    const s = id === "snapshot" ? original : t;
    $("#briefLabel").textContent = s ? "Onderwerp en aanwijzingen voor deze post" : "Prompt";
    $("#brief").placeholder = s
      ? "Waar gaat deze post over? Geef concrete details voor het storyboard."
      : "Beschrijf je onderwerp, doelgroep en sfeer.";
    $("#customSpec").hidden = !!s;
    const counts = t ? blueprintImages(t) : "";
    $("#blueprintSpecs").innerHTML = s
      ? `<div class="briefcard">${icon("layers")} ${t ? t.scenes.length + (t.scenes.length === 1 ? " scène · " : " scènes · ") : ""}${dimensions(s)} · ${s.width} × ${s.height} px <small>${esc(picker.label(s.voice, true))}${counts ? " · " + counts : ""}</small></div>`
      : "";
  }
  const designButton = () => btn("startDesign", "Blueprint ontwerpen", "ai", "primary");
  function designPrompt() {
    popup(
      "Blueprint ontwerpen met AI",
      groupPicker(selectedGroup()) +
        `<div class="field"><label for="designBrief">Beschrijf je video</label>
        <textarea id="designBrief" rows="9" placeholder="Wat wil je laten zien? Denk aan de opbouw, het tempo en de sfeer."></textarea></div>
        <div id="designStatus" role="status" aria-live="polite"></div>`,
      designButton(),
    );
    $("#designBrief").focus();
  }
  function capture(t = null, proposal = null) {
    editingBlueprint = t;
    version = proposal ? "new" : "draft";
    const { cfg, doc } = current();
    const base = t || proposal;
    const target = base && "post_type_id" in base ? base.post_type_id
      : queuedCapture ?? selectedGroup() ?? postById(cfg.project)?.post_type_id;
    const style = base || cfg.settings.blueprint || {};
    const specs = base || {
      ...cfg.settings, ...doc,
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
        `<div class="formrow">${input("blueprintName", "Naam van de blueprint", base?.name || "")}${groupPicker(target)}</div>` +
        (options ? select("fromVersion", "Neem de opbouw over van", options, version) : "") +
        sizeFields(specs, true) +
        `<div class="field"><label for="instructions">Stijl en vertelwijze</label><textarea rows="6" id="instructions">${esc(style.instructions || "")}</textarea></div>
        <div class="field"><label for="bpPublication">Instructies voor caption en hashtags</label><textarea rows="3" id="bpPublication">${esc(style.publication || "")}</textarea></div>
        </div><div id="bpFocus" hidden></div></div>
      </div>`,
      `<div id="bpTiming"></div>` +
        (!cfg.project ? btn("saveBlueprintAndUse", "Opslaan en post maken", "", "flat") : "") +
        btn("saveBlueprint", t ? "Wijzigingen opslaan" : "Blueprint opslaan", "check", "primary"),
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
      ...params(), name: $("#blueprintName").value, instructions: $("#instructions").value,
      publication: $("#bpPublication").value, scenes: sceneEditor.save(),
    };
  }
  function loadDraft(value, focus) {
    $("#blueprintName").value = value.name;
    $("#instructions").value = value.instructions;
    $("#bpPublication").value = value.publication;
    $("#musicControl").outerHTML = musicField(value);
    $("#finishing").value = value.finishing || "";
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
      ...data, post_type_id: val("group"),
      blueprint_id: editingBlueprint?.id || "", blueprint_revision: editingBlueprint?.blueprint_revision,
    }),
    describe: (field, value) => {
      if (field === "frames") return durationLabel(value / 30);
      if (field === "palette") return value?.join(" · ");
      if (field === "voice") return picker.label(value, true);
      if (field === "background_music") return value ? "Aan" : "Uit";
      return sceneEditor.choices[field]?.[value] ?? value;
    },
  });
  function speech(doc) {
    $("#panel").innerHTML =
      `<div class="cardline"><h1>Voice-over</h1><div class="cardline">
      ${button("voiceVariants", current().cfg.project, icon("mic") + "Stemvarianten", "secondary")}
      ${btn("writeScript", "Spreektekst met AI", "ai", "aiBtn")}</div></div>
    <div class="block">${picker.field("voice", "Stem voor deze post", doc.voice || "")}
    <p class="description">Beluister de stemmen via de stemkeuze of speel je eigen tekst per scène af. Een leeg veld laat de scène stil. De muziek wordt automatisch zachter tijdens de voice-over.</p>
    <div id="listenArea" role="status"></div></div>
    <div class="block">${doc.scenes
      .map(
        (s, i) => `<div class="speakline">
      <span>${pad(i + 1)}</span><div><label for="line${i}">${esc(s.title)} <small> · ${seconds(s.frames)}</small></label>
      <textarea class="narrate" rows="2" data-i="${i}" id="line${i}" placeholder="Wat hoort de kijker?">${esc(s.narration)}</textarea></div>
      ${button("hear", i, icon("play"), "secondary", "Beluister scène " + (i + 1))}</div>`,
      )
      .join("")}</div>`;
  }
  function change(e) {
    switch (e.target.id) {
      case "musicEnabled":
        $("#musicOptions").hidden = !e.target.checked;
        break;
      case "musicTrack":
        $("#musicDirection").hidden = !!e.target.value;
        break;
      case "musicUpload": {
        const input = e.target, file = input.files[0];
        if (!file) break;
        const reader = new FileReader();
        reader.onload = () => {
          if (input.isConnected) emit("upload_music", { name: file.name, bytes: reader.result.split(",")[1] }, false);
        };
        reader.onerror = () => toast("Het audiobestand kon niet worden gelezen.", true);
        reader.readAsDataURL(file);
        input.value = "";
        break;
      }
      case "activeProject": {
        requestedPost = null;
        const id = val("activeProject");
        $("#activeProject").value = space().project_id;
        if (id === "+") projectName("");
        else if (id === ":rename") projectName(space().project_id);
        else if (id !== space().project_id) emit("switch_project", { target_project: id }, false);
        break;
      }
      case "blueprintChoice":
        updateBlueprint();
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
        const cut = sourceCut();
        const key = cut.width + "x" + cut.height;
        $("#shape").value = formats[key] ? key : "custom";
        $("#pixels").hidden = !!formats[key];
        $("#width").value = cut.width;
        $("#height").value = cut.height;
        $("#musicControl").outerHTML = musicField(cut);
        $("#finishing").value = sourceCut().finishing || "";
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
    if (a === "chooseMusic") {
      $("#musicUpload").click();
      return true;
    }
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
      case "blueprints":
      case "postTypes":
      case "jobs":
        section = a;
        page = 0;
        if (a === "planner" || a === "postTypes") groupFilter = "";
        filter = jobFilter = "";
        home();
        if (a === "jobs") emit("refresh", {}, false);
        else if (cfg.global_queue) emit("queue_scope", { global_queue: false }, false);
        else emit("poll", {}, false);
        break;
      case "olderJobs":
        emit("older_jobs", {}, false);
        return;
      case "jobLog": {
        const job = jobs().find((j) => logKey(j) === key);
        if (job) jobLog.open(job, jobTitle(job), jobCaption(job));
        break;
      }
      case "jobResult": {
        const job = jobs().find((j) => logKey(j) === key);
        if (!job) break;
        if (job.project_id === space().project_id) openJobResult(job);
        else emit("switch_project", {
          target_project: job.project_id,
          queueResult: { id: job.id, action: job.action, project: job.project, result_version: job.result_version,
                         start_frame: job.start_frame },
        }, false);
        break;
      }
      case "olderLog":
      case "retryLog":
        jobLog.request(a === "olderLog");
        break;
      case "scope":
        jobFilter = "";
        emit("queue_scope", { global_queue: key === "all" }, false);
        break;
      case "jobFilter":
        jobFilter = key;
        refreshQueue();
        break;
      case "groupPosts":
      case "groupBlueprints":
      case "group":
        if (a === "groupPosts") section = "posts";
        if (a === "groupBlueprints") section = "blueprints";
        groupFilter = key;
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
        submit("save_post_type", { name: val("groupName"), post_type_id: editing || null });
        break;
      case "askDeleteGroup":
        askDeleteGroup(key);
        break;
      case "deleteGroup":
        submit("delete_post_type", removal);
        break;
      case "weekday":
        weekday(+key);
        break;
      case "saveDay":
        submit("weekday", { day: editing, post_type_ids: $$(".dayGroup:checked").map((el) => el.value) });
        break;
      case "new":
        idea();
        break;
      case "variant":
        requestPost(key, (post) => idea(post, true));
        break;
      case "useBlueprint":
        idea({}, false, key);
        break;
      case "saveIdea":
      case "plan":
      case "produce":
        submit(a === "saveIdea" ? "idea" : a, {
          post: editing,
          title: val("postName"),
          planned_date: val("plannedDate"),
          post_type_id: val("group"),
          blueprint_id: val("blueprintChoice") === "snapshot" ? null : val("blueprintChoice") || null,
          keep_snapshot: val("blueprintChoice") === "snapshot",
          prompt: val("brief"),
          ...params(),
        });
        break;
      case "openStoryboard":
        requestPost(key, showPlan);
        break;
      case "previewPlan":
        open(key);
        break;
      case "enter": {
        const post = postById(key);
        const job = task(key);
        if (producing(job)) {
          if (post.stage === "idea") jobLog.open(job, jobTitle(job), jobCaption(job));
          else open(key);
          break;
        }
        if (job && post.stage !== "plan") {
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
        revisePost(postById(cfg.project));
        break;
      case "voiceVariants":
      case "fromVersion":
      case "pickFinal":
      case "playVersion": {
        const [project, version] = key.split("|");
        const p = postById(project);
        if (a === "voiceVariants") voiceVariants(p, version);
        else if (a === "fromVersion") revisePost(p, version);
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
          post_type_id: val("group") || null,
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
          toast("Beschrijf eerst je video.", true);
          break;
        }
        submit("design", { brief, post_type_id: val("group") });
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
                    icon("film") + esc(groupLabel(p.post_type_id)) + " · " + esc(p.title) + icon("right"),
                    "option",
                  ),
                )
                .join(""),
        );
        break;
      }
      case "captureFrom":
        queuedCapture = selectedGroup() || postById(key).post_type_id || "";
        close();
        open(key);
        break;
      case "editBlueprint":
        capture(blueprintById(key));
        break;
      case "saveBlueprintAndUse":
      case "saveBlueprint": {
        const t = editingBlueprint;
        if (!val("blueprintName")) {
          sceneEditor.action("bpSelect", "-1");
          toast("Geef de blueprint een naam.");
          $("#blueprintName").focus();
          break;
        }
        const fromPost = !t && version !== "new";
        const { scenes, ...settings } = blueprintDraft();
        submit(
          "blueprint",
          {
            ...settings,
            post_type_id: val("group"),
            blueprint_id: t?.id || "",
            blueprint_revision: t?.blueprint_revision,
            ...(fromPost ? { post: cfg.project, version, snapshot: version === "original" ? cfg.originalRevision : sourceCut().snapshot } : {}),
            scene_specs: scenes,
            use_after_save: a === "saveBlueprintAndUse",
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
          `<div class="field"><label for="direction">Extra regie · optioneel</label><textarea rows="6" id="direction" placeholder="Vertel alsof je zelf op pad bent. Korte, levendige zinnen."></textarea></div><p class="description">Codex gebruikt de postprompt en je huidige scèneteksten. Je kunt de nieuwe zinnen aanpassen of ongedaan maken. Dezelfde opdracht hergebruikt de bewaarde tekst.</p>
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
    if (r.action === "upload_music") {
      const field = $("#musicTrack");
      if (field && command.project_id === space().project_id) {
        field.add(new Option(r.track, r.track, true, true));
        $("#musicDirection").hidden = true;
      }
      return;
    }
    if (r.action === "job_log") return jobLog.reply(r, command);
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
        const bp = blueprintById(r.blueprint_id);
        const same = bp && bp.blueprint_revision === r.blueprint_revision;
        if (same) capture(bp);
        else capture(null, { ...r.original, post_type_id: r.proposal.post_type_id });
        loadDraft(r.original, r.focus);
        changes.review(r, r.blueprint_id && !same);
      }
      return;
    }
    if (r.action === "design") {
      const status = $("#designStatus");
      if (!status || val("designBrief") !== command.brief || val("group") !== command.post_type_id) {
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
      capture(null, r.proposal);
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
    if (r.action === "revise" || r.action === "voice_variants") {
      close();
      if (!cfg.project) refreshHome();
      const what = r.action === "revise" ? "Wijziging" : r.count === 1 ? "1 stemvariant" : r.count + " stemvarianten";
      toast(what + " toegevoegd aan de wachtrij");
      return;
    }
    if (r.action === "open" && queuedCapture !== null && cfg.project) {
      capture();
      queuedCapture = null;
      return;
    }
    if (["refresh", "poll", "queue_scope"].includes(r.action)) {
      if (!cfg.delta) refreshVersions();
      if (!cfg.project && section !== "jobs" && !cfg.delta) {
        refreshHome();
        if (!$("#shade").hidden && $("#trashList")) showTrash();
      }
      return;
    }
    if (r.action === "save_post_type" || r.action === "delete_post_type") {
      if (groupFilter === r.deleted_post_type_id) groupFilter = "";
      close();
      removal = null;
      refreshHome();
      toast(r.deleted_post_type_id ? "Posttype verwijderd" : `Posttype opgeslagen · ${groupLabel(r.post_type_id)}`);
      return;
    }
    if (
      ![
        "switch_project",
        "project_name",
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
    const stayInBlueprints = section === "blueprints" && r.action === "blueprint";
    if (groupFilter && "post_type_id" in r && !stayInPlanner && !stayInBlueprints && !editingPost)
      groupFilter = r.post_type_id || ":none";
    close();
    if (r.action === "blueprint") {
      section = "blueprints";
      if (!cfg.project) refreshHome();
      else open("");
      if (command.use_after_save && !cfg.project) idea({}, false, r.blueprint_id);
      else toast("Blueprint opgeslagen");
    } else if (r.action !== "script") {
      if (!editingPost) {
        page = 0;
        if (!stayInPlanner && r.action !== "weekday") section = "posts";
        filter = "";
      }
      if (cfg.global_queue && section !== "jobs") emit("queue_scope", { global_queue: false }, false);
      if (editingPost && !cfg.project) refreshHome();
      else setup();
      if (r.action === "switch_project" && command.queueResult) return openJobResult(command.queueResult);
      if (["plan", "produce", "build"].includes(r.action))
        toast((r.action === "plan" ? "Storyboard" : "Productie") + " toegevoegd aan de wachtrij");
      else if (r.action !== "switch_project") toast("Opgeslagen");
    }
  }
  return {
    setup,
    home,
    refreshHome,
    speech, musicField, musicValues, finishingField, voiceField: picker.field, select,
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
