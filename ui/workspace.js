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
  const postById = (id) => space().posts.find((p) => p.id === id);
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
  let folder = "",
    lastProject = "",
    jobFilter = "",
    createAfter = false,
    filter = "",
    section = "posts",
    editing = null,
    editingType = null,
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
  const dimensions = (p) => `${ratio(p.width, p.height)} · ${p.duration} s`;
  const info = (p) => dimensions(p) + (p.voice ? " · " + esc(picker.label(p.voice)) : "");
  const groupById = (id) => space().groups.find((g) => g.id === id);
  const groupNames = () => Object.fromEntries(space().groups.map((g) => [g.id, g.name]));
  const groupPicker = (id) => select("group", "Posttype", groupNames(), id);
  const week = ["Maandag", "Dinsdag", "Woensdag", "Donderdag", "Vrijdag", "Zaterdag", "Zondag"];
  const colors = ["#ff987e", "#82d2c1", "#b2a1ed", "#8bbdff", "#e1bb73", "#e99cb9", "#a4cb85"];
  const dot = (id) =>
    `<span class="dot" style="background:${colors[space().groups.findIndex((g) => g.id === id) % colors.length] || colors[0]}"></span>`;
  const jobNames = {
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
  const task = (id) => jobs().find((j) => j.project === id && live(j));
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
    const symbol = new Map([
      ["falcotravel", "send"],
      ["faunamap", "leaf"],
      ["landrivals", "layers"],
    ]).get(id);
    const initials = (name.match(/\p{Lu}/gu) || Array.from(name)).slice(0, 2).join("").toUpperCase();
    return `<span aria-hidden="true" class="projectMark ${symbol || ""}" data-initials="${esc(initials)}">${symbol ? icon(symbol) : ""}</span>`;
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
    const ordered = [...queue.filter(live).reverse(), ...queue.filter((j) => !live(j))];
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
          j.state === "failed" &&
          queue.some(
            (later) =>
              later.action === j.action &&
              later.project === j.project &&
              later.state === "succeeded" &&
              later.created > j.created,
          );
        const detail =
          j.state === "failed"
            ? (recovered ? "Later alsnog geslaagd. Eerdere fout · " : "") + j.error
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
    <div class="jobs">${list || `<div class="noitems">${icon("clock")}<h2>${queue.length ? "Geen taken met deze status" : "Nog geen opdrachten"}</h2><p>${queue.length ? "Kies een ander filter." : "Nieuwe taken en afgeronde renders vind je hier terug."}</p></div>`}</div>`;
  }
  function refreshQueue() {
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
        const note = source?.prompt || (v === "original" ? p.prompt : "");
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
  function card(p) {
    const ready = p.stage === "ready",
      planned = p.stage === "plan",
      key = p.id;
    const job = task(key);
    const art =
      job && !ready
        ? stateTag(job)
        : ready
          ? (p.photos || [])
              .map(
                (src) =>
                  (p.format ? `<img class="wash" src="${src}" alt="">` : "") + `<img src="${src}" alt="">`,
              )
              .join("")
          : `<span>${icon(planned ? "film" : "pen")}${planned ? "Storyboard" : "Idee"}</span>`;
    const hero = button(
      ready ? "watch" : "enter",
      key,
      art +
        (p.final ? `<span class="finalTag">${icon("check")}Definitief</span>` : "") +
        `${ready ? `<span class="overplay">${icon("play")}</span>` : ""}<small>${p.duration} s</small>`,
      "postArt " + p.stage + (p.format && ready ? " fauna" : ""),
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
      <div class="cardline actionsLine">${button("enter", key, job ? icon("clock") + "Wachtrij" : icon(ready ? "cut" : planned ? "film" : "pen") + (ready ? "Montage" : planned ? "Hervatten" : "Idee bewerken"), "link")}
      <div>${button("variant", key, icon("copy"), "flat", "Variant maken")}${ready ? button("captureFrom", key, icon("layers"), "flat", "Blueprint maken") : ""}${more(key)}</div></div></div></article>`;
  }
  function typeCard(t) {
    const bars = t.scenes
      .map(
        (s) =>
          `<span style="flex:${s.frames};background:linear-gradient(160deg,${s.palette?.join(",") || "#695750,#28242d"})"></span>`,
      )
      .join("");
    return `<article class="postcard blueprintCard"><div class="typeArt">${bars}<b>${icon("layers")} ${t.scenes.length} scènes</b></div>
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
    const inFolder = posts.filter((p) => !folder || p.folder === folder);
    const visible = inFolder.filter((p) => !filter || p.status === filter);
    const blue = section === "types",
      queueMode = section === "jobs";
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
        `${id ? dot(id) : icon("grid")}<span>${esc(name)}</span><small>${(blue ? types : posts).filter((p) => !id || p.folder === id).length}</small>`,
        "group " + (!queueMode && folder === id ? "sel" : ""),
        name,
      );
    const heading = folder ? esc(groupById(folder).name) : blue ? "Blueprints" : "Alle posts";
    const help = blue
      ? `<button class="blueprintInfo" popovertarget="blueprintHelp" aria-label="Uitleg over blueprints">${icon("info")}</button>`
      : "";
    const actions = blue
      ? groups.length ? btn("selectSource", "Blueprint maken", "plus", "secondary") : ""
      : `<div class="postPageActions">
          ${discarded().length ? btn("trash", "Prullenbak · " + discarded().length, "remove", "flat") : ""}
          ${inFolder.length ? `<button class="primary" data-action="new" id="newPost">${icon("plus")}Nieuwe post</button>` : ""}
        </div>`;
    const titleRow = `<div class="cardline"><h1>${heading}${help}${folder ? button("editGroup", folder, icon("sliders"), "flat", "Posttype bewerken") : ""}</h1>${actions}</div>
      ${blue ? `<div id="blueprintHelp" popover>Kies een vaste opbouw, timing en stijl voor een nieuw onderwerp.</div>` : ""}`;
    const content =
      () => `${!blue && inFolder.length ? `<div class="filters">${filters}</div>` : ""}
      <div class="postgrid">${blue ? blueprints.map(typeCard).join("") : visible.map(card).join("")}
      ${!blue && !inFolder.length ? button("new", "", `<b>${icon("plus")}</b>Nieuwe post<small>Begin met een prompt of een blueprint</small>`, "addPost") : ""}</div>
      ${blue && !blueprints.length ? `<div class="noitems">${icon("layers")}<h2>Nog geen blueprints</h2><p>Kies een gemonteerde post en bewaar de opbouw, timing en stijl.</p>${btn("selectSource", "Kies een montage", "film", "secondary")}</div>` : ""}
      ${!blue && filter && inFolder.length && !visible.length ? `<div class="noitems">Geen posts met deze status. ${btn("clear", "Alle posts tonen", "right", "link")}</div>` : ""}`;
    const empty = () =>
      `<div class="noitems firstGroup">${icon("layers")}<h2>Je eerste posttype voor ${esc(space().projects[space().project_id])}</h2><p>Groepeer je posts per onderwerp of rubriek.</p>${btn("addGroup", "Nieuw posttype", "plus", "primary")}</div>`;
    $("#home").innerHTML = `<aside id="groups">
      <div class="projectLabel">Posttypes</div>
      <div class="folderList">${groupButton("", blue ? "Alle blueprints" : "Alle posts")}${groups.map((g) => groupButton(g.id, g.name)).join("")}</div>
      ${btn("addGroup", "Nieuw posttype", "plus", "flat addProject")}
    </aside>
    <div id="collection"><div class="collectionBody">${queueMode ? '<div id="jobView"></div>' : titleRow + (groups.length ? content() : empty())}</div></div>`;
    refreshQueue();
  }
  function refreshHome() {
    const top = $("#collection").scrollTop,
      side = $("#groups")?.scrollTop,
      left = $("#groups")?.scrollLeft;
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
      folder = filter = jobFilter = "";
      if (section !== "planner" || cfg.reply?.action !== "switch_project") {
        section = "posts";
        planner.reset();
      }
      lastProject = space().project_id;
      queuedCapture = "";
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
    const post = postById(cfg.project);
    if (post && section !== "types") folder = post.folder;
    if (!groupById(folder)) folder = "";
    if (isHome) {
      projectBar();
      $("#panel").hidden = true;
      $("#editing").hidden = true;
      home();
    } else {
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
        input("groupName", "Naam van dit posttype", group?.name || "", 80, "Bijvoorbeeld Vogelreizen") +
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
  function sizeFields(p, count = 0) {
    const w = p.width || 1080,
      h = p.height || 1920,
      key = w + "x" + h;
    return `<div class="formrow"><div>${select("shape", "Beeldformaat", formats, formats[key] ? key : "custom")}</div><div class="timefield field"><label for="duration">Duur (sec.)</label><input type="number" id="duration" value="${p.duration || 30}" min="${Math.max(12, 2 * count)}" max="60"></div></div>
    <div id="pixels" class="formrow" ${formats[key] ? "hidden" : ""}>${["width", "height"].map((k, i) => `<div class="field"><label for="${k}">${i ? "Hoogte" : "Breedte"} in pixels</label><input type="number" min="360" max="2160" step="2" id="${k}" value="${i ? h : w}"></div>`).join("")}</div>
    <div class="formrow">${picker.field("speaker", "Voice-over", p.voice ?? defaultPiper(current().cfg.voices))}${count ? "" : select("reelmode", "Beeldbron", sources, p.mode || "hybrid")}</div>`;
  }
  function params() {
    const [width, height] =
      val("shape") === "custom" ? [+val("width"), +val("height")] : val("shape").split("x").map(Number);
    return { duration: +val("duration"), width, height, voice: val("speaker"), mode: val("reelmode") };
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
          "Bijvoorbeeld Vogelen in Colombia",
        ) +
        (!editing || p.status === "concept" ? dateField(planned) : "") +
        "</div>" +
        `<div id="typeSpecs"></div><div class="field"><label for="brief">Prompt · maximaal 32.000 tekens</label><textarea rows="7" id="brief" maxlength="32000" placeholder="Vogelen in Colombia. Van de eerste kolibrie bij zonsopkomst tot de toekans boven het regenwoud.">${esc(p.prompt)}</textarea></div>
      <div id="customSpec">${sizeFields(p.id ? p : groupById(target).defaults || {})}</div>
      <details class="postDefaults" id="fallbackOptions"><summary>Extra AI-beelden bij ontbrekende webfoto’s</summary><div class="field"><label for="fallback">Maximum per post bij directe productie</label><input id="fallback" type="number" value="${typeById(selected)?.max_extra_ai ?? 2}" min="0" max="16" step="1"></div></details>
      <p class="description">Een idee opslaan kost geen tokens. Laat Codex alleen het storyboard maken om het eerst te controleren, of zet de volledige productie tot en met de MP4 in de wachtrij.</p>`,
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
    const format = s?.format;
    $("#brief").placeholder =
      {
        "country-spotlight":
          "Bijvoorbeeld Spanje. Drie vogelsoorten, van de steppen tot de kust. Geef praktische kijktips voor het vroege voorjaar.",
        "guess-bird-reel":
          "Bijvoorbeeld ijsvogel. Laat de roep horen en geef één subtiele hint over hoe hij jaagt.",
        "photo-of-the-week":
          "Optioneel · kies een week en vertel wat voor foto je zoekt. Leeg gebruikt de afgelopen zeven dagen.",
      }[format] || "Beschrijf je onderwerp, doelgroep, sfeer en eventuele vaste onderdelen.";
    $("#customSpec").hidden = !!s;
    $("#fallbackOptions").hidden = (s?.mode || val("reelmode")) !== "hybrid";
    $("#typeSpecs").innerHTML = s
      ? `<div class="briefcard">${icon("layers")} ${t ? t.scenes.length + " scènes · " : ""}${dimensions(s)} · ${s.width} × ${s.height} px <small>${esc(picker.label(s.voice, true))}${t ? ` · ${t.scenes.filter((r) => r.source === "ai").length} AI-beelden · ${t.scenes.filter((r) => r.source === "web").length} webfoto’s` : ""}</small></div>`
      : "";
  }
  function capture(t = null) {
    editingType = t;
    version = "draft";
    const { cfg, doc } = current();
    const source = t || doc,
      specs = t || { ...cfg.settings, voice: doc.voice ?? cfg.settings.voice ?? "" };
    const options = t
      ? {}
      : {
          draft: "Huidige montage",
          ...Object.fromEntries(cfg.versions.map((v) => [v, versionLabel(v)])),
          original: "Origineel",
        };
    popup(
      t ? "Blueprint bewerken" : "Blueprint maken",
      (t ? "" : groupPicker(queuedCapture || folder)) +
        input("typeName", "Naam van de blueprint", t?.name || "", 80, "Bijvoorbeeld Vogelen in…") +
        (t ? "" : select("fromVersion", "Neem de opbouw over van", options, version)) +
        sizeFields(specs, source.scenes.length) +
        `<div class="field"><label for="instructions">Vaste stijl en vertelwijze</label><textarea rows="8" maxlength="32000" id="instructions" placeholder="Open met een vogel van dichtbij. Vertel als een gids. Eindig met een vraag aan de kijker.">${esc(t?.instructions)}</textarea></div>
      <div id="roleList"></div>
      <p class="description">Een andere duur verdeelt de tijd over dezelfde scènes. Elke scène krijgt minimaal 2 seconden. Wijzigingen gelden voor nieuwe posts.</p>`,
      `<small>0 tokens</small>` +
        btn("saveType", t ? "Wijzigingen opslaan" : "Blueprint opslaan", "check", "primary"),
    );
    renderRoles();
  }
  function sourceCut() {
    const { doc, cfg } = current();
    return (
      editingType ||
      (version === "draft" ? doc : version === "original" ? cfg.defaults : cfg.snapshots[version])
    );
  }
  function renderRoles() {
    const cut = sourceCut();
    $("#duration").min = Math.max(12, 2 * cut.scenes.length);
    $("#roleList").innerHTML =
      `<h3>Opbouw per scène</h3><p class="description">Benoem wat gelijk moet blijven. De nieuwe prompt bepaalt de onderwerpen en locaties.</p>${cut.scenes
        .map(
          (s, i) => `<div class="roleline">
    <span>${pad(i + 1)}<small>${seconds(s.frames)}</small></span><div>${s.title ? `<small>${esc(s.title)}</small>` : ""}<input aria-label="Rol scène ${i + 1}" class="role" maxlength="160" placeholder="${!i ? "Opening" : i === cut.scenes.length - 1 ? "Afsluiting" : i % 2 ? "Onderwerp" : "Detail"}" value="${esc(s.role)}"></div></div>`,
        )
        .join("")}`;
  }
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
        renderRoles();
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
    const key = b.dataset.key;
    const { cfg, doc } = current();
    if (picker.action(a, b)) return true;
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
        if (a === "planner") folder = "";
        filter = jobFilter = "";
        if (a !== "jobs" && cfg.global_queue) emit("queue_scope", { global_queue: false }, false);
        home();
        if (a === "jobs") emit("refresh", {}, false);
        break;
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
        if (section === "jobs") section = "posts";
        if (cfg.global_queue) emit("queue_scope", { global_queue: false }, false);
        filter = "";
        home();
        break;
      case "filter":
      case "clear":
        filter = key || "";
        home();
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
        idea(postById(key), true);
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
        else if (post.stage === "plan") showPlan(key);
        else idea(post);
        break;
      }
      case "allVersions":
        showVersions(postById(key || cfg.project));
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
      case "selectSource": {
        const sources = space().posts.filter((p) => p.stage === "ready");
        popup(
          "Kies een montage",
          sources.length
            ? sources
                .map((p) =>
                  button(
                    "captureFrom",
                    p.id,
                    icon("film") + esc(groupById(p.folder).name) + " · " + esc(p.title) + icon("right"),
                    "option",
                  ),
                )
                .join("")
            : '<p class="description">Maak eerst een post en render die om de opbouw als blueprint op te slaan.</p>',
          btn("new", "Nieuwe post", "plus", "primary"),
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
      case "saveType": {
        const t = editingType;
        submit(
          "blueprint",
          {
            ...params(),
            folder: t?.folder || val("group"),
            type_id: t?.id || "",
            revision_type: t?.revision_type,
            post: cfg.project,
            version,
            snapshot: sourceCut().snapshot,
            name: val("typeName"),
            instructions: val("instructions"),
            roles: $$(".role").map((el) => el.value.trim()),
          },
          !t,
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
  function reply(r) {
    const { cfg } = current();
    if (r.action === "trash_post" || r.action === "restore_post") {
      const removed = r.action === "trash_post";
      const keepTrashOpen = !removed && $("#trashList") && discarded().length;
      close();
      if (!cfg.project) home();
      if (keepTrashOpen) showTrash();
      if (removed) toast("Post naar de prullenbak verplaatst", false, r.post);
      else toast("Post teruggezet");
      return;
    }
    if (r.action === "final") {
      if (!cfg.project) home();
      showVersions(postById(r.post || cfg.project));
      toast(r.final ? "Definitieve versie gekozen" : "Definitieve keuze gewist");
      return;
    }
    if (r.action === "revise") {
      close();
      if (!cfg.project) home();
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
    // The blueprint's owner is independent of the sidebar filter, including "Alle blueprints".
    const stayInBlueprints = section === "types" && r.action === "blueprint";
    if (r.folder && !stayInPlanner && !stayInBlueprints) folder = r.folder;
    close();
    if (r.action === "blueprint") {
      section = "types";
      if (!cfg.project) refreshHome();
      else open("");
      toast("Blueprint opgeslagen · 0 tokens");
    } else if (r.action !== "script") {
      if (!stayInPlanner && !["weekday", "build"].includes(r.action)) section = "posts";
      filter = "";
      if (cfg.global_queue && section !== "jobs") emit("queue_scope", { global_queue: false }, false);
      setup();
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
    speech,
    change,
    action,
    reply,
    ratio,
    chip,
    askTrash,
    removeButton,
    postById,
    versions,
    refreshQueue,
    watching: () => section === "jobs" && !current().cfg.project,
  };
}
