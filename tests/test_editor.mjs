// Run with node --test tests/test_editor.mjs tests/test_planner.mjs.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import { fixture } from "./component.mjs";

test("the hidden workspace opens synchronously on the resolved route without an extra rerun", (t) => {
  const html = readFileSync(new URL("../ui/editor.html", import.meta.url), "utf8");
  assert.match(html, /<header hidden>/);
  assert.match(html, /<main hidden>/);
  assert.match(html, /id="ir" aria-busy="true"/);
  const a = fixture(t, { project: "", draft: null });
  assert.equal(a.get("header").hidden, false);
  assert.equal(a.get("main").hidden, false);
  assert.equal(a.get("#startup").hidden, true);
  assert.equal(a.root.ariaBusy, "false");
  assert.equal(a.get("#editing").hidden, true);
  assert.equal(a.get("nav").hidden, true);
  assert.equal(a.get(".tools").hidden, true);
  assert.equal(a.get("#homeNav").hidden, false);
  assert.match(a.get("#home").innerHTML, /<h1>Alle posts<\/h1>/);
  assert.doesNotMatch(a.get("#home").innerHTML, /Weekritme|data-action="weekday"/);
  const listener = a.handlers.click;
  a.update({ delta: true });
  assert.equal(a.handlers.click, listener);
  assert.equal(a.get("#startup").hidden, true);
  assert.deepEqual(a.sent, []);
});

test("a partial first message keeps both navigation bars hidden until the refresh completes", (t) => {
  const a = fixture(t, { project: "", draft: null, delta: true });
  assert.equal(a.get("header").hidden, true);
  assert.equal(a.get("main").hidden, true);
  assert.equal(a.get("#startup").hidden, false);
  assert.equal(a.root.ariaBusy, "true");
  assert.deepEqual(
    a.sent.map((c) => c.action),
    ["refresh"],
  );
  a.update({ delta: false, reply: { id: a.sent[0].id, action: "refresh" } });
  assert.equal(a.get("header").hidden, false);
  assert.equal(a.get("nav").hidden, true);
  assert.equal(a.get("#homeNav").hidden, false);
  assert.equal(a.get("#startup").hidden, true);
});

test("the brand restores the unfiltered start view even within the same project", (t) => {
  const a = fixture(t, { project: "", draft: null });
  const start = a.get("#home").innerHTML;
  assert.equal(start.match(/data-action="addGroup"/g)?.length, 1);
  assert.match(start, /<div class="projectLabel">Posttypes<\/div>/);
  for (const section of ["types", "posts", "planner", "jobs"]) {
    a.action("group", "birds");
    a.action(section);
    if (section === "jobs") {
      a.update({ reply: { action: "refresh", id: a.sent.at(-1).id } });
      a.action("jobFilter", "failed");
    } else if (section === "posts") a.action("filter", "geplaatst");
    assert.notEqual(a.get("#home").innerHTML, start);
    a.action("home");
    const request = a.sent.at(-1);
    assert.equal(request.action, "home");
    a.update({ reply: { action: "home", id: request.id, project_id: "falcotravel" } });
    assert.equal(a.get("#home").innerHTML, start);
  }
});

test("the brand waits for the current edit to save and stays in the editor on error", (t) => {
  const a = fixture(t);
  a.handlers.input({ target: { id: "title", value: "Vers bewerkt", maxLength: 43 } });
  a.action("home");
  assert.deepEqual(
    a.sent.map((c) => c.action),
    ["save"],
  );
  assert.equal(a.sent[0].draft.scenes[0].title, "Vers bewerkt");
  a.update({ reply: { id: a.sent[0].id, error: "Niet opgeslagen" } });
  assert.equal(a.sent.length, 1);
  a.action("home");
  a.update({ reply: { id: a.sent[1].id, action: "save" } });
  assert.deepEqual(
    a.sent.map((c) => c.action),
    ["save", "save", "home"],
  );
  assert.equal(a.sent[2].draft, undefined);
  a.update({ project: "", draft: null, reply: { action: "home", id: a.sent[2].id } });
  assert.match(a.get("#home").innerHTML, /<h1>Alle posts<\/h1>/);
  assert.equal(a.get("#editing").hidden, true);
});

