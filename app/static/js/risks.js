// Risikokatalog: Übersicht in der Verwaltung und Prüfung auf der Detailseite
import { $, errorHtml, esc, moment } from "./dom.js";
import { api } from "./api.js";
import { levelTag, renderMatrix, score } from "./matrix.js";
import { measureLines, openMeasure, renderMeasures } from "./measures.js";
import { initPickers, picked, pickerHtml, setOptions } from "./picker.js";
import { edits, state } from "./state.js";

let system = null, dirty = false;

export const allRisks = () => state.schema.risks.catalog.flatMap((c) => c.risks);
export const affected = (id) => state.systems.filter((s) => s.risks?.applies.includes(id));
export const risksDirty = () => dirty;
export const discardRisks = () => { dirty = false; };

const categories = (group) => state.schema.risks.catalog.filter((c) => c.group === group.id);
const texts = (r) => `<p>${esc(r.text)}</p>${r.source ? `<p class="hint">Quelle: ${esc(r.source)}</p>` : ""}`;
const RATING = ["likelihood", "impact", "likelihood_after", "impact_after"];

// ---------- Katalog in der Verwaltung ----------
export async function openCatalog() {
  const { log } = await api.risks();
  renderCatalog(log);
}

function renderCatalog(log) {
  if (!$("k-group").options.length) $("k-group").innerHTML = '<option value="">Alle Risikogruppen</option>' + state.schema.risks.groups.map((g) => `<option value="${esc(g.id)}">${esc(g.title)}</option>`).join("");
  const known = state.systems.filter((s) => s.risks), done = known.filter((s) => s.risks.done === s.risks.total).length;
  $("k-state").textContent = known.length ? `${done} von ${known.length} KI-Anwendungen vollständig geprüft.` : "";
  $("k-table").querySelectorAll("tbody").forEach((body) => body.remove());
  const row = (r) => `<tr><td class="mono nowrap">${r.id}</td><td><strong>${esc(r.title)}</strong>${r.retired ? ' <span class="tag">stillgelegt</span>' : ""}${texts(r)}
    ${r.revision ? `<button type="button" class="expand" data-edit-risk="${esc(r.id)}">Bearbeiten<span class="visually-hidden">: ${esc(r.title)}</span></button>` : ""}</td><td class="number"><strong>${affected(r.id).length}</strong></td></tr>`;
  $("k-table").insertAdjacentHTML("beforeend", state.schema.risks.groups.filter((g) => !$("k-group").value || g.id === $("k-group").value).map((g) => {
    const list = categories(g);
    return `<tbody><tr class="group risk-group"><th colspan="3" scope="rowgroup"><span lang="en">${esc(g.title)}</span> <span class="sub">${list.reduce((n, c) => n + c.risks.length, 0) || "noch keine"} Risiken${g.source ? `, Quelle: ${esc(g.source.title)}` : ""}</span></th></tr></tbody>
      ${list.map((c) => `<tbody><tr class="group"><th colspan="3" scope="rowgroup">${esc(c.title)}</th></tr>${c.risks.map(row).join("")}</tbody>`).join("")}`;
  }).join(""));
  state.schema.risks.starts.from.forEach((start, n) => { $(`k-from-${n}`).value = start; });
  if (log) $("k-log").innerHTML = log.map((l) => `<li>${esc(l.detail)}<span class="sub">${esc(l.user)}, ${moment(l.at)}</span></li>`).join("") || "<li>Noch keine Änderungen.</li>";
}

/** Nach einer Änderung am Katalog stimmen auch die Zählungen der Anwendungen nicht mehr */
async function changed(answer, message) {
  Object.assign(state.schema.risks, { catalog: answer.catalog, starts: answer.starts });
  state.systems = await api.systems();
  renderCatalog(answer.log);
  $("k-msg").textContent = message;
}

let current = null;
function openRisk(risk) {
  current = risk;
  $("ar-title").textContent = risk ? `${risk.id} bearbeiten` : "Neues Risiko (Additional Risks)";
  const category = risk && state.schema.risks.catalog.find((c) => c.risks.includes(risk)).title;
  for (const key of ["title", "text", "source"]) $("ar-form").elements[key].value = risk?.[key] ?? "";
  $("ar-form").elements.category.value = category ?? "";
  $("ar-categories").innerHTML = [...new Set(state.schema.risks.catalog.map((c) => c.title))].map((t) => `<option value="${esc(t)}"></option>`).join("");
  const used = risk && affected(risk.id).length;
  $("ar-retire").hidden = !risk;
  $("ar-retire").textContent = risk?.retired ? "Wieder aktivieren" : "Stilllegen";
  $("ar-remove").hidden = !risk || used > 0;
  $("ar-note").textContent = used ? `Bei ${used} KI-Anwendungen als zutreffend eingetragen. Löschen geht deshalb nicht. Stillgelegt erscheint es nur noch dort.` : "";
  $("ar-msg").textContent = "";
  $("ar-dialog").showModal();
}

