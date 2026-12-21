// One live reader per open log. Queue updates can replace the rows behind the dialog.
function createJobLog({ $, emit, popup, btn, icon, esc, live, stateTag }) {
  const clock = new Intl.DateTimeFormat("nl-NL", { timeStyle: "medium" });
  let view, timer;

  function open(job, title, caption) {
    clearTimeout(timer);
    view = { job_id: job.id, owner_id: job.project_id, state: job.state, newest: 0, oldest: 0 };
    const date = new Date(job.created * 1000).toLocaleString("nl-NL", { dateStyle: "medium", timeStyle: "short" });
    popup("Logboek", `<div id="jobLog">
      <div class="logHeader">
        <div><h3>${esc(title)}</h3><div class="fine">${esc(caption)} · ${esc(date)}</div></div>
        <div id="logState" role="status">${stateTag(job)}</div>
      </div>
      <div id="logScroll" tabindex="0" aria-label="Logboek, nieuwste actie bovenaan">
        <div id="logEntries"></div>
        <div id="logNotice" role="status">Logboek laden…</div>
        <button id="olderLog" class="flat" data-action="olderLog" hidden>Oudere acties laden</button>
      </div>
    </div>`);
    $("#logScroll").focus();
    request();
  }

  function request(older = false) {
    if (!$("#jobLog")?.isConnected) return;
    if (view.pending) {
      if (older) view.loadOlder = true;
      return;
    }
    clearTimeout(timer);
    $("#olderLog").disabled = older;
    view.pending = emit("job_log", {
      job_id: view.job_id,
      owner_id: view.owner_id,
      before: older ? view.oldest : 0,
      after: older ? 0 : view.newest,
    }, false);
  }

  function entry(row) {
    const date = new Date(row.time * 1000);
    const text = esc(row.message);
    return `<div class="logEntry" data-kind="${esc(row.kind)}">
      <time datetime="${date.toISOString()}" title="${date.toLocaleDateString("nl-NL")}">${clock.format(date)}</time>
      ${row.details
        ? `<details><summary><span>${text}</span>${icon("right")}</summary><pre>${esc(row.details)}</pre></details>`
        : `<span>${text}</span>`}
    </div>`;
  }

  function reply({ log, error }, command) {
    if (!$("#jobLog") || view.pending !== command.id) return;
    view.pending = null;
    const notice = $("#logNotice"), older = $("#olderLog");
    older.disabled = false;
    if (error) {
      notice.hidden = false;
      if (command.before) older.hidden = true;
      const retry = command.before ? "olderLog" : "retryLog";
      notice.innerHTML = esc(error) + btn(retry, "Opnieuw proberen", "reset", "flat");
      view.loadOlder = false;
      return;
    }
    const wasLive = live(view);
    if (view.state !== log.state) {
      view.state = log.state;
      $("#logState").innerHTML = stateTag(view);
    }
    const rows = log.entries;
    if (rows.length) {
      const scroller = $("#logScroll");
      const height = scroller.scrollHeight;
      // Only follow the latest action when the reader is already at the top.
      const hold = !command.before && (scroller.scrollTop > 1 || scroller.querySelector("details[open]"));
      $("#logEntries").insertAdjacentHTML(command.before ? "beforeend" : "afterbegin", rows.map(entry).join(""));
      if (hold) scroller.scrollTop += scroller.scrollHeight - height;
      if (!command.before) view.newest = rows[0].id;
      if (!command.after) view.oldest = rows.at(-1).id;
    }
    notice.hidden = !!view.newest;
    notice.textContent = live(view) ? "Wachten op de eerste actie…" : "Geen logregels beschikbaar.";
    if (!command.after) older.hidden = !log.more;
    // A job may finish while loading older entries. Fetch its final events as well.
    if ((command.after && log.more) || (command.before && wasLive && !live(view))) request();
    else if (view.loadOlder) {
      view.loadOlder = false;
      request(true);
    } else if (live(view)) timer = setTimeout(request, 1500);
  }

  return { open, reply, request };
}
