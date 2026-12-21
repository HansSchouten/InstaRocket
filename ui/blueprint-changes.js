// Review actual differences. Original positions are independent of saved scene IDs.
function blueprintChanges(original, proposal, order) {
  const labels = {
    name: "Naam", width: "Breedte", height: "Hoogte", voice: "Stem", mood: "Muziek",
    instructions: "Stijl en vertelwijze", publication: "Caption en hashtags",
    frames: "Duur", role: "Rol", visual: "Beeldregie", source: "Beeldbron", layout: "Lay-out",
    motion: "Camera", transition: "Overgang", text_position: "Tekstpositie", palette: "Kleuren",
    screen_mode: "Schermtekst", kicker: "Bovenregel", title: "Titel", line: "Tweede regel",
    onscreen: "Regie schermtekst", voice_mode: "Voice-over", speech: "Spreektekst",
    narration: "Regie voice-over",
  };
  const entries = [];
  const old = original.scenes;
  const incoming = proposal.scenes;
  const list = (scenes) => scenes.map((s, i) => (i + 1) + ". " + s.name).join("\n");
  if (order.length !== old.length || order.some((i, j) => i !== j)) {
    entries.push({ field: "order", label: "Scènevolgorde", before: list(old), after: list(incoming) });
  }
  function fields(before, after, scene) {
    for (const [field, title] of Object.entries(labels)) {
      if (JSON.stringify(before[field]) === JSON.stringify(after[field])) continue;
      const label = (scene == null ? "Algemeen" : (scene + 1) + " · " + before.name) + " / " + title;
      entries.push({ field, label, scene, before: before[field], after: after[field] });
    }
  }
  fields(original, proposal, null);
  order.forEach((source, i) => {
    if (source != null) fields(old[source], incoming[i], source);
  });
  function apply(selected, focus) {
    const next = structuredClone(original);
    let structure = false;
    for (const i of selected) {
      const { field, scene, after } = entries[i];
      if (field === "order") structure = true;
      else (scene == null ? next : next.scenes[scene])[field] = after;
    }
    if (structure) {
      next.scenes = order.map((source, i) => source == null ? incoming[i] : next.scenes[source]);
      if (focus >= 0) focus = order.indexOf(focus);
    }
    return { next, focus };
  }
  return { entries, apply };
}


