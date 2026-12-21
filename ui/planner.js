// Calendar dates are local civil days. Move in whole days at noon, including over DST changes.
function plannerDate(date = new Date()) {
  const part = (n) => String(n).padStart(2, "0");
  return `${String(date.getFullYear()).padStart(4, "0")}-${part(date.getMonth() + 1)}-${part(date.getDate())}`;
}

const plannerNoon = (date) => new Date(date + "T12:00:00");
const plannerWeekday = (date) => (plannerNoon(date).getDay() + 6) % 7;

function plannerGroups(workspace, date) {
  const override = workspace.calendar_exceptions?.[date];
  const day = plannerWeekday(date);
  return workspace.post_types.filter((g) =>
    override ? override.post_type_ids.includes(g.id) : g.days.includes(day),
  );
}

function createPlanner({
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
}) {
  let selected, mode;
  function reset() {
    selected = plannerDate();
    mode = "month";
  }
  reset();

  function shift(date, distance) {
    const d = plannerNoon(date);
    d.setDate(d.getDate() + distance);
    return plannerDate(d);
  }
  function changeMonth(date, direction) {
    const d = plannerNoon(date);
    const day = d.getDate();
    d.setMonth(d.getMonth() + direction + 1, 0);
    d.setDate(Math.min(day, d.getDate()));
    return plannerDate(d);
  }

  const monday = (date) => shift(date, -plannerWeekday(date));
  // Keep the surrounding partial weeks within four-digit years as well.
  const valid = (date) =>
    /^\d{4}-\d{2}-\d{2}$/.test(date) &&
    date >= "0002-01-01" &&
    date <= "9998-12-31" &&
    plannerDate(plannerNoon(date)) === date;
  // ISO weeks belong to the year containing their Thursday. Compare dates in UTC
  // so a summer time transition cannot move the result by a week.
  function weekNumber(start) {
    const year = shift(start, 3).slice(0, 4);
    return 1 + (Date.parse(start) - Date.parse(monday(year + "-01-04"))) / 604800000;
  }
  const format = (date, opts) => plannerNoon(date).toLocaleDateString("nl-NL", opts);
  const capital = (value) => value[0].toUpperCase() + value.slice(1);
  const fullDate = (date) => capital(format(date, { dateStyle: "full" }));
  const shortDate = (date) => format(date, { day: "numeric", month: "short" });
  let indexedPosts;
  const dates = new Map();
  function postsOn(date) {
    const { posts } = space();
    if (posts !== indexedPosts) {
      indexedPosts = posts;
      dates.clear();
      for (const post of posts) {
        const key = (post.when || post.planned_date || "").slice(0, 10);
        if (!key) continue;
        if (!dates.has(key)) dates.set(key, []);
        dates.get(key).push(post);
      }
    }
    return dates.get(date) || [];
  }
  const postType = (post) =>
    space().post_types.find((g) => g.id === post.post_type_id) ?? { id: null, name: "Zonder posttype" };
  const color = (id) => colors[space().post_types.findIndex((g) => g.id === id) % colors.length] || "var(--dim)";
  const dot = (id) => `<span class="dot" style="background:${color(id)}"></span>`;
  const symbols = { concept: "pen", ingepland: "clock", geplaatst: "check" };
  const exceptionMark = '<span class="calDiamond" aria-hidden="true"></span>';
  const undated = () => space().posts.filter((p) => p.status === "concept" && !p.planned_date && !p.when);
  const available = (date, posts = postsOn(date)) => {
    const filled = new Set(posts.map((p) => p.post_type_id));
    return plannerGroups(space(), date).filter((g) => !filled.has(g.id));
  };
  function defaults() {
    return {
      date: selected,
      post_type_id: available(selected)[0]?.id ?? plannerGroups(space(), selected)[0]?.id ?? null,
    };
  }

  function toolbar() {
    const month = mode === "month";
    const start = monday(selected),
      end = shift(start, 6);
    const year = start.slice(0, 4) === end.slice(0, 4) ? "" : " " + start.slice(0, 4);
    const range = shortDate(start) + year + " – " + shortDate(end) + " " + end.slice(0, 4);
    const heading = month
      ? capital(format(selected, { month: "long", year: "numeric" }))
      : "Week " + weekNumber(start);
    const period = month ? "maand" : "week";
    return `<div class="calBar">
      <div class="calPeriod" aria-live="polite"><h1>${heading}</h1>${month ? "" : `<span>${range}</span>`}</div>
      <div class="calNav">
        ${button("plannerMove", -1, icon("left"), "flat", "Vorige " + period)}
        ${btn("plannerToday", "Vandaag", "", "secondary")}
        ${button("plannerMove", 1, icon("right"), "flat", "Volgende " + period)}
        ${btn("plannerJump", "", "calendar", "flat", "Ga naar datum")}
      </div>
      <div class="queueSwitch" role="group" aria-label="Kalenderweergave">
        ${["month", "week"].map((k) => `<button data-action="plannerView" data-key="${k}" aria-pressed="${mode === k}" class="${mode === k ? "sel" : "flat"}">${k === "month" ? "Maand" : "Week"}</button>`).join("")}
      </div>
    </div>`;
  }

  // A dated post occupies its type's slot. A one-day override only replaces
  // suggestions, so it can never hide an actual post or change its status.
  function day(date) {
    const posts = postsOn(date).sort((a, b) => (a.when || "z").localeCompare(b.when || "z"));
    const entries = posts.map((post) => ({ post, group: postType(post) }));
    for (const group of available(date, posts)) entries.push({ group });
    const override = space().calendar_exceptions?.[date];
    return { date, entries, override };
  }
  const postTime = (post) => post.when?.slice(11, 16);
  function slotLabel({ post, group }) {
    return post
      ? [postTime(post), post.title, statuses[post.status], group.name].filter(Boolean).join(" · ")
      : group.name;
  }
  function event({ post, group }) {
    const mark = post ? icon(symbols[post.status]) : '<span class="calOpen"></span>';
    return `<span class="calEvent ${post ? "calActual" : ""}" style="--slot:${color(group.id)}">
      ${mark}<span>${esc(post?.title || group.name)}</span>
      ${post ? `<small>${esc([postTime(post), statuses[post.status]].filter(Boolean).join(" · "))}</small>` : ""}
    </span>`;
  }
  function dayButton(date, today) {
    const { entries, override } = day(date);
    const month = mode === "month";
    const outside = month && date.slice(0, 7) !== selected.slice(0, 7);
    const label = [fullDate(date), override && "Uitzondering", override?.note, ...entries.map(slotLabel)]
      .filter(Boolean)
      .join(" · ");
    const visible = month ? entries.slice(0, 2) : entries;
    const note = override?.note || (override && !override.post_type_ids.length ? "Vrij" : "");
    const num = +date.slice(-2);
    return `<button class="calCell${outside ? " calOutside" : ""}" data-action="plannerDate" data-key="${date}" aria-pressed="${date === selected}" ${date === today ? 'aria-current="date"' : ""} aria-label="${esc(label)}" title="${esc(label)}">
      <span class="calStamp">
        <time datetime="${date}">${num}</time>
        ${month ? "" : `<span>${week[plannerWeekday(date)]}<small>${shortDate(date)}</small></span>`}
        ${override ? exceptionMark : ""}
      </span>
      <span class="calItems">
        ${note ? `<span class="calNote">${esc(note)}</span>` : ""}
        ${visible.map(event).join("")}
        ${entries.length > visible.length ? `<small>+${entries.length - visible.length} meer</small>` : ""}
        ${month || note || entries.length ? "" : "<small>Geen post gepland</small>"}
      </span>
      ${month ? "" : icon("right")}
    </button>`;
  }
  function calendar() {
    const today = plannerDate();
    if (mode === "week") {
      const start = monday(selected);
      return `<div class="calAgenda">${week.map((_, i) => dayButton(shift(start, i), today)).join("")}</div>`;
    }
    const first = selected.slice(0, 7) + "-01";
    const next = changeMonth(first, 1);
    let html = '<div class="calGrid"><div class="calWeekday">Wk</div>';
    html += week
      .map((name) => `<div class="calWeekday">${name.slice(0, 2)}<span>${name.slice(2)}</span></div>`)
      .join("");
    for (let start = monday(first); start < next; start = shift(start, 7)) {
      const n = weekNumber(start);
      html += button("plannerWeek", start, n, "calWeekNumber", "Open week " + n);
      html += week.map((_, i) => dayButton(shift(start, i), today)).join("");
    }
    return html + "</div>";
  }
  function details() {
    const { date, entries, override } = day(selected);
    const scheduled = entries
      .map(({ post, group }) => {
        if (!post)
          return button(
            "plannerNew",
            group.id,
            `${dot(group.id)}<span>${esc(group.name)}<small>Nieuwe post</small></span>${icon("plus")}`,
            "calDetailItem",
            "Nieuwe post · " + group.name,
          );
        const info = [group.name, postTime(post), statuses[post.status]].filter(Boolean).join(" · ");
        return `<div class="calDetailItem" data-post="${esc(post.id)}">${dot(group.id)}
        ${button("enter", post.id, `<span>${esc(post.title)}<small>${esc(info)}</small></span>`, "calTitle")}
        ${button("meta", post.id, icon("sliders"), "flat", "Postinstellingen · " + post.title)}
      </div>`;
      })
      .join("");
    const canEdit = space().post_types.length || override;
    const hasDrafts = undated().length;
    return `<section class="calBox calDetail" aria-live="polite">
      <h2>${capital(format(date, { weekday: "long", day: "numeric", month: "long" }))}
        ${btn("new", "", "plus", "flat", "Nieuwe post op " + fullDate(date).toLowerCase())}
      </h2>
      ${override ? `<div class="calChange">${exceptionMark}Uitzondering</div>` : ""}
      ${override?.note ? `<p class="calMemo">${esc(override.note)}</p>` : ""}
      ${scheduled || '<p class="calEmpty">Geen post gepland.</p>'}
      ${canEdit || hasDrafts ? `<div class="calButtons">
        ${canEdit ? btn("plannerEdit", "Dag aanpassen", "pen", "secondary") : ""}
        ${hasDrafts ? btn("plannerExisting", "Concept kiezen", "copy", "flat") : ""}
      </div>` : ""}
    </section>`;
  }
  function rhythm() {
    const rows = week
      .map((name, i) => {
        const matches = space().post_types.filter((g) => g.days.includes(i));
        const labels = matches.map((g) => `<span>${dot(g.id)}${esc(g.name)}</span>`).join("");
        return button(
          "weekday",
          i,
          `<strong>${name.slice(0, 2)}</strong><span>${labels || "<small>Vrij</small>"}</span>${icon(matches.length ? "pen" : "plus")}`,
          "calRepeat",
          name + " · Weekritme bewerken",
        );
      })
      .join("");
    return `<section class="calBox calRhythm">
      <h2>${icon("calendar")}Weekritme</h2>
      ${space().post_types.length ? "<p>Kies per weekdag de vaste posttypes.</p>" + rows : "<p>Maak eerst een posttype aan om een weekritme in te stellen.</p>"}
    </section>`;
  }
  function view() {
    const legend = Object.entries(statuses)
      .map(([key, title]) => `<span>${icon(symbols[key])}${title}</span>`)
      .join("");
    return `${toolbar()}<div class="calLayout">
      <section class="calMain" aria-label="Publicatiekalender">
        ${calendar()}
        <div class="calLegend"><span><span class="calOpen"></span>Open plek</span>${legend}<span>${exceptionMark}Uitzondering</span></div>
      </section>
      <div class="calSidebar">${details()}${rhythm()}</div>
    </div>`;
  }
  function editDay() {
    const override = space().calendar_exceptions?.[selected];
    const chosen = plannerGroups(space(), selected);
    const regular = space()
      .post_types.filter((g) => g.days.includes(plannerWeekday(selected)))
      .map((g) => g.name)
      .join(", ");
    const choices = space()
      .post_types.map(
        (g) =>
          `<label><input type="checkbox" class="plannerGroup" value="${esc(g.id)}" ${chosen.includes(g) ? "checked" : ""}>${dot(g.id)}${esc(g.name)}</label>`,
      )
      .join("");
    popup(
      fullDate(selected),
      `<p class="description">Pas alleen deze datum aan. Laat alles leeg om een dag over te slaan. Bestaande posts blijven staan.</p>
      <div class="calRegular">Weekritme · ${esc(regular || "Vrij")}</div>
      <div class="dayOptions">${choices}</div>
      ${choices ? btn("plannerClear", "Alles uitvinken", "", "flat") : ""}
      <div class="field calNoteField"><label for="plannerNote">Notitie · optioneel</label>
      <input id="plannerNote" placeholder="Bijvoorbeeld Kerstmis" value="${esc(override?.note)}"></div>`,
      (override ? btn("plannerReset", "Weekritme herstellen", "reset", "flat") : "") +
        btn("plannerSave", "Alleen deze dag opslaan", "check", "primary"),
    );
  }
  function choosePost() {
    const slots = new Set(plannerGroups(space(), selected).map((g) => g.id));
    const list = undated().sort((a, b) => Number(slots.has(b.post_type_id)) - Number(slots.has(a.post_type_id)));
    popup(
      "Concept kiezen",
      `<p class="description">Koppel een concept aan ${esc(fullDate(selected).toLowerCase())}. De status blijft Concept.</p>` +
        list
          .map((p) =>
            button(
              "plannerAssign",
              p.id,
              `${dot(p.post_type_id)}<span>${esc(p.title)}<small>${esc(postType(p).name)}</small></span>${icon("plus")}`,
              "option calAssign",
            ),
          )
          .join(""),
    );
  }
  function action(name, b) {
    const key = b.dataset.key;
    const previous = selected;
    switch (name) {
      case "plannerView":
        mode = key;
        break;
      case "plannerMove":
        selected = mode === "week" ? shift(selected, 7 * Number(key)) : changeMonth(selected, Number(key));
        break;
      case "plannerToday":
        selected = plannerDate();
        break;
      case "plannerJump":
        popup(
          "Ga naar datum",
          `<div class="field"><label for="plannerTarget">Datum</label><input type="date" id="plannerTarget" min="0002-01-01" max="9998-12-31" value="${selected}"></div>`,
          btn("plannerGo", "Ga naar datum", "right", "primary"),
        );
        return true;
      case "plannerGo": {
        const input = $("#plannerTarget");
        if (!valid(input.value)) {
          toast("Kies een geldige datum.", true);
          return true;
        }
        selected = input.value;
        close();
        break;
      }
      case "plannerWeek":
        mode = "week";
        if (monday(selected) !== key) selected = key;
        break;
      case "plannerDate":
        selected = key;
        break;
      case "plannerNew":
        idea({ post_type_id: key }, false, "", selected);
        return true;
      case "plannerEdit":
        editDay();
        return true;
      case "plannerClear":
        $$(".plannerGroup").forEach((el) => (el.checked = false));
        return true;
      case "plannerReset":
        submit("calendar_exception", { date: selected, reset: true });
        return true;
      case "plannerSave":
        submit("calendar_exception", {
          date: selected,
          post_type_ids: $$(".plannerGroup:checked").map((el) => el.value),
          note: $("#plannerNote").value.trim(),
        });
        return true;
      case "plannerExisting":
        choosePost();
        return true;
      case "plannerAssign": {
        const p = undated().find((p) => p.id === key);
        if (!p) {
          toast("Dit concept heeft inmiddels een datum.", true);
          return true;
        }
        submit("metadata", {
          post: p.id,
          title: p.title,
          post_type_id: p.post_type_id,
          status: "concept",
          planned_date: selected,
          when: "",
        });
        return true;
      }
      default:
        return false;
    }
    if (!valid(selected)) {
      selected = previous;
      toast("Deze datum valt buiten het bereik van de kalender.", true);
    }
    home();
    if (name === "plannerDate") {
      $(".calDetail")?.scrollIntoView?.({ block: "nearest" });
    } else if (name === "plannerToday" || name === "plannerGo") {
      $('.calCell[aria-pressed="true"]')?.scrollIntoView?.({ block: "nearest" });
    }
    return true;
  }
  return { view, action, reset, defaults };
}
