// Risikokatalog: Übersicht in der Verwaltung und Prüfung auf der Detailseite
import { $, errorHtml, esc, moment } from "./dom.js";
import { api } from "./api.js";
import { edits, state } from "./state.js";

let system = null, dirty = false;

export const allRisks = () => state.schema.risks.catalog.flatMap((c) => c.risks);
export const affected = (id) => state.systems.filter((s) => s.risks?.applies.includes(id));
export const risksDirty = () => dirty;
export const discardRisks = () => { dirty = false; };

const categories = (group) => state.schema.risks.catalog.filter((c) => c.group === group.id);
const texts = (r) => `<p>${esc(r.text)}</p>`;

// ---------- Katalog in der Verwaltung ----------
export function openCatalog() {
  if (!$("k-group").options.length) $("k-group").innerHTML = '<option value="">Alle Risikogruppen</option>' + state.schema.risks.groups.map((g) => `<option value="${esc(g.id)}">${esc(g.title)}</option>`).join("");
  const done = state.systems.filter((s) => s.risks && s.risks.done === s.risks.total).length;
  $("k-state").textContent = `${done} von ${state.systems.length} KI-Anwendungen vollständig geprüft.`;
  $("k-table").querySelectorAll("tbody").forEach((body) => body.remove());
  const row = (r) => {
    return `<tr><td class="mono nowrap">${r.id}</td><td><strong lang="en">${esc(r.title)}</strong>${texts(r)}</td><td class="number"><strong>${affected(r.id).length}</strong></td></tr>`;
  };
  $("k-table").insertAdjacentHTML("beforeend", state.schema.risks.groups.filter((g) => !$("k-group").value || g.id === $("k-group").value).map((g) => {
    const list = categories(g);
    return `<tbody><tr class="group risk-group"><th colspan="3" scope="rowgroup"><span lang="en">${esc(g.title)}</span> <span class="sub">${list.reduce((n, c) => n + c.risks.length, 0) || "noch keine"} Risiken${g.source ? `, Quelle: ${g.source.url ? `<a href="${esc(g.source.url)}" target="_blank" rel="noopener">${esc(g.source.title)}</a>` : esc(g.source.title)}` : ""}</span></th></tr></tbody>
      ${list.map((c) => `<tbody><tr class="group"><th colspan="3" scope="rowgroup" lang="en">${esc(c.title)}</th></tr>${c.risks.map(row).join("")}</tbody>`).join("")}`;
  }).join(""));
}

// ---------- Prüfung auf der Detailseite ----------
function entry(r, check = { state: "", note: "" }) {
  const option = (value, label) => `<option value="${value}" ${value === check.state ? "selected" : ""}>${esc(label)}</option>`;
  return `<div class="indicator risk-entry"><label for="k-${r.id}"><span class="mono">${r.id}</span> <span lang="en">${esc(r.title)}</span></label>
    <select class="input" id="k-${r.id}" data-risk="${r.id}">${option("", "offen")}${Object.entries(state.schema.risks.states).map(([k, label]) => option(k, label)).join("")}</select>
    <div class="hint">${texts(r)}</div>
    <input class="input" data-risk-note="${r.id}" maxlength="2000" placeholder="Begründung oder Maßnahme" aria-label="Begründung zu ${r.id}" value="${esc(check.note)}"></div>`;
}

export function renderRisks(current) {
  system = current;
  const { user, at, entries } = current.risk_check, { applies, done, total } = current.risks;
  $("risk-state").textContent = user ? `${done} von ${total} geprüft, ${applies.length} treffen zu, zuletzt ${user}, ${moment(at)}` : "Noch nichts geprüft.";
  if (dirty) return;               // Eingaben nicht verlieren, wenn etwas anderes auf der Seite gespeichert wird
  const opened = [...$("risk-list").querySelectorAll("details[data-category][open]")].map((d) => d.dataset.category);
  const category = (c) => {
    const count = (test) => c.risks.filter((r) => test(entries[r.id]?.state)).length;
    return `<details data-category="${esc(c.title)}" ${opened.includes(c.title) ? "open" : ""}><summary><strong lang="en">${esc(c.title)}</strong>
      <span class="sub">${count(Boolean)} von ${c.risks.length} geprüft, ${count((s) => s === "ja")} zutreffend</span></summary>${c.risks.map((r) => entry(r, entries[r.id])).join("")}</details>`;
  };
  $("risk-list").innerHTML = state.schema.risks.groups.map((g) => `<h3 lang="en">${esc(g.title)}</h3>${categories(g).map(category).join("") || '<p class="hint">Noch keine Risiken in dieser Gruppe.</p>'}`).join("");
  if (!edits("area.risks")) $("risk-list").querySelectorAll("select, input").forEach((c) => { c.disabled = true; });
}

export function initRisks(accept) {
  $("k-group").addEventListener("input", openCatalog);
  $("risk-form").addEventListener("input", () => { dirty = true; });
  $("risk-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const list = $("risk-list");
    const checks = Object.fromEntries([...list.querySelectorAll("[data-risk]")].map((select) =>
      [select.dataset.risk, { state: select.value, note: list.querySelector(`[data-risk-note="${select.dataset.risk}"]`).value }]));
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
