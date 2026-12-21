import assert from "node:assert/strict";
import test from "node:test";

import { fixture } from "./component.mjs";

// Node runs each test file in its own process. Test both Dutch clock changes even on UTC hosts.
process.env.TZ = "Europe/Amsterdam";
const tuesday = "2028-02-29";

function calendar(t, workspace = {}) {
  const ui = fixture(t, { project: "", draft: null });
  Object.assign(ui.data.workspace, workspace);
  ui.action("planner");
  const page = () => ui.get("#home").innerHTML;
  const modal = () => ui.get("#modal").innerHTML;
  const cells = () => [
    ...page().matchAll(/data-action="plannerDate" data-key="([^"]+)"([^>]*)>([\s\S]*?)<\/button>/g),
  ];
  const selected = () => cells().find(([, , attrs]) => attrs.includes('aria-pressed="true"'))?.[1];
  const cell = (date) => cells().find(([, key]) => key === date)?.[3];
  const dates = () => cells().map(([, key]) => key);
  function jump(date) {
    ui.action("plannerJump");
    ui.get("#plannerTarget").value = date;
    ui.action("plannerGo");
  }
  function saved(changes, extra = {}) {
    const { id, action } = ui.sent.at(-1);
    ui.data.workspace = { ...ui.data.workspace, ...changes };
    ui.update({ reply: { id, action, ...extra } });
  }
  return { ...ui, page, modal, dates, cell, selected, jump, saved };
}

test("month navigation clamps leap days, shows full weeks and keeps the selected day", (t) => {
  const c = calendar(t);
  assert.match(c.page(), /class="calGrid"/);
  assert.match(c.page(), /aria-current="date"/);
  assert.doesNotMatch(c.page(), /id="groups"/);
  c.jump("2028-01-31");
  c.action("plannerMove", "1");
  assert.equal(c.selected(), tuesday);
  assert.equal(c.dates().length, 35);
  assert.equal(c.dates()[0], "2028-01-31");
  assert.equal(c.dates().at(-1), "2028-03-05");
  c.action("plannerWeek", "2028-02-28");
  assert.equal(c.selected(), tuesday);
  assert.equal(c.dates().length, 7);
  c.action("plannerView", "month");
  c.action("plannerWeek", "2028-02-07");
  assert.equal(c.selected(), "2028-02-07");
  c.action("plannerToday");
  assert.match(c.page(), /aria-pressed="true" aria-current="date"/);
  assert.deepEqual(c.sent, []);
});

test("week numbers cross New Year and both DST transitions in local civil time", (t) => {
  const c = calendar(t);
  c.action("plannerView", "week");
  for (const [sunday, monday, following, number] of [
    ["2027-01-03", "2027-01-04", "2027-01-10", 1],
    ["2026-03-29", "2026-03-30", "2026-04-05", 14],
    ["2026-10-25", "2026-10-26", "2026-11-01", 44],
  ]) {
    c.jump(sunday);
    if (number === 1) {
      assert.match(c.page(), /<h1>Week 53<\/h1>[^<]*<span>[^<]*2026[^<]*2027/);
      assert.equal(c.dates()[0], "2026-12-28");
    }
    c.action("plannerMove", "1");
    assert.ok(c.page().includes("<h1>Week " + number + "</h1>"));
    assert.equal(c.dates()[0], monday);
    assert.equal(c.selected(), following);
    assert.equal(new Set(c.dates()).size, 7);
    c.action("plannerMove", "-1");
    assert.equal(c.selected(), sunday);
  }
  assert.deepEqual(c.sent, []);
});

test("invalid jump targets leave the current calendar intact", (t) => {
  const c = calendar(t);
  c.jump(tuesday);
  for (const target of ["", "2027-02-29", "2028-02-29T14:00", "9999-12-31"]) {
    c.jump(target);
    assert.equal(c.selected(), tuesday);
    assert.equal(c.get("#shade").hidden, false);
    assert.match(c.get("#toast").textContent, /geldige datum/);
  }
  assert.deepEqual(c.sent, []);
});

