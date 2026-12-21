// The menu lives beside the scrollable views in Studio's shadow root.
function createPostMenu({ root, $, icon, esc, postById, task }) {
  const menu = $("#postMenu");
  let owner, observer;

  function close(restoreFocus = false) {
    if (!owner) return;
    observer.disconnect();
    menu.hidden = true;
    const previous = owner;
    owner = null;
    if (previous.dataset.action === "postMenu") previous.setAttribute("aria-expanded", "false");
    if (restoreFocus) previous.focus({ preventScroll: true });
  }

  function position(trigger, pointer) {
    const bounds = root.getBoundingClientRect();
    const view = root.ownerDocument.defaultView;
    const left = Math.max(bounds.left, 0) + 8;
    const top = Math.max(bounds.top, 0) + 8;
    const right = Math.min(bounds.right, view.innerWidth) - 8;
    const bottom = Math.min(bounds.bottom, view.innerHeight) - 8;
    menu.style.maxWidth = Math.max(0, right - left) + "px";
    menu.style.maxHeight = Math.max(0, bottom - top) + "px";
    const { width, height } = menu.getBoundingClientRect();
    const anchor = trigger.getBoundingClientRect();
    const x = pointer ? pointer.clientX : anchor.right - width;
    let y = pointer ? pointer.clientY : anchor.bottom + 5;
    if (y + height > bottom) y = (pointer ? pointer.clientY : anchor.top - 5) - height;
    menu.style.left = Math.max(left, Math.min(x, right - width)) - bounds.left + "px";
    menu.style.top = Math.max(top, Math.min(y, bottom - height)) - bounds.top + "px";

    // Observe only this component. Detaching it also collapses its box and closes the menu.
    observer = new ResizeObserver(() => {
      const box = root.getBoundingClientRect();
      if (!root.isConnected || box.width !== bounds.width || box.height !== bounds.height) close();
    });
    observer.observe(root);
  }

  function open(trigger, pointer) {
    const toggle = owner === trigger && !pointer;
    close();
    if (toggle) return;
    const card = trigger.closest("[data-post]");
    const key = card?.dataset.post || trigger.dataset.key;
    const post = postById(key);
    if (!post) return;
    const waiting = task(key);
    const running = waiting?.state === "running";
    const item = (action, symbol, label, disabled = false) =>
      `<button role="menuitem" tabindex="-1" data-action="${action}" data-key="${esc(key)}" ${disabled ? 'disabled aria-describedby="postMenuBusy"' : ""}>${icon(symbol)}${label}</button>`;
    menu.innerHTML = `<div class="postMenuTitle" title="${esc(post.title)}">${esc(post.title)}</div>
      ${card && waiting ? item("jobs", "clock", "Naar wachtrij") : ""}
      ${card && !waiting && post.stage !== "plan" ? item("enter", "expand", "Post openen") : ""}
      ${post.stage !== "idea" ? item("openStoryboard", "film", "Storyboard bekijken") : ""}
      ${item("meta", "sliders", "Postinstellingen")}
      ${card?.matches(".postcard") ? item("variant", "copy", "Variant maken") : ""}
      <hr role="separator">
      ${item("askTrash", "remove", "Verwijderen", running)}
      ${running ? '<small id="postMenuBusy">Wacht tot de taak is afgerond.</small>' : ""}`;
    owner = trigger;
    if (trigger.dataset.action === "postMenu") trigger.setAttribute("aria-expanded", "true");
    menu.hidden = false;
    position(trigger, pointer);
    menu.scrollTop = 0;
    menu.querySelector("button").focus({ preventScroll: true });
  }

  function context(e) {
    const card = e.target.closest("[data-post]");
    const trigger =
      e.target.closest('[data-action="postMenu"]') ||
      card?.querySelector('[data-action="postMenu"]') ||
      card?.querySelector("button");
    if (!trigger) return;
    e.preventDefault();
    open(trigger, e.type === "contextmenu" && e.button === 2 ? e : null);
  }
  root.addEventListener("contextmenu", context);
  root.addEventListener("keydown", (e) => {
    if (e.key === "ContextMenu" || (e.shiftKey && e.key === "F10")) context(e);
  });
  function outside(e) {
    if (!owner || menu.contains(e.target)) return;
    if (owner.dataset.action === "postMenu" && owner.contains(e.target)) return;
    close();
  }
  root.addEventListener("pointerdown", outside);
  root.addEventListener("focusin", outside);
  root.addEventListener(
    "scroll",
    (e) => {
      if (owner && !menu.contains(e.target)) close();
    },
    true,
  );

  // Keep the clicked button intact for the editor's delegated action handler.
  menu.onclick = (e) => {
    if (e.target.closest("button:enabled")) close();
  };
  menu.onkeydown = (e) => {
    e.stopPropagation();
    if (e.key === "Escape" || e.key === "Tab") {
      if (e.key === "Escape") e.preventDefault();
      close(true);
      return;
    }
    if (!["ArrowDown", "ArrowUp", "Home", "End"].includes(e.key)) return;
    e.preventDefault();
    const items = [...menu.querySelectorAll("button:enabled")];
    const i = items.indexOf(e.target);
    const next = { ArrowDown: i + 1, ArrowUp: i - 1, Home: 0, End: items.length - 1 };
    items[(next[e.key] + items.length) % items.length].focus();
  };
  return { open, close };
}
