import assert from "node:assert/strict";
import test from "node:test";
import { fixture } from "./component.mjs";

function overview(t, initial = {}) {
  return fixture(t, { project: "", draft: null, ...initial });
}

test("card deletion requires confirmation, preserves filters and offers restore without AI", (t) => {
  const a = overview(t);
  const home = () => a.get("#home").innerHTML;
  const dialog = a.get("#trashConfirm");
  assert.match(home(), /class="postcard" data-post="japan"/);
  assert.match(home(), /data-action="postMenu" data-key="japan"/);
  a.action("group", "first");
  a.action("askTrash", "japan");
  assert.equal(dialog.open, true);
  assert.equal(a.get("#trashTitle").textContent, "Japan");
  a.action("cancelTrash");
  a.action("confirmTrash");
  assert.equal(dialog.open, false);
  assert.deepEqual(a.sent, []);
  a.action("askTrash", "japan");
  a.action("confirmTrash");
  const [cmd] = a.sent;
  assert.deepEqual([cmd.action, cmd.project_id, cmd.post], ["trash_post", "falcotravel", "japan"]);
  const w = a.data.workspace;
  const [japan] = w.posts;
  w.posts = [];
  w.trash = [{ ...japan, expires_at: "2099-12-20T12:00:00+00:00" }];
  a.update({ reply: { ...cmd } });
  assert.doesNotMatch(home(), /data-post="japan"/);
  assert.match(home(), /<h1>Reizen/);
  assert.match(home(), /Prullenbak · 1/);
  assert.match(a.get("#toast").innerHTML, /data-action="restorePost" data-key="japan"/);
  a.action("trash");
  assert.match(a.get("#modal").innerHTML, /Japan[\s\S]*2099[\s\S]*Terugzetten/);
  a.action("restorePost", "japan");
  const restore = a.sent[1];
  assert.deepEqual([restore.action, restore.post], ["restore_post", "japan"]);
  w.posts.push(japan);
  w.trash = [];
  a.update({ reply: restore });
  assert.match(home(), /data-post="japan"/);
  assert.doesNotMatch(home(), /Prullenbak/);
  assert.equal(a.get("#shade").hidden, true);
  assert.equal(a.sent.length, 2);
});

test("a pending edit must be saved before removing the opened post", (t) => {
  const a = fixture(t);
  assert.equal(a.get("#editorPostMenu").dataset.key, "japan");
  a.handlers.input({ target: { id: "title", value: "Bewerkt", maxLength: 42 } });
  a.action("askTrash", "japan");
  a.action("confirmTrash");
  assert.equal(a.sent[0].action, "save");
  a.update({ reply: { id: a.sent[0].id, error: "Kon niet opslaan" } });
  assert.equal(a.sent.length, 1);
  a.action("askTrash", "japan");
  a.action("confirmTrash");
  a.update({ reply: { id: a.sent[1].id, action: "save" } });
  assert.equal(a.sent[2].action, "trash_post");
  assert.equal(a.sent[2].draft, undefined);
  a.data.workspace.posts = [];
  a.update({ project: "", draft: null, reply: a.sent[2] });
  assert.equal(a.get("#editing").hidden, true);
  assert.equal(a.get("#home").hidden, false);
  assert.equal(a.get("#toast").hidden, false);
});

test("ideas, settings, storyboards and video previews use the same cancellable confirmation", (t) => {
  const a = overview(t, { plans: [{ name: "japan", title: "Test", scenes: [] }] });
  const [post] = a.data.workspace.posts;
  for (const [action, stage] of [
    ["enter", "idea"],
    ["enter", "plan"],
    ["meta", "ready"],
  ]) {
    post.stage = stage;
    a.action(action, "japan");
    const form = a.get("#modal").innerHTML;
    assert.match(form, /data-action="askTrash" data-key="japan"/);
    a.action("askTrash", "japan");
    a.action("cancelTrash");
    assert.equal(a.get("#modal").innerHTML, form);
    a.action("close");
  }
  a.action("new");
  assert.doesNotMatch(a.get("#modal").innerHTML, /askTrash/);
  a.action("close");
  a.update({ reply: { action: "request_trash", post: "japan" } });
  assert.equal(a.get("#trashConfirm").open, true);
  assert.deepEqual(a.sent, []);
});

test("pending tasks can be removed with the post", (t) => {
  const a = overview(t, { queue: [{ project: "japan", state: "pending" }] });
  a.action("askTrash", "japan");
  a.action("confirmTrash");
  assert.equal(a.sent[0].action, "trash_post");
});

test("running and stale posts cannot be removed even from a previously opened dialog", (t) => {
  const a = overview(t);
  a.action("askTrash", "japan");
  a.update({ queue: [{ project: "japan", state: "running" }] });
  a.action("confirmTrash");
  assert.match(a.get("#toast").textContent, /Wacht/);
  a.update({ queue: [{ project: "japan", state: "running" }] });
  a.action("askTrash", "japan");
  assert.equal(a.get("#trashConfirm").open, false);
  a.action("askTrash", "missing");
  assert.match(a.get("#toast").textContent, /niet meer beschikbaar/);
  assert.deepEqual(a.sent, []);
});