test("a blueprint card has one edit action and a separate create action", (t) => {
  const a = fixture(t, { project: "", draft: null });
  a.action("types");
  const cards = a.get("#home").innerHTML;
  assert.match(cards, /class="postcard blueprintCard"/);
  assert.equal(cards.match(/data-action="editType"/g)?.length, 1);
  assert.match(cards, /data-action="useType" data-key="bird"/);
  a.action("editType", "bird");
  assert.match(a.get("#modal").innerHTML, /Blueprint bewerken/);
  assert.match(a.get("#modal").innerHTML, /value="Vogelen"/);
  assert.deepEqual(a.sent, []);
});

test("saving a blueprint preserves the selected sidebar filter, including all blueprints", (t) => {
  for (const filter of ["", "birds"]) {
    const a = fixture(t, { project: "", draft: null });
    a.action("types");
    if (filter) a.action("group", filter);
    a.action("editType", "bird");
    a.get("#typeName").value = "Nieuwe titel";
    a.action("saveType");
    const request = a.sent[0];
    assert.equal(request.folder, "birds");
    const renamed = { ...a.data.workspace.types[0], name: request.name };
    a.update({
      workspace: { ...a.data.workspace, types: [renamed] },
      reply: { id: request.id, action: "blueprint", folder: "birds", type_id: "bird" },
    });
    const home = a.get("#home").innerHTML;
    assert.ok(home.includes(`class="group sel" data-action="group" data-key="${filter}"`));
    assert.match(home, /<h2>Nieuwe titel<\/h2>/);
    assert.equal(a.get("#shade").hidden, true);
  }
});

test("blueprint help lives in a popover and the queue has no explanatory row", (t) => {
  const a = fixture(t, { project: "", draft: null });
  a.action("types");
  const html = a.get("#home").innerHTML;
  assert.match(html, /<h1>Blueprints<button [^>]*popovertarget="blueprintHelp"/);
  assert.match(html, /id="blueprintHelp" popover>Kies een vaste opbouw/);
  assert.doesNotMatch(html, /class="intro"/);
  a.action("jobs");
  assert.match(a.get("#jobView").innerHTML, /<h1>Wachtrij<\/h1>/);
  assert.doesNotMatch(a.get("#jobView").innerHTML, /verwerkt één opdracht/);
});

test("the project overview saves an idea with its type without starting AI", (t) => {
  const a = fixture(t, { project: "", draft: null });
  assert.match(a.get("#home").innerHTML, /Japan/);
  a.action("group", "birds");
  assert.doesNotMatch(a.get("#home").innerHTML, /Japan/);
  a.action("types");
  assert.match(a.get("#home").innerHTML, /Vogelen/);
  a.action("useType", "bird");
  a.get("#postType").value = "bird";
  a.handlers.change({ target: { id: "postType" } });
  assert.match(a.get("#typeSpecs").innerHTML, /1920 × 1080/);
  a.get("#brief").value = "Vogelen in Colombia";
  a.get("#group").value = "birds";
  a.action("saveIdea");
  assert.deepEqual(
    a.sent.map((x) => [x.action, x.folder, x.type_id, x.prompt]),
    [["idea", "birds", "bird", "Vogelen in Colombia"]],
  );
});

test("script is editable, accepting a result does not start another generation", (t) => {
  const a = fixture(t);
  a.action("speech");
  assert.match(a.get("#panel").innerHTML, /Beluister scène 1/);
  a.action("generateScript");
  a.finish(a.sent[0].id, { lines: ["Kijk naar de berg.", "Zie je de zon?"] });
  a.handlers.input({
    target: {
      id: "line1",
      value: "Daar is de zon.",
      dataset: { i: 1 },
      classList: { contains: () => true },
    },
  });
  a.action("render");
  assert.deepEqual(
    a.sent.map((c) => c.action),
    ["script", "render"],
  );
  assert.equal(a.sent[1].draft.voice, "nl_NL-pim-medium");
  assert.equal(a.sent[1].draft.scenes[1].narration, "Daar is de zon.");
});