test("a one-day change, a day off and a reset never edit the repeating week", (t) => {
  const c = calendar(t);
  c.jump(tuesday);
  c.action("plannerEdit");
  assert.match(c.modal(), /value="birds" checked/);
  assert.doesNotMatch(c.modal(), /plannerReset/);
  c.setChecked(".plannerGroup", "first");
  c.get("#plannerNote").value = "  <special>  ";
  c.action("plannerSave");
  const change = c.sent[0];
  assert.deepEqual(
    [change.project_id, change.date, change.folders, change.note],
    ["falcotravel", tuesday, ["first"], "<special>"],
  );
  c.saved({ calendar_exceptions: { [tuesday]: { folders: ["first"], note: "<special>" } } });
  assert.equal(c.selected(), tuesday);
  assert.match(c.cell(tuesday), /&lt;special&gt;[\s\S]*Reizen/);
  assert.doesNotMatch(c.cell(tuesday), /Vogelreizen|<special>/);
  assert.match(c.cell("2028-02-22"), /Vogelreizen/);
  c.action("plannerEdit");
  assert.match(c.modal(), /value="first" checked/);
  assert.match(c.modal(), /value="&lt;special&gt;"/);
  c.action("plannerClear");
  c.get("#plannerNote").value = "";
  c.action("plannerSave");
  assert.deepEqual(c.sent[1].folders, []);
  c.saved({ calendar_exceptions: { [tuesday]: { folders: [], note: "" } } });
  assert.match(c.cell(tuesday), /Vrij/);
  assert.doesNotMatch(c.cell(tuesday), /calOpen/);
  c.action("plannerEdit");
  assert.match(c.modal(), /plannerReset/);
  c.action("plannerReset");
  assert.deepEqual([c.sent[2].date, c.sent[2].reset], [tuesday, true]);
  assert.equal(c.sent[2].folders, undefined);
  c.saved({ calendar_exceptions: {} });
  assert.equal(c.selected(), tuesday);
  assert.match(c.cell(tuesday), /Vogelreizen/);
  assert.deepEqual(
    c.sent.map((x) => x.action),
    Array(3).fill("calendar_exception"),
  );
});

test("a recurring weekday save keeps the calendar and respects a one-day override", (t) => {
  const c = calendar(t, { calendar_exceptions: { [tuesday]: { folders: [], note: "Vakantie" } } });
  c.jump(tuesday);
  c.action("weekday", "1");
  c.setChecked(".dayGroup", "first");
  c.action("saveDay");
  assert.deepEqual(
    c.sent.map((x) => [x.action, x.day, x.folders]),
    [["weekday", 1, ["first"]]],
  );
  const groups = c.data.workspace.groups.map((g) => ({ ...g, days: g.id === "first" ? [1] : [] }));
  c.saved({ groups });
  assert.equal(c.selected(), tuesday);
  assert.match(c.cell("2028-02-22"), /Reizen/);
  assert.match(c.cell(tuesday), /Vakantie/);
  assert.doesNotMatch(c.cell(tuesday), /calOpen/);
});

test("new ideas take the selected date, post type and blueprint without scheduling a render", (t) => {
  const c = calendar(t);
  c.jump(tuesday);
  c.action("plannerView", "week");
  assert.match(c.page(), /data-action="plannerNew" data-key="birds"/);
  for (const action of ["new", "plannerNew"]) {
    c.action(action, "birds");
    assert.match(c.modal(), /id="plannedDate" value="2028-02-29"/);
    assert.match(c.modal(), /value="birds" selected/);
    assert.match(c.modal(), /value="bird" selected/);
    if (action === "new") c.action("close");
  }
  c.get("#plannedDate").value = tuesday;
  c.get("#group").value = "birds";
  c.get("#postType").value = "bird";
  c.get("#brief").value = "Vogelen in Japan";
  c.action("saveIdea");
  assert.deepEqual(
    c.sent.map((x) => [x.action, x.folder, x.type_id, x.planned_date]),
    [["idea", "birds", "bird", tuesday]],
  );
  const post = {
    id: "new",
    title: "IJsvogel",
    status: "concept",
    folder: "birds",
    stage: "idea",
    planned_date: tuesday,
  };
  c.saved({ posts: [post] }, { folder: "birds", post: post.id });
  assert.equal(c.dates().length, 7);
  assert.equal(c.selected(), tuesday);
  assert.match(c.cell(tuesday), /IJsvogel[\s\S]*Concept/);
  assert.doesNotMatch(c.cell(tuesday), /calOpen/);
  c.action("enter", post.id);
  assert.match(c.modal(), /id="plannedDate" value="2028-02-29"/);
  assert.equal(c.sent.length, 1);
});