// Keep the editor mounted while the proposal is generated and reviewed.
function createBlueprintReview({ $, icon, esc, btn, toast, read, write, request, describe }) {
  let undo = null;
  const dialog = () => $("#bpChange");
  function mount() {
    undo = null;
    $("#modal .heading h2").insertAdjacentHTML("afterend",
      `<div class="bpChangeActions"><button id="bpUndo" class="flat" hidden title="Laatste AI-wijziging terugdraaien" aria-label="Laatste AI-wijziging terugdraaien">${icon("undo")}</button>
      ${btn("changeBlueprint", "Aanpassen met AI", "ai", "aiBtn")}</div>`);
    $("#bpShell").insertAdjacentHTML("beforeend", '<dialog id="bpChange" aria-labelledby="changeTitle"></dialog>');
    $("#bpUndo").onclick = () => {
      if (!undo) return;
      if (JSON.stringify(read()) !== undo.applied)
        return toast("Je hebt verder bewerkt. Je latere wijzigingen blijven behouden.", true);
      write(undo.before, undo.focus);
      undo = null;
      $("#bpUndo").hidden = true;
      toast("AI-wijziging teruggedraaid");
    };
    dialog().onclick = (event) => {
      if (event.target === dialog() || event.target.closest("[data-dismiss]")) dialog().close();
      event.stopPropagation();
    };
  }
  function show(title, body, buttons) {
    const d = dialog();
    d.innerHTML = `<div class="bpChangeBox">
      <div class="bpReviewHeader"><h2 id="changeTitle">${title}</h2><button class="flat" data-dismiss aria-label="Sluiten">${icon("close")}</button></div>
      <div class="bpChangeBody">${body}<div role="alert" id="bpChangeError"></div></div>
      <footer>${buttons}</footer></div>`;
    if (!d.open) d.showModal();
  }
  function prompt(focus, brief = "") {
    const snapshot = read();
    const scene = snapshot.scenes[focus];
    show("Blueprint aanpassen",
      `<div class="bpContext">${icon("layers")} ${esc(snapshot.name || "Blueprint")} · ${scene ? esc((focus + 1) + ". " + scene.name) : "Algemeen"}</div>
      <label for="bpBrief">Wat wil je veranderen?</label>
      <textarea id="bpBrief" rows="5" maxlength="32000" placeholder="Bijvoorbeeld: maak de opening korter en eindig met een vraag.">${esc(brief)}</textarea>
      <div id="changeStatus" role="status"></div>`,
      `<button class="flat" data-dismiss>Annuleren</button><button class="primary" id="bpPropose">${icon("ai")}Voorstel maken</button>`);
    $("#bpPropose").onclick = () => {
      const brief = $("#bpBrief").value.trim();
      if (!brief) return $("#bpBrief").focus();
      $("#bpChangeError").textContent = "";
      request({ brief, blueprint: snapshot, focus });
    };
    $("#bpBrief").focus();
  }
  function waiting(id, brief) {
    if (!dialog()?.open || $("#bpBrief")?.value.trim() !== brief)
      return toast("Wijzigingsvoorstel toegevoegd aan de wachtrij");
    $("#changeStatus").dataset.job = id;
    $("#bpBrief").readOnly = true;
    $("#bpChange footer").innerHTML = '<button class="secondary" data-dismiss>Verder op achtergrond</button>';
  }
  function failed(message) {
    const brief = $("#bpBrief").value;
    prompt($("#bpGeneral").hidden ? +$("#bpItems [aria-pressed=true]").dataset.key : -1, brief);
    $("#bpChangeError").textContent = message;
  }
  function review(result, copy = false) {
    const { original, proposal, order, reason, focus, brief } = result;
    const { entries, apply } = blueprintChanges(original, proposal, order);
    const value = (field, v) => esc(describe(field, v) || "Leeg");
    const rows = entries.map(({ field, label, before, after }, i) =>
      `<label class="bpDifference"><input type="checkbox" checked value="${i}"><span>${esc(label)}</span>
      <span class="bpOld">${value(field, before)}</span><span class="bpNew">${value(field, after)}</span></label>`
    ).join("");
    const usage = result.tokens == null ? "" :
      `<small>${result.tokens.toLocaleString("nl-NL")} tokens · API-schatting $${result.estimated_usd.toFixed(4)}</small>`;
    show("Wijzigingsvoorstel", `
      ${copy ? '<p class="description">De opgeslagen blueprint is intussen gewijzigd. Je bewerkt een kopie.</p>' : ""}
      <p class="description">${esc(reason || brief)}</p>
      <div class="bpDiffLabels"><span>Huidig</span><span>Voorstel</span></div>${rows}`,
      `${usage}<button class="flat" id="bpAgain">Prompt aanpassen</button>
       <button class="primary" id="bpApply">${icon("check")}Overnemen</button>`);
    $("#bpAgain").onclick = () => prompt(focus, brief);
    $("#bpApply").onclick = () => {
      const selected = [...dialog().querySelectorAll("input:checked")].map((item) => +item.value);
      if (!selected.length) return dialog().close();
      const { next, focus: target } = apply(selected, focus);
      if (next.scenes.some((row) => row.layout === "clean" && row.screen_mode !== "off")) {
        $("#bpChangeError").textContent = "Kies bij ‘Zonder tekst’ ook de wijziging die de schermtekst uitzet.";
        return;
      }
      dialog().close();
      write(next, target);
      undo = { before: original, focus, applied: JSON.stringify(read()) };
      $("#bpUndo").hidden = false;
      toast("Overgenomen in de editor. Je kunt nog terugdraaien.");
    };
  }
  return { mount, prompt, waiting, failed, review };
}