test("capturing a blueprint includes current motion and cut, without a model action", (t) => {
  const a = fixture(t);
  a.action("capture");
  assert.match(a.get("#roleList").innerHTML, /Rol scène 2/);
  a.get("#shape").value = "1920x1080";
  a.get("#duration").value = "22";
  a.get("#typeName").value = "Natuur";
  a.action("saveType");
  assert.equal(a.sent[0].action, "blueprint");
  assert.equal(a.sent[0].post, "japan");
  assert.equal(a.sent[0].width, 1920);
  assert.equal(a.sent[0].duration, 22);
  assert.equal(a.sent[0].draft.scenes[0].frames, 180);
});

test("an image job is applied once and only in the requesting tab", (t) => {
  const a = fixture(t),
    b = fixture(t);
  a.action("do-image");
  const { id } = a.sent[0];
  const image = { action: "image", files: ["b.png"], uid: 1 };
  a.finish(id, image);
  a.finish(id, image);
  b.finish(id, image);
  a.action("render");
  b.action("render");
  assert.deepEqual(
    a.sent.map((x) => x.action),
    ["image", "render"],
  );
  assert.equal(a.sent.at(-1).draft.scenes[0].file, "b.png");
  assert.equal(b.sent.at(-1).draft.scenes[0].file, "a.png");
});

test("a late AI reply preserves newer manual text", (t) => {
  const a = fixture(t);
  a.action("do-text");
  const { id } = a.sent[0];
  a.update({ reply: { id }, job: { id, running: true, started: 0 } });
  a.handlers.input({ target: { id: "title", value: "Mijn titel", maxLength: 43 } });
  a.finish(id, { action: "text", uid: 1, copy: { title: "AI titel", line: "Voorstel" } });
  assert.match(a.get("#modal").innerHTML, /AI titel/);
  a.action("render");
  assert.equal(a.sent.at(-1).draft.scenes[0].title, "Mijn titel");
});

test("a single search result stays optional", (t) => {
  const a = fixture(t);
  a.action("do-search");
  a.finish(a.sent[0].id, { action: "search", files: ["b.png"], uid: 1 });
  assert.match(a.get("#modal").innerHTML, /Zoekresultaten/);
  a.action("render");
  assert.equal(a.sent.at(-1).draft.scenes[0].file, "a.png");
});

test("resuming a plan displays zero extra images and protects existing shots", (t) => {
  const a = fixture(t);
  a.update({
    plans: [
      {
        name: "test",
        title: "Japan",
        extra: 0,
        scenes: [
          { id: 1, source: "ai", existing: "AI-beeld", image_prompt: "Fuji" },
          { id: 2, source: "web", query: "Kyoto" },
        ],
      },
    ],
  });
  a.action("pending");
  assert.match(a.get("#modal").innerHTML, /id="extra" value="0"/);
  assert.match(a.get("#modal").innerHTML, /readonly>Fuji/);
  assert.equal(a.sent.length, 0);
});

test("the project picker opens rename and create without switching the current project", (t) => {
  const a = fixture(t, { project: "", draft: null });
  const menu = a.get("#projectBar").innerHTML;
  assert.match(menu, /value=":rename".*Project hernoemen/);
  assert.match(menu, /value="\+".*Nieuw project/);
  for (const [value, name] of [
    [":rename", "FalcoTravel"],
    ["+", ""],
  ]) {
    a.get("#activeProject").value = value;
    a.handlers.change({ target: { id: "activeProject" } });
    assert.equal(a.get("#activeProject").value, "falcotravel");
    assert.ok(a.get("#modal").innerHTML.includes(`id="groupName" value="${name}"`));
  }
  assert.equal(a.sent.length, 0);
});