test("assigning an undated concept changes just its date and refuses stale assignments", (t) => {
  const c = calendar(t);
  const [japan] = c.data.workspace.posts;
  c.data.workspace.posts.push(
    { ...japan, id: "assigned", planned_date: "2028-02-20" },
    { ...japan, id: "published", status: "geplaatst" },
  );
  c.jump(tuesday);
  c.action("plannerExisting");
  assert.match(c.modal(), /data-action="plannerAssign" data-key="japan"/);
  assert.doesNotMatch(c.modal(), /data-key="(assigned|published)"/);
  c.action("plannerAssign", "japan");
  const { action, post, title, folder, status, planned_date, when } = c.sent[0];
  assert.deepEqual(
    [action, post, title, folder, status, planned_date, when],
    ["metadata", "japan", "Japan", "first", "concept", tuesday, ""],
  );
  c.saved({ posts: [{ ...japan, planned_date: tuesday }] }, { post, folder });
  assert.equal(c.selected(), tuesday);
  assert.match(c.cell(tuesday), /Japan[\s\S]*Vogelreizen/);
  assert.doesNotMatch(c.page(), /plannerExisting/);
  c.action("plannerAssign", "japan");
  assert.equal(c.sent.length, 1);
});

test("changing status preserves the selected date and keeps an edited time", (t) => {
  const c = calendar(t);
  c.action("meta", "japan");
  const change = (status) => {
    c.get("#status").value = status;
    c.handlers.change({ target: { id: "status" } });
  };
  c.get("#plannedDate").value = tuesday;
  change("ingepland");
  assert.equal(c.get("#plannedField").hidden, true);
  assert.equal(c.get("#when").value, tuesday + "T12:00");
  c.get("#when").value = "2028-03-01T18:45";
  change("geplaatst");
  assert.equal(c.get("#when").value, "2028-03-01T18:45");
  change("concept");
  assert.equal(c.get("#plannedDate").value, "2028-03-01");
  c.get("#plannedDate").value = tuesday;
  change("ingepland");
  assert.equal(c.get("#when").value, tuesday + "T18:45");
  change("concept");
  c.get("#plannedDate").value = "";
  change("ingepland");
  assert.equal(c.get("#when").value, "");
  assert.deepEqual(c.sent, []);
});

test("real posts consume suggested slots exactly once and remain visible on days off", (t) => {
  const c = calendar(t, {
    posts: [
      { id: "late", folder: "birds", title: "Nachtuil", status: "ingepland", when: tuesday + "T21:15" },
      { id: "early", folder: "birds", title: "Zwaluw", status: "geplaatst", when: tuesday + "T06:30" },
      { id: "idea", folder: "first", title: "Reis", status: "concept", planned_date: tuesday },
    ],
  });
  c.jump(tuesday);
  assert.match(c.cell(tuesday), /\+1 meer/);
  c.action("plannerView", "week");
  const contents = c.cell(tuesday);
  assert.match(
    contents,
    /Zwaluw[\s\S]*06:30 · Geplaatst[\s\S]*Nachtuil[\s\S]*21:15 · Ingepland[\s\S]*Reis/,
  );
  assert.equal(contents.match(/calActual/g).length, 3);
  assert.doesNotMatch(contents, /calOpen/);
  c.data.workspace.calendar_exceptions = { [tuesday]: { folders: [], note: "" } };
  c.action("plannerDate", tuesday);
  assert.equal(c.cell(tuesday).match(/calActual/g).length, 3);
  assert.match(c.page(), /data-action="enter" data-key="early"/);
  assert.match(c.page(), /data-action="meta" data-key="late"/);
  assert.deepEqual(c.sent, []);
});

test("switching projects keeps the calendar period but replaces all project data", (t) => {
  const c = calendar(t, { calendar_exceptions: { [tuesday]: { folders: ["birds"], note: "Op reis" } } });
  c.jump(tuesday);
  c.action("plannerView", "week");
  c.get("#activeProject").value = "faunamap";
  c.handlers.change({ target: { id: "activeProject" } });
  assert.equal(c.sent[0].target_project, "faunamap");
  c.saved(
    {
      project_id: "faunamap",
      posts: [],
      groups: [{ id: "quiz", name: "Raad de vogel", days: [1] }],
      types: [],
      calendar_exceptions: {},
    },
    { project_id: "faunamap" },
  );
  assert.equal(c.dates().length, 7);
  assert.equal(c.selected(), tuesday);
  assert.match(c.cell(tuesday), /Raad de vogel/);
  assert.doesNotMatch(c.page(), /Vogelreizen|Op reis|Japan|plannerExisting/);
  c.action("plannerEdit");
  c.setChecked(".plannerGroup", "quiz");
  c.action("plannerSave");
  assert.deepEqual(
    c.sent.map((x) => [x.action, x.project_id]),
    [
      ["switch_project", "falcotravel"],
      ["calendar_exception", "faunamap"],
    ],
  );
});