async function saveRisk(retired) {
  const values = Object.fromEntries(new FormData($("ar-form")));
  try {
    const answer = await api.saveRisk({ ...current, ...values, retired });
    $("ar-dialog").close();
    await changed(answer, "Gespeichert.");
  } catch (err) { $("ar-msg").innerHTML = errorHtml(err.message); }
}

export function initCatalog() {
  $("k-group").addEventListener("input", () => renderCatalog());
  $("ar-add").addEventListener("click", () => openRisk(null));
  $("k-table").addEventListener("click", (e) => { const id = e.target.closest("[data-edit-risk]")?.dataset.editRisk; if (id) openRisk(allRisks().find((r) => r.id === id)); });
  $("ar-form").addEventListener("submit", (e) => { e.preventDefault(); saveRisk(current?.retired ?? false); });
  $("ar-retire").addEventListener("click", () => saveRisk(!current.retired));
  $("ar-remove").addEventListener("click", async () => {
    try { const answer = await api.removeRisk(current.id); $("ar-dialog").close(); await changed(answer, "Gelöscht."); } catch (err) { $("ar-msg").innerHTML = errorHtml(err.message); }
  });
  $("ar-dialog").addEventListener("click", (e) => { if (e.target.closest("[data-close]")) $("ar-dialog").close(); });
  $("k-levels").addEventListener("submit", async (e) => {
    e.preventDefault();
    try { await changed(await api.saveRiskLevels(state.schema.risks.starts.revision, [0, 1, 2].map((n) => Number($(`k-from-${n}`).value))), "Schwellen gespeichert, sie gelten überall sofort."); }
    catch (err) { $("k-msg").innerHTML = errorHtml(err.message); }
  });
}

// ---------- Prüfung auf der Detailseite ----------
const scale = (name, id, value, label, words) => `<label>${label}<select class="input" data-rate="${name}" aria-label="${label} zu ${id}"><option value="0">offen</option>${words.map((w, n) => `<option value="${n + 1}" ${value === n + 1 ? "selected" : ""}>${n + 1} ${esc(w)}</option>`).join("")}</select></label>`;
function entry(r, check = { state: "", note: "" }) {
  const option = (value, label) => `<option value="${value}" ${value === check.state ? "selected" : ""}>${esc(label)}</option>`, { likelihood, impact, states } = state.schema.risks;
  return `<div class="indicator risk-entry" data-entry="${r.id}"><label for="k-${r.id}"><span class="mono">${r.id}</span> ${esc(r.title)}${r.retired ? ' <span class="tag">stillgelegt</span>' : ""}</label>
    <select class="input" id="k-${r.id}" data-risk="${r.id}">${option("", "offen")}${Object.entries(states).map(([k, label]) => option(k, label)).join("")}</select>
    <div class="hint">${texts(r)}</div>
    <input class="input" data-risk-note="${r.id}" maxlength="2000" placeholder="Begründung" aria-label="Begründung zu ${r.id}" value="${esc(check.note)}">
    <div class="rating" ${check.state === "ja" ? "" : "hidden"}>
      <div>${scale("likelihood", r.id, check.likelihood, "Wahrscheinlichkeit", likelihood)}${scale("impact", r.id, check.impact, "Auswirkung", impact)}<span data-level="before"></span></div>
      <div class="linked"><span class="label-text">Ursache</span>${pickerHtml("cause-options", `Ursache zu ${r.id}`, "KI-Modell, Daten oder Paket tippen", (check.causes ?? []).map((ref) => ({ ref, label: system.risk_check.causes[ref] ?? ref })), !edits("area.risks"))}</div>
      <div class="linked"><span class="label-text">Maßnahmen</span><ul data-against="${r.id}"></ul>${edits("area.risks") ? `<button type="button" class="expand" data-new-measure="${r.id}">+ Maßnahme<span class="visually-hidden"> gegen ${r.id}</span></button>` : ""}</div>
      <div>${scale("likelihood_after", r.id, check.likelihood_after, "Wahrscheinlichkeit danach", likelihood)}${scale("impact_after", r.id, check.impact_after, "Auswirkung danach", impact)}<span data-level="after"></span></div>
    </div></div>`;
}