test("switching apps clears the old posttype, posts and blueprint selection even from home", (t) => {
  const a = fixture(t, { project: "", draft: null });
  a.action("group", "birds");
  a.action("types");
  a.get("#activeProject").value = "faunamap";
  a.handlers.change({ target: { id: "activeProject" } });
  const request = a.sent[0];
  assert.deepEqual(
    [request.action, request.project_id, request.target_project],
    ["switch_project", "falcotravel", "faunamap"],
  );
  const workspace = { ...a.data.workspace, project_id: "faunamap", groups: [], posts: [], types: [] };
  a.update({ workspace, reply: { action: "switch_project", id: request.id, project_id: "faunamap" } });
  assert.match(a.get("#home").innerHTML, /Je eerste posttype voor FaunaMap/);
  assert.doesNotMatch(a.get("#home").innerHTML, /data-action="new"/);
  a.action("types");
  assert.match(a.get("#home").innerHTML, /<h1>Blueprints<button [^>]*popovertarget="blueprintHelp"/);
  assert.match(a.get("#home").innerHTML, /Je eerste posttype voor FaunaMap/);
  a.action("posts");
  assert.doesNotMatch(a.get("#home").innerHTML, /Japan|Vogelen|Vogelreizen/);
  a.action("addGroup");
  assert.match(a.get("#modal").innerHTML, /Nieuw posttype/);
  a.get("#groupName").value = "Veldgids";
  a.action("saveGroup");
  assert.equal(a.sent.at(-1).project_id, "faunamap");
  assert.equal(a.sent.at(-1).action, "group_name");
});

test("post type navigation and editing leave weekdays to the planner", (t) => {
  const a = fixture(t, { project: "", draft: null });
  for (const section of ["posts", "types", "jobs"]) {
    a.action(section);
    if (section === "jobs") a.update({ reply: { action: "refresh", id: a.sent.at(-1).id } });
    const sidebar = a.get("#home").innerHTML.split("</aside>")[0];
    assert.match(sidebar, /<span>Vogelreizen<\/span><small>\d+<\/small>/);
    assert.doesNotMatch(sidebar, /di · do/);
  }
  a.action("posts");
  a.action("editGroup", "birds");
  assert.doesNotMatch(a.get("#modal").innerHTML, /weekdagen|dayPick|weekday/i);
  a.get("#groupName").value = "Vogels";
  a.action("saveGroup");
  assert.equal(a.sent.at(-1).action, "group_name");
  assert.ok(!Object.hasOwn(a.sent.at(-1), "days"));
});

test("weekdays support multiple types without starting a production", (t) => {
  const a = fixture(t, { project: "", draft: null });
  a.action("weekday", "1");
  const modal = a.get("#modal").innerHTML;
  assert.match(modal, /Dinsdag/);
  assert.match(modal, /value="birds" checked/);
  assert.match(modal, /Reizen/);
  a.action("saveDay");
  assert.equal(a.sent[0].action, "weekday");
  assert.equal(a.sent[0].day, 1);
  assert.deepEqual(a.sent[0].folders, []);
});

test("a chosen posttype preselects only its own blueprint and free settings", (t) => {
  const a = fixture(t, { project: "", draft: null });
  a.data.workspace.groups[0].defaults = { width: 1920, height: 1080, duration: 20, voice: "", mode: "web" };
  a.action("group", "birds");
  a.action("new");
  assert.match(a.get("#modal").innerHTML, /value="bird" selected/);
  a.get("#group").value = "first";
  a.handlers.change({ target: { id: "group" } });
  assert.doesNotMatch(a.get("#postType").innerHTML, /Vogelen/);
  assert.match(a.get("#customSpec").innerHTML, /value="1920x1080" selected/);
  assert.match(a.get("#customSpec").innerHTML, /id="duration" value="20"/);
});

test("another production may be submitted while the first is running", (t) => {
  const a = fixture(t, {
    project: "",
    draft: null,
    queue: [{ state: "running", project: "japan", project_id: "falcotravel", id: "one" }],
  });
  a.action("group", "birds");
  a.action("new");
  a.get("#group").value = "birds";
  a.get("#postType").value = "bird";
  a.get("#brief").value = "Vogelen in Colombia";
  a.get("#fallbackOptions").hidden = false;
  a.get("#fallback").value = "0";
  a.action("produce");
  const request = a.sent[0];
  assert.deepEqual(
    [request.action, request.project_id, request.prompt, request.extra],
    ["produce", "falcotravel", "Vogelen in Colombia", 0],
  );
  assert.equal(request.type_id, "bird");
  assert.equal(request.folder, "birds");
  assert.equal(request.draft, undefined);
});

