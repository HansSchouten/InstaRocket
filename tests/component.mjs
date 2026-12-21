// In-memory fixture for the Streamlit component's command and reply protocol.
import { readFileSync } from "node:fs";

// Streamlit serves the component scripts as a single ES module.
const bundle = ["planner.js", "post-menu.js", "voice-picker.js", "workspace.js", "editor.js"]
  .map((file) => readFileSync(new URL("../ui/" + file, import.meta.url), "utf8"))
  .join("\n");
const { default: mount } = await import(
  "data:text/javascript;base64," + Buffer.from(bundle).toString("base64")
);

export function fixture(t, initial = {}) {
  t.mock.method(globalThis, "setTimeout", () => 0);
  const elements = new Map(),
    checkboxes = new Map(),
    handlers = {},
    sent = [];
  function get(key) {
    if (!elements.has(key)) {
      elements.set(key, {
        style: {},
        hidden: true,
        value: "",
        dataset: {},
        setAttribute(name, value) {
          if (name === "data-key") this.dataset.key = value;
        },
        insertAdjacentHTML(_, text) {
          this.innerHTML = text;
        },
        showModal() {
          this.open = true;
        },
        close() {
          this.open = false;
        },
        focus() {},
        classList: { toggle() {} },
        getContext: () => ({ fillRect() {}, clearRect() {} }),
      });
    }
    return elements.get(key);
  }
  function setChecked(selector, ...values) {
    checkboxes.set(
      selector,
      values.map((value) => ({ value, checked: true })),
    );
  }
  const root = {
    ariaBusy: "true",
    classList: { toggle() {} },
    querySelector: get,
    querySelectorAll(selector) {
      const boxes = checkboxes.get(selector.replace(/:checked$/, "")) || [];
      return selector.endsWith(":checked") ? boxes.filter((box) => box.checked) : boxes;
    },
    addEventListener(name, fn) {
      handlers[name] = fn;
    },
  };
  const draft = {
    scenes: [1, 2].map((uid) => ({
      uid,
      title: "Origineel",
      line: "Tekst",
      file: "a.png",
      frames: 180,
      motion: "auto",
      focus_x: 50,
      focus_y: 50,
    })),
  };
  const data = {
    project: "japan",
    settings: { duration: 12 },
    draft,
    defaults: draft,
    revision: "start",
    library: {
      "a.png": { uid: 1, kind: "ai" },
      "b.png": { uid: 1, kind: "ai" },
    },
    versions: [],
    snapshots: {},
    workspace: {
      projects: { falcotravel: "FalcoTravel", faunamap: "FaunaMap", landrivals: "LandRivals" },
      project_id: "falcotravel",
      groups: [
        { id: "first", name: "Reizen", default_type: "", days: [] },
        { id: "birds", name: "Vogelreizen", default_type: "bird", days: [1, 3] },
      ],
      posts: [
        {
          id: "japan",
          folder: "first",
          title: "Japan",
          status: "concept",
          stage: "ready",
          width: 1080,
          height: 1920,
          duration: 12,
          count: 2,
        },
      ],
      types: [
        {
          id: "bird",
          folder: "birds",
          name: "Vogelen",
          width: 1920,
          height: 1080,
          duration: 24,
          voice: "nl_NL-pim-medium",
          scenes: [
            { role: "Opening", frames: 360 },
            { role: "Detail", frames: 360 },
          ],
        },
      ],
    },
    ...initial,
  };
  const send = (key, value) => sent.push(value);
  get("#startup").hidden = false;
  const parentElement = { querySelector: () => root };
  const update = (patch = {}) =>
    mount({ parentElement, data: { ...data, ...patch }, setTriggerValue: send });
  update();
  const action = (action, i = 0) =>
    handlers.click({
      target: {
        closest: (selector) => selector === "button[data-action]" && { dataset: { action, i, key: i } },
      },
    });
  function finish(id, result) {
    update({ reply: { id }, job: { id, project: data.project, result, running: false } });
  }
  get("#prompt").value = "Kyoto";
  return { sent, action, update, finish, get, handlers, data, setChecked, root };
}
