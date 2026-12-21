import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { runInNewContext } from "node:vm";

const source = readFileSync(new URL("../ui/post-menu.js", import.meta.url), "utf8");

function fixture({ card = true, editor = false, busy = false } = {}) {
  const listeners = {};
  const bounds = { left: 20, top: 10, right: 820, bottom: 610, width: 800, height: 600 };
  const root = {
    isConnected: true,
    addEventListener: (name, fn) => (listeners[name] = fn),
    getBoundingClientRect: () => ({ ...bounds }),
    ownerDocument: { defaultView: { innerWidth: 820, innerHeight: 610 } },
  };
  let resize, focus, expanded;
  class ResizeObserver {
    constructor(callback) {
      resize = callback;
    }
    observe(target) {
      assert.equal(target, root);
    }
    disconnect() {
      resize = null;
    }
  }
  const createPostMenu = runInNewContext(source + "\ncreatePostMenu", { ResizeObserver });
  const entry = {
    dataset: { post: "japan" },
    querySelector: () => trigger,
    matches: (selector) => card && selector === ".postcard",
  };
  const trigger = {
    dataset: { action: "postMenu", key: "japan" },
    closest: (selector) => (selector === "[data-post]" ? (editor ? null : entry) : trigger),
    contains: (target) => target === trigger,
    getBoundingClientRect: () => ({ right: 105, top: 40, bottom: 70 }),
    setAttribute: (_, value) => (expanded = value),
    focus: () => (focus = "trigger"),
  };
  const items = ["first", "last"].map((id) => ({ focus: () => (focus = id) }));
  const menu = {
    style: {},
    hidden: true,
    getBoundingClientRect: () => ({ width: 230, height: 200 }),
    querySelector: () => items[0],
    querySelectorAll: () => items,
    contains: (target) => items.includes(target),
  };
  const controller = createPostMenu({
    root,
    $: () => menu,
    icon: () => "",
    esc: (s) => s.replaceAll("<", "&lt;"),
    postById: (id) => (id === "japan" ? { title: "<Japan>" } : null),
    task: () => (busy ? { state: "running" } : undefined),
  });
  const event = (type, options = {}) => {
    let prevented = false;
    listeners[type]({ type, target: trigger, preventDefault: () => (prevented = true), ...options });
    return prevented;
  };
  const key = (key) => menu.onkeydown({ key, target: items[0], stopPropagation() {}, preventDefault() {} });
  return {
    menu,
    trigger,
    controller,
    event,
    key,
    state: () => [menu.hidden, expanded, focus, Boolean(resize)],
    detach: () => {
      root.isConnected = false;
      resize();
    },
  };
}

test("right-clicking an image opens the matching post menu above the viewport edge", () => {
  const c = fixture();
  const image = { closest: (selector) => selector === "[data-post]" && c.trigger.closest(selector) };
  assert.ok(c.event("contextmenu", { target: image, button: 2, clientX: 819, clientY: 607 }));
  assert.equal(c.menu.style.left, "562px");
  assert.equal(c.menu.style.top, "392px");
  assert.deepEqual(c.state(), [false, "true", "first", true]);
  assert.doesNotMatch(c.menu.innerHTML, /<Japan>/);
  assert.deepEqual(
    [...c.menu.innerHTML.matchAll(/data-action="(\w+)" data-key="japan"/g)].map((m) => m[1]),
    ["enter", "meta", "variant", "askTrash"],
  );
  c.event("pointerdown", { target: {} });
  assert.deepEqual(c.state(), [true, "false", "first", false]);
  assert.equal(c.event("contextmenu", { target: { closest: () => null } }), false);
});

test("editor menu toggles from its button, supports keyboard navigation and explains a busy post", () => {
  const c = fixture({ editor: true, busy: true });
  c.controller.open(c.trigger);
  assert.doesNotMatch(c.menu.innerHTML, /data-action="(enter|variant)"/);
  assert.match(c.menu.innerHTML, /data-action="meta"/);
  assert.match(c.menu.innerHTML, /data-action="askTrash"[^>]+disabled aria-describedby="postMenuBusy"/);
  c.controller.open(c.trigger);
  assert.equal(c.menu.hidden, true);
  assert.equal(c.event("keydown", { shiftKey: true, key: "F10" }), true);
  c.key("ArrowUp");
  assert.equal(c.state()[2], "last");
  c.key("Escape");
  assert.deepEqual(c.state(), [true, "false", "trigger", false]);
});

test("a planner entry supports the keyboard menu and releases observers when scrolled or detached", () => {
  const c = fixture({ card: false });
  assert.equal(c.event("keydown", { key: "ContextMenu" }), true);
  assert.match(c.menu.innerHTML, /data-action="enter"/);
  assert.doesNotMatch(c.menu.innerHTML, /data-action="variant"/);
  c.event("scroll", { target: {} });
  assert.equal(c.menu.hidden, true);
  c.controller.open(c.trigger);
  c.detach();
  assert.deepEqual(c.state(), [true, "false", "first", false]);
});
