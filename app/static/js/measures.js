// Maßnahmen einer KI-Anwendung: Liste auf der Detailseite und Dialog zum Anlegen und Ändern
import { $, errorHtml, esc, moment, option } from "./dom.js";
import { api } from "./api.js";
import { initPickers, picked, pickerHtml, setOptions } from "./picker.js";
import { requirementOptions } from "./standards.js";
import { edits, reads, state } from "./state.js";

let system = null, current = null, accept = () => {};

const german = (day) => day.split("-").reverse().join(".");
const today = () => { const d = new Date(); return new Date(d - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10); };
const late = (m) => m.due && m.due < today() && !["umgesetzt", "verworfen"].includes(m.state);
const line = (m) => [state.schema.measure_states[m.state], m.responsible || "ohne Verantwortliche", m.due ? `bis ${german(m.due)}` : "ohne Termin"].join(", ");

/** Maßnahmen gegen ein Risiko, kurz neben seiner Bewertung */
export const against = (riskId) => system.measures.filter((m) => m.risks.includes(riskId) && m.state !== "verworfen");
export const measureLines = (riskId) => against(riskId).map((m) => `<li><button type="button" class="link" data-measure="${esc(m.id)}">${esc(m.number)} ${esc(m.title)}</button> <span class="sub">${esc(line(m))}</span></li>`).join("");

export function renderMeasures(next) {
  system = next;
  $("me-list").innerHTML = system.measures.map((m) => `<div class="ds-entry"><div><button type="button" class="link" data-measure="${esc(m.id)}">${esc(m.number)} ${esc(m.title)}</button>
    <span class="sub">${esc(line(m))}${late(m) ? ' <span class="tag warn-tag">überfällig</span>' : ""}</span>
    <span class="sub">gegen ${esc(m.risks.join(", ") || "kein Risiko")}${m.requirements.length ? `, erfüllt ${esc(m.requirements.map((r) => requirementOptions().find((o) => o.ref === r)?.label ?? r).join(", "))}` : ""}</span></div></div>`).join("")
    || '<p class="hint">Noch keine Maßnahmen.</p>';
}

export function openMeasure(id, riskIds = []) {
  current = system.measures.find((m) => m.id === id) ?? null;
  const m = current ?? { title: "", description: "", responsible: "", due: "", state: "offen", risks: riskIds, requirements: [] }, may = edits("area.risks"), form = $("me-form");
  $("me-title").textContent = current ? `Maßnahme ${m.number}` : "Neue Maßnahme";
  for (const key of ["title", "description", "responsible", "due"]) form.elements[key].value = m[key];
  form.elements.state.innerHTML = Object.entries(state.schema.measure_states).map(([k, label]) => option(k, label, m.state)).join("");
  const titles = new Map(state.schema.risks.catalog.flatMap((c) => c.risks).map((r) => [r.id, r.title]));
  const offered = [...new Set([...system.risks.applies, ...m.risks])];
  $("me-risks").innerHTML = offered.map((i) => `<label class="check"><input type="checkbox" name="risk" value="${esc(i)}" ${m.risks.includes(i) ? "checked" : ""}> <span class="mono">${esc(i)}</span> ${esc(titles.get(i) ?? "")}</label>`).join("")
    || '<p class="hint">Noch kein Risiko als zutreffend gespeichert.</p>';
  $("me-standards").hidden = !reads("area.standards");
  if (reads("area.standards")) {
    const options = requirementOptions();
    setOptions("requirement-options", options);
    $("me-requirements").innerHTML = pickerHtml("requirement-options", "Vorgabe", "Nummer oder Titel tippen, zum Beispiel A.8.10", m.requirements.map((r) => ({ ref: r, label: options.find((o) => o.ref === r)?.label ?? r })), !may);
  }
  $("me-changed").textContent = current?.user ? `Zuletzt geändert von ${m.user}, ${moment(m.at)}` : "";
  $("me-remove").hidden = !current || !may;
  $("me-remove").textContent = "Löschen";
  $("me-save").hidden = !may;
  form.querySelectorAll(".input, input[type=checkbox]").forEach((c) => { c.disabled = !may; });
  $("me-msg").textContent = "";
  $("me-dialog").showModal();
}

export function initMeasures(done) {
  accept = done;
  const form = $("me-form");
  initPickers(form);
  const run = async (action) => {
    try { const saved = await action(); $("me-dialog").close(); accept(saved); } catch (err) { $("me-msg").innerHTML = errorHtml(err.message); }
  };
  $("me-add").addEventListener("click", () => openMeasure(""));
  $("me-list").addEventListener("click", (e) => { const id = e.target.closest("[data-measure]")?.dataset.measure; if (id) openMeasure(id); });
  $("me-dialog").addEventListener("click", (e) => { if (e.target.closest("[data-close]")) $("me-dialog").close(); });
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    const { title, description, responsible, due, state: stand } = Object.fromEntries(new FormData(form));
    run(() => api.saveMeasure(system, current, { title, description, responsible, due, state: stand, risks: new FormData(form).getAll("risk"), ...(reads("area.standards") ? { requirements: picked(form) } : {}) }));
  });
  $("me-remove").addEventListener("click", () => {
    if ($("me-remove").textContent === "Löschen") { $("me-remove").textContent = "Wirklich löschen"; return; }      // erst der zweite Klick löscht
    run(() => api.removeMeasure(system, current));
  });
}