const readEntry = (el) => ({ state: el.querySelector("[data-risk]").value, note: el.querySelector("[data-risk-note]").value, causes: picked(el),
  ...Object.fromEntries(RATING.map((k) => [k, Number(el.querySelector(`[data-rate="${k}"]`).value)])) });

/** Stufen neben den Feldern und Matrix folgen den Eingaben, auch vor dem Speichern */
function refresh() {
  const items = [], known = new Map(allRisks().map((r) => [r.id, r]));
  for (const el of $("risk-list").querySelectorAll("[data-entry]")) {
    const check = readEntry(el);
    el.querySelector(".rating").hidden = check.state !== "ja";
    if (check.state !== "ja") continue;
    for (const when of ["before", "after"]) el.querySelector(`[data-level="${when}"]`).innerHTML = levelTag(score(check, when));
    items.push({ risk: known.get(el.dataset.entry), rating: check });
  }
  renderMatrix($("risk-matrix"), items);
}

let causesOf = "";
/** Modelle, Daten und Pakete dieser Anwendung als mögliche Ursachen */
async function loadCauses() {
  const key = `${system.id} ${system.sboms?.map((b) => b.id)} ${system.datasets.map((d) => d.id + d.revision)}`;
  if (!edits("area.risks") || key === causesOf) return;
  causesOf = key;
  try { setOptions("cause-options", await api.causes(system)); } catch (err) { causesOf = ""; $("risk-msg").innerHTML = errorHtml(err.message); }
}

export function renderRisks(current) {
  system = current;
  renderMeasures(current);
  loadCauses();
  const { user, at, entries } = current.risk_check, { applies, done, total } = current.risks;
  $("risk-state").textContent = user ? `${done} von ${total} geprüft, ${applies.length} treffen zu, zuletzt ${user}, ${moment(at)}` : "Noch nichts geprüft.";
  renderAgainst();
  if (dirty) return;               // Eingaben nicht verlieren, wenn etwas anderes auf der Seite gespeichert wird
  const opened = [...$("risk-list").querySelectorAll("details[data-category][open]")].map((d) => d.dataset.category);
  const category = (c) => {
    const count = (test) => c.risks.filter((r) => test(entries[r.id]?.state)).length;
    return `<details data-category="${esc(c.title)}" ${opened.includes(c.title) ? "open" : ""}><summary><strong>${esc(c.title)}</strong>
      <span class="sub">${count(Boolean)} von ${c.risks.length} geprüft, ${count((s) => s === "ja")} zutreffend</span></summary>${c.risks.map((r) => entry(r, entries[r.id])).join("")}</details>`;
  };
  const shown = (g) => categories(g).map((c) => ({ ...c, risks: c.risks.filter((r) => !r.retired || entries[r.id]) })).filter((c) => c.risks.length);     // stillgelegte nur, wo sie eingetragen sind
  $("risk-list").innerHTML = state.schema.risks.groups.map((g) => `<h3 lang="en">${esc(g.title)}</h3>${shown(g).map(category).join("") || '<p class="hint">Noch keine Risiken in dieser Gruppe.</p>'}`).join("");
  if (!edits("area.risks")) $("risk-list").querySelectorAll("select, input").forEach((c) => { c.disabled = true; });
  renderAgainst();
  refresh();
}

const renderAgainst = () => $("risk-list").querySelectorAll("[data-against]").forEach((el) => { el.innerHTML = measureLines(el.dataset.against) || '<li class="open">keine</li>'; });

export function initRisks(accept) {
  initPickers($("risk-form"));
  $("risk-list").addEventListener("click", (e) => {
    const id = e.target.closest("[data-measure]")?.dataset.measure, risk = e.target.closest("[data-new-measure]")?.dataset.newMeasure;
    if (id || risk) openMeasure(id ?? "", risk ? [risk] : []);
  });
  $("risk-form").addEventListener("input", () => { dirty = true; refresh(); });
  $("risk-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const checks = Object.fromEntries([...$("risk-list").querySelectorAll("[data-entry]")].map((el) => [el.dataset.entry, readEntry(el)]));
    $("risk-msg").textContent = "";
    try {
      const saved = await api.saveRisks(system, checks);
      dirty = false;
      accept(saved);
      $("risk-msg").textContent = "Gespeichert.";
    } catch (err) {
      $("risk-msg").innerHTML = errorHtml(err.message);
    }
  });
}
