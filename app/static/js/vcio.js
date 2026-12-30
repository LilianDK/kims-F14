// Bewertung nach VDE SPEC 90012 auf der Detailseite: 53 Indikatoren, gruppiert nach Werten
import { $, errorHtml, esc, moment } from "./dom.js";
import { api } from "./api.js";
import { edits, state } from "./state.js";

const LEVELS = "ABCDEFG";
let system = null, dirty = false;

/** Marke für eine Stufe. "" = nicht vollständig bewertet, "-" = entfällt */
export const levelTag = (level) => (level === "-" ? '<span class="open">entfällt</span>'
  : level ? `<span class="level level-${level}">${level}</span>` : '<span class="open">nicht bewertet</span>');

export const assessmentDirty = () => dirty;
export const discardAssessment = () => { dirty = false; };

function indicator(i, rating = { level: "", note: "" }) {
  const option = (value, label) => `<option value="${value}" ${value === rating.level ? "selected" : ""}>${label}</option>`;
  return `<div class="indicator"><label for="v-${i.id}"><span class="mono">${i.id}</span> ${esc(i.title)}</label>
    <select class="input" id="v-${i.id}" data-level="${i.id}">${option("", "offen")}${[...LEVELS].map((l) => option(l, l)).join("")}${i.skip ? option("-", "entfällt") : ""}</select>
    <input class="input" data-note="${i.id}" maxlength="2000" placeholder="Nachweis oder Begründung" aria-label="Nachweis zu ${i.id}" value="${esc(rating.note)}">
    ${i.skip ? `<p class="hint">${esc(i.skip)}</p>` : ""}</div>`;
}

export function renderAssessment(current, force = false) {
  system = current;
  const { user, at } = current.assessment;
  $("vcio-state").textContent = user ? `${current.vcio.done} von ${current.vcio.total} Indikatoren bearbeitet, zuletzt ${user}, ${moment(at)}` : "Noch nichts bewertet.";
  if (dirty && !force) return;      // Eingaben nicht verlieren, wenn etwas anderes auf der Seite gespeichert wird
  const opened = [...$("vcio").querySelectorAll("details[open]")].map((d) => d.dataset.value);
  $("vcio").innerHTML = state.schema.vcio.model.map((v) => {
    const result = current.vcio.values[v.id];
    return `<details data-value="${v.id}" ${opened.includes(v.id) ? "open" : ""}><summary><strong>${esc(v.title)}</strong> ${levelTag(result.level)} <span class="sub">${result.done} von ${result.total}</span></summary>
      ${v.criteria.map((c) => `<h3><span class="mono">${c.id}</span> ${esc(c.title)} ${levelTag(current.vcio.criteria[c.id].level)}</h3>
        ${c.indicators.map((i) => indicator(i, current.assessment.entries[i.id])).join("")}`).join("")}</details>`;
  }).join("");
  dirty = false;
  if (!edits("area.vcio")) $("vcio").querySelectorAll("select, input").forEach((c) => { c.disabled = true; });
}

export function initAssessment(accept) {
  const { title, url } = state.schema.vcio.source;
  $("vcio-source").textContent = title;
  $("vcio-source").href = url;
  $("vcio-form").addEventListener("input", () => { dirty = true; });
  $("vcio-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const ratings = Object.fromEntries([...$("vcio").querySelectorAll("[data-level]")].map((select) =>
      [select.dataset.level, { level: select.value, note: $("vcio").querySelector(`[data-note="${select.dataset.level}"]`).value }]));
    $("vcio-msg").textContent = "";
    try {
      const saved = await api.assess(system, ratings);
      dirty = false;
      accept(saved);
      $("vcio-msg").textContent = "Gespeichert.";
    } catch (err) {
      $("vcio-msg").innerHTML = errorHtml(err.message);
    }
  });
}
