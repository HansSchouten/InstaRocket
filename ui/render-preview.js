// The editor already owns the clock and soundtrack. Decode the matching cut silently.
function createRenderPreview(draw, refreshPreviews) {
  let url = "", player, sampler, thumbs = [], moments, lastPaint = 0;

  function video() {
    const el = document.createElement("video");
    el.muted = el.playsInline = true;
    el.src = url;
    return el;
  }
  function release(el) {
    if (!el) return;
    el.onloadeddata = el.onseeked = el.onerror = null;
    el.pause();
    el.removeAttribute("src");
    el.load();
  }

  // Sample a representative frame per shot, never seeking the main player.
  function sample() {
    if (!sampler || sampler.seeking || !sampler.readyState || !player.paused) return;
    sampler.currentTime = moments[thumbs.length];
  }
  function capture() {
    const still = document.createElement("canvas");
    const scale = 152 / Math.max(sampler.videoHeight, sampler.videoWidth);
    still.width = Math.max(1, Math.round(sampler.videoWidth * scale));
    still.height = Math.max(1, Math.round(sampler.videoHeight * scale));
    still.getContext("2d").drawImage(sampler, 0, 0, still.width, still.height);
    thumbs.push(still);
    if (thumbs.length === moments.length) {
      release(sampler);
      sampler = null;
    }
    if (!sampler || performance.now() - lastPaint > 350) {
      lastPaint = performance.now();
      refreshPreviews();
    }
    sample();
  }

  function load(src, scenes) {
    if (url === (src || "")) return;
    release(player);
    release(sampler);
    player = sampler = null;
    thumbs = [];
    url = src || "";
    refreshPreviews();
    if (!url) return;
    player = video();
    player.onloadeddata = player.onseeked = draw;
    player.onerror = () => { load(""); draw(); };
    let start = 0;
    moments = scenes.map(({ frames }) => {
      const time = (start + frames / 2) / 30;
      start += frames;
      return time;
    });
    sampler = video();
    sampler.onloadeddata = sample;
    sampler.onseeked = capture;
  }

  function paint(ctx, index, time, playing) {
    if (!player) return false;
    const image = time === null ? thumbs[index] : player;
    if (!image) return false;
    if (image === player) {
      if (!player.readyState) return false;
      const at = Math.max(0, Math.min(time, player.duration - 1 / 60));
      if (!player.seeking && Math.abs(player.currentTime - at) > (playing ? 0.12 : 0.001))
        player.currentTime = at;
      if (playing && player.paused && !player.ended) player.play().catch(() => {});
      if (player.seeking || player.readyState < 2) return true;
    }
    ctx.drawImage(image, 0, 0, ctx.canvas.width, ctx.canvas.height);
    return true;
  }

  return { load, paint, pause() { player?.pause(); sample(); } };
}