test("queue keeps active jobs in FIFO order, filters errors and distinguishes projects", (t) => {
  const rows = ["failed", "succeeded", "running", "pending", "pending"]
    .map((state, i) => ({
      id: String(i),
      action: "produce",
      state,
      title: "Video " + i,
      project: "video" + i,
      created: 1000 + i,
      project_id: i === 4 ? "faunamap" : "falcotravel",
      error: i === 0 ? "Geen <beeld>" : "",
    }))
    .reverse();
  const a = fixture(t, { project: "", draft: null, queue: rows.slice(1) });
  a.action("jobs");
  const view = () => a.get("#jobView").innerHTML;
  assert.match(view(), /Video 2[\s\S]*Video 3[\s\S]*Video 1[\s\S]*Video 0/);
  assert.doesNotMatch(view(), /FaunaMap/);
  a.update({ reply: { action: "refresh", id: a.sent[0].id } });
  a.action("scope", "all");
  assert.equal(a.sent[1].global_queue, true);
  a.update({ global_queue: true, queue: rows, reply: { action: "queue_scope", id: a.sent[1].id } });
  assert.match(view(), /FaunaMap/);
  assert.equal(a.get("#jobCount").textContent, 3);
  assert.match(view(), /In wachtrij<span>2/);
  a.action("jobFilter", "failed");
  assert.match(view(), /Geen &lt;beeld&gt;/);
  assert.doesNotMatch(view(), /Video [1-4]/);
  a.action("posts");
  assert.equal(a.sent[2].global_queue, false);
});

test("home prompt changes start from the chosen render and can carry a long request", (t) => {
  const a = fixture(t, { project: "", draft: null });
  const p = a.data.workspace.posts[0];
  p.versions = ["20261221-130928-000001", "original"];
  p.version = p.versions[0];
  p.final = "original";
  a.action("allVersions", "japan");
  assert.match(a.get("#modal").innerHTML, /Versie 2/);
  assert.match(a.get("#modal").innerHTML, /Definitief/);
  a.action("fromVersion", "japan|original");
  assert.match(a.get("#modal").innerHTML, /maxlength="32000"/);
  assert.match(a.get("#modal").innerHTML, /value="original" selected/);
  a.get("#feedback").value = "Geef meer ruimte. ".repeat(600);
  a.get("#revisionBase").value = "original";
  a.action("submitRevision", "japan");
  assert.equal(a.sent.length, 1);
  const cmd = a.sent[0];
  assert.equal(cmd.action, "revise");
  assert.equal(cmd.project, "japan");
  assert.equal(cmd.version, "original");
  assert.ok(cmd.prompt.length > 10000);
  assert.equal(cmd.draft, undefined);
});

test("choosing a final version never launches a render or changes publication status", (t) => {
  const a = fixture(t, { project: "", draft: null });
  a.action("pickFinal", "japan|original");
  assert.equal(a.sent[0].action, "final");
  assert.equal(a.sent[0].version, "original");
  assert.equal(a.sent[0].project, "japan");
  const workspace = structuredClone(a.data.workspace);
  workspace.posts[0].final = "original";
  a.update({ workspace, reply: { action: "final", id: a.sent[0].id, post: "japan", final: "original" } });
  assert.match(a.get("#home").innerHTML, /Definitief/);
  assert.match(a.get("#home").innerHTML, /Concept/);
  a.action("pickFinal", "japan|original");
  assert.equal(a.sent[1].version, "");
});

test("editing from an open cut sends its current snapshot", (t) => {
  const a = fixture(t);
  a.action("revisePost", "");
  a.get("#feedback").value = "Maak de eerste regel korter.";
  a.get("#revisionBase").value = "draft";
  a.action("submitRevision", "japan");
  assert.equal(a.sent[0].action, "revise");
  assert.deepEqual(a.sent[0].draft, a.data.draft);
});
