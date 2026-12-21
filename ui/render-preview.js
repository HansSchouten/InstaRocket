// The editor owns the clock. Each new publication replaces only the time it covers.
function createRenderPreview(draw, refreshPreviews) {
  let signature, sources = [], length = 0;
  const bounds = new Map();
  const failed = new Set(), thumbs = new Map(), pending = new Map();
  let sampler, lastRefresh = 0, paintedAt = -1;

  function release(player) {
    if (!player) return;
    const el = player.el;
    el.onload = el.onloadedmetadata = el.onloadeddata = el.onseeked = el.onerror = null;
    el.pause?.();
    el.removeAttribute("src");
    el.load?.();
  }

  function open(clip, ready, error) {
    const el = document.createElement(clip.kind === "image" ? "img" : clip.kind);
    if (clip.kind === "image") el.onload = ready;
    else {
      el.muted = el.playsInline = true;
      el.preload = "auto";
      el.onloadedmetadata = el.onloadeddata = el.onseeked = ready;
    }
    el.onerror = error;
    el.src = clip.src;
    return { el, src: clip.src, kind: clip.kind };
  }

  function pause(player) {
    if (!player) return;
    player.el.pause?.();
    player.requested = false;
    player.seek = null;
  }

  function position(player, seconds, playing = false, muted = true) {
    const el = player.el;
    if (player.kind === "image") return !!el.naturalWidth;
    el.muted = muted;
    if (!playing && player.requested) pause(player);
    const target = Math.max(0, Math.min(seconds, el.readyState ? el.duration - 0.001 : seconds));
    if (!el.seeking && (el.readyState || playing)) {
      // Let slow decoders display a frame between clock corrections.
      const drift = Math.abs(el.currentTime - target);
      const seek = player.requested
        ? drift > 0.12 && performance.now() >= (player.retryAt || 0)
        : drift > 0.001 && player.seek !== target;
      if (seek) {
        player.seek = target;
        player.retryAt = performance.now() + 400;
        el.currentTime = target;
      }
    }
    if (playing && !player.requested) {
      player.requested = true;
      el.play().catch(() => {});
    }
    return !el.seeking && el.readyState >= 2;
  }

  // Resolve overlaps once per revision. Splitting a visible span never changes
  // its source time, including on the far side of a shorter replacement.
  function spans(audio) {
    const clips = sources.filter(c => (c.kind === "audio") === audio && !failed.has(c.kind + c.src));
    const cuts = [...new Set([0, length, ...clips.flatMap(c => [c.start, c.end])])]
      .filter(t => t >= 0 && t <= length).sort((a, b) => a - b);
    const result = [];
    for (let i = 0; i + 1 < cuts.length; ++i) {
      const start = cuts[i], end = cuts[i + 1];
      const clip = clips.findLast(c => c.start <= start && start < c.end);
      if (result.length && result.at(-1).clip === clip) result.at(-1).end = end;
      else result.push({ start, end, clip });
    }
    return result;
  }

  const local = (clip, t) => t - clip.start + (clip.offset || 0);
  const same = (player, clip) => player && player.src === clip?.src && player.kind === clip.kind;
  const at = t => Math.max(0, Math.min(t, length - 0.000001));

  // Only hold a decoder for the current span and its immediate successor.
  function track(audio) {
    let ranges = [], active, next;
    function update() {
      ranges = spans(audio);
      if (!ranges.some(r => same(active, r.clip))) { release(active); active = null; }
      if (!ranges.some(r => same(next, r.clip))) { release(next); next = null; }
    }
    function create(clip) {
      const player = open(clip, () => {
        if (player === active) draw();
        else if (player === next) position(player, player.start);
      }, () => {
        failed.add(clip.kind + clip.src);
        update();
        refreshPreviews();
        draw();
      });
      player.origin = local(clip, 0);
      return player;
    }
    const matches = (player, clip) => same(player, clip) && Math.abs(player.origin - local(clip, 0)) < 1e-6;
    function sync(t, playing, muted) {
      const i = ranges.findIndex(r => t < r.end);
      const clip = ranges[i]?.clip, after = ranges[i + 1];
      if (!matches(active, clip)) {
        release(active);
        active = null;
        if (matches(next, clip)) { active = next; next = null; }
        else if (clip) active = create(clip);
      }
      if (!matches(next, after?.clip)) {
        release(next);
        next = after?.clip ? create(after.clip) : null;
      }
      if (next) {
        next.start = local(after.clip, after.start);
        position(next, next.start);
      }
      if (!active) return null;
      const ready = position(active, local(clip, t), playing, muted);
      return ready || audio ? active.el : null;
    }
    const clip = t => ranges.find(r => t < r.end)?.clip;
    function representative([start, end]) {
      const middle = (start + end) / 2;
      if (clip(middle)) return middle;
      const span = ranges.find(r => r.clip && r.end > start && r.start < end);
      return span ? (Math.max(start, span.start) + Math.min(end, span.end)) / 2 : middle;
    }
    return { update, sync, pause: () => pause(active), clip, representative, get ranges() { return ranges; } };
  }
  const picture = track(false), sound = track(true);

  // A single, separate decoder fills the filmstrip without seeking the player.
  function sample() {
    const request = pending.values().next().value;
    if (!request) {
      release(sampler);
      sampler = null;
      return;
    }
    const { clip, seconds, key } = request;
    if (!same(sampler, clip)) {
      release(sampler);
      sampler = open(clip, sample, () => {
        for (const [k, item] of pending) {
          if (same(sampler, item.clip)) {
            pending.delete(k);
            thumbs.set(k, { src: clip.src, image: null });
          }
        }
        sample();
      });
      return;
    }
    if (!position(sampler, seconds)) return;
    const el = sampler.el, w = el.videoWidth || el.naturalWidth, h = el.videoHeight || el.naturalHeight;
    const image = document.createElement("canvas");
    const scale = 152 / Math.max(w, h);
    image.width = Math.max(1, Math.round(w * scale));
    image.height = Math.max(1, Math.round(h * scale));
    image.getContext("2d").drawImage(el, 0, 0, image.width, image.height);
    thumbs.set(key, { src: clip.src, image });
    pending.delete(key);
    if (!pending.size || performance.now() - lastRefresh > 300) {
      lastRefresh = performance.now();
      refreshPreviews();
    }
    queueMicrotask(sample);
  }

  function thumbnail(t) {
    const clip = picture.clip(t);
    if (!clip) return;
    const seconds = clip.kind === "image" ? 0 : local(clip, t);
    const key = clip.src + "|" + Math.floor(seconds * 30);
    if (!thumbs.has(key) && !pending.has(key)) {
      pending.set(key, { clip, seconds, key });
      if (pending.size === 1) queueMicrotask(sample);
    }
    return thumbs.get(key)?.image;
  }

  function load(src, scenes = [], clips = []) {
    // Keep source times attached to scene identities while the editor saves a new order.
    let total = 0;
    bounds.clear();
    for (const scene of scenes) {
      const start = total / 30;
      total += scene.frames;
      bounds.set(scene.uid, { start, end: total / 30, scene });
    }
    const revision = JSON.stringify([src, scenes.map(s => [s.uid, s.frames]), clips]);
    if (signature === revision) return;
    signature = revision;
    length = total / 30;
    sources = src ? [{ src, kind: "video", start: 0, end: length }, ...clips] : clips;
    if (!sources.length) paintedAt = -1;
    const urls = new Set(sources.map(c => c.src));
    for (const [key, thumb] of thumbs) if (!urls.has(thumb.src)) thumbs.delete(key);
    pending.clear();
    release(sampler);
    sampler = null;
    failed.clear();
    picture.update();
    sound.update();
    refreshPreviews();
  }

  function paint(ctx, scene, fraction, main, playing) {
    const range = bounds.get(scene.uid);
    if (!sources.length || !range) return false;
    const { start, end, scene: old } = range;
    if (scene.file !== old.file || scene.source !== old.source ||
        (scene.file && (scene.motion !== old.motion || scene.focus_x !== old.focus_x || scene.focus_y !== old.focus_y)))
      return false;
    const t = !main && !fraction ? picture.representative([start, end])
      : Math.min(end - 0.000001, start + fraction * scene.frames / 30);
    const image = main ? picture.sync(t, playing, true) : thumbnail(t);
    if (!image) {
      // When a revision arrives while paused, retain the previous frame until
      // the new one decodes. Never carry it to another time or into a gap.
      if (main && t === paintedAt && picture.clip(t)) return true;
      if (main) paintedAt = -1;
      return false;
    }
    ctx.drawImage(image, 0, 0, ctx.canvas.width, ctx.canvas.height);
    if (main) paintedAt = t;
    return picture.clip(t);
  }

  return {
    load, paint,
    videoSpans: () => picture.ranges.filter(r => r.clip?.kind === "video"),
    syncAudio(time, playing, muted) { return !!sound.sync(at(time), playing, muted); },
    pause() { picture.pause(); sound.pause(); },
  };
}
