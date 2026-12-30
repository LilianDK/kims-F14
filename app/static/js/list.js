// Listenansicht: alle KI-Anwendungen mit den Feldern des Factsheets als Spalten
import { plant } from "./blossom.js";
import { $, esc, moment, riskTag } from "./dom.js";
import { classified, fieldOf, missing, reads, resultLabel, resultOf, results, shown, state } from "./state.js";

const docsiLink = (s) => (s.values.docsi
  ? `<a href="${esc(s.values.docsi)}" target="_blank" rel="noopener">In docsi öffnen</a>` : '<span class="open">offen</span>');
const line = (text) => (text ? `<div class="line" title="${esc(text)}">${esc(text)}</div>` : '<span class="open">offen</span>');
const field = (key, label) => ({ needs: [`field.${key}`], label, cell: (s) => line(shown(fieldOf(key), s.values[key])) });

// Spalten nach dem Lebenszyklus geordnet. Was hier fehlt, steht im Factsheet und im Excel-Export. `needs` nennt die Rechte dafür
const column = (needs, label, cell, sort) => ({ needs, label, cell, sort });
const LIFECYCLE = [
  { title: "Konzeption", columns: [field("sourcing", "Herkunft"), field("domain", "Anwendungsbereich"), field("goal", "Ziel"),
    field("eu_ai", "KI-VO"), field("iso", "ISO 22989"),
    column(["field.exclusion"], "Bereichsausschluss", (s) => (s.values.eu_ai === "nein" && !s.values.exclusion ? "entfällt" : field("exclusion").cell(s))),
    column(["field.eu_ai", "field.exclusion", "field.risk"], "Risikostufe", (s) => riskTag(resultOf(s), resultLabel(s))), field("safety", "Sicherheitsbauteil")] },
  { title: "Umsetzung", columns: [field("version", "Version"), column(["field.docsi"], "docsi", docsiLink),
    column(["area.sbom"], "SBOM", (s) => (s.packages ? `${s.packages} Pakete` : `<span class="open">${esc(missing(s))}</span>`)), field("certification", "Zertifizierung")] },
  { title: "Betrieb", columns: [column([], "Status", (s) => `${s.reviewed ? "Geprüft" : "Entwurf"}${s.open.length ? `, ${s.open.length} offen` : ""}`),
    column([], "Zuletzt geändert", (s) => moment(s.changed_at), "changed")] },
];
let GROUPS = [];

let counting = "alle";
let sort = { key: "number", down: false };
const SORTS = { number: (s) => s.number, name: (s) => s.values.name, changed: (s) => s.changed_at };
const sortable = (key, label, attributes) => {
  const active = sort.key === key;
  return `<th ${attributes} ${active ? `aria-sort="${sort.down ? "descending" : "ascending"}"` : ""}><button type="button" class="sort" data-sort="${key}">${esc(label)}<span aria-hidden="true">${active ? (sort.down ? " ▼" : " ▲") : " ↕"}</span></button></th>`;
};

/** Einträge, die nach einer Zählweise mitzählen (Zählweisen: app/schema.py) */
const counted = ({ where }) => state.systems.filter((s) => Object.entries(where).every(([key, value]) => value.includes(s.values[key])));

function renderCountings() {
  $("countings").innerHTML = state.schema.countings.map((c) => `<button type="button" data-counting="${esc(c.id)}" aria-pressed="${c.id === counting}">
    <strong>${counted(c).length}</strong> ${esc(c.label)}</button>`).join("");
}

/** Anzahl je Risikostufe nach der gewählten Zählweise. Ein Klick filtert die Tabelle, ein zweiter hebt den Filter auf. */
function renderStats(systems) {
  $("stats").innerHTML = results().map(({ id, label }) => {
    const [name, note = ""] = label.replace(")", "").split(" (");
    const count = systems.filter((s) => resultOf(s) === id).length;
    return `<button type="button" class="stat stat-${esc(id)}" data-risk="${esc(id)}" aria-pressed="${$("filter-risk").value === id}">
      <span class="stat-name">${esc(name)}</span><strong>${count}</strong><span class="sub">${esc(note.replaceAll("-", "\u2011"))}</span></button>`;
  }).join("");
  plant($("stats"));
}

export function renderList() {
  const systems = counted(state.schema.countings.find((c) => c.id === counting)), left = state.systems.filter((s) => !systems.includes(s));
  if (classified()) { renderCountings(); renderStats(systems); }
  $("counting-note").textContent = left.length ? `Nicht mitgezählt: ${left.map((s) => s.values.name).join(", ")}` : "";
  const words = $("search").value.trim().toLowerCase(), risk = $("filter-risk").value, review = $("filter-review").value, sourcing = $("filter-sourcing").value;
  const rows = systems.filter((s) =>
    (!risk || resultOf(s) === risk) && (!sourcing || s.values.sourcing === sourcing) && (!review || (review === "geprueft") === s.reviewed)
    && (!words || [s.number, ...[...state.schema.fields, ...state.schema.criteria_fields].map((f) => shown(f, s.values[f.key]))].join(" ").toLowerCase().includes(words)));
  const value = SORTS[sort.key];
  rows.sort((a, b) => value(a).localeCompare(value(b), "de", { numeric: true, sensitivity: "base" }) * (sort.down ? -1 : 1));
  $("count").textContent = rows.length === state.systems.length ? rows.length : `${rows.length} von ${state.systems.length}`;
  $("head").innerHTML = `<tr class="groups">${sortable("number", "Nr.", 'class="nr" rowspan="2" scope="col"')}${sortable("name", "Name", 'class="name" rowspan="2" scope="col"')}
    ${GROUPS.map((g) => `<th class="group-start" colspan="${g.columns.length}" scope="colgroup"><span>${g.title}</span></th>`).join("")}</tr>
    <tr>${GROUPS.map((g) => g.columns.map((c, i) => { const at = `scope="col" class="${i ? "" : "group-start"}"`; return c.sort ? sortable(c.sort, c.label, at) : `<th ${at}>${esc(c.label)}</th>`; }).join("")).join("")}</tr>`;
  $("rows").innerHTML = rows.map((s) => `<tr data-id="${esc(s.id)}"><td class="nr">${esc(s.number)}</td><th scope="row" class="name"><a class="line" href="#${esc(s.id)}" title="${esc(s.values.name)}">${esc(s.values.name)}</a></th>
    ${GROUPS.map((g) => g.columns.map((c, i) => `<td class="nowrap ${i ? "" : "group-start"}">${c.cell(s)}</td>`).join("")).join("")}</tr>`).join("");
  $("table-wrap").hidden = !rows.length;
  $("empty").hidden = !!rows.length;
  $("empty").textContent = state.systems.length ? "Keine KI-Anwendung passt zu Suche und Filter." : "Noch keine KI-Anwendungen erfasst.";
}

export function initList() {
  GROUPS = LIFECYCLE.map((g) => ({ ...g, columns: g.columns.filter((c) => c.needs.every(reads)) })).filter((g) => g.columns.length);
  for (const id of ["stats", "countings", "filter-risk"]) $(id).hidden = !classified();
  $("filter-sourcing").hidden = !fieldOf("sourcing");
  $("filter-risk").innerHTML = '<option value="">Alle Risikostufen</option>'
    + results().map((o) => `<option value="${esc(o.id)}">${esc(o.label)}</option>`).join("");
  $("filter-sourcing").innerHTML = '<option value="">Jede Herkunft</option>' + (fieldOf("sourcing")?.options ?? []).map((o) => `<option value="${esc(o.id)}">${esc(o.label)}</option>`).join("");
  for (const id of ["search", "filter-risk", "filter-sourcing", "filter-review"]) $(id).addEventListener("input", renderList);
  $("countings").addEventListener("click", (e) => {
    const id = e.target.closest("[data-counting]")?.dataset.counting;
    if (!id) return;
    counting = id;
    renderList();
    $("countings").querySelector(`[data-counting="${id}"]`).focus();
  });
  $("head").addEventListener("click", (e) => {
    const key = e.target.closest("[data-sort]")?.dataset.sort;
    if (!key) return;
    sort = { key, down: sort.key === key ? !sort.down : key === "changed" };      // Datum zuerst mit dem Neuesten oben
    renderList();
    $("head").querySelector(`[data-sort="${key}"]`).focus();
  });
  $("stats").addEventListener("click", (e) => {
    const id = e.target.closest("[data-risk]")?.dataset.risk;
    if (!id) return;
    $("filter-risk").value = $("filter-risk").value === id ? "" : id;
    renderList();
    $("stats").querySelector(`[data-risk="${id}"]`).focus();
  });
  $("rows").addEventListener("click", (e) => {
    const row = e.target.closest("tr");
    if (row && !e.target.closest("a") && !getSelection().toString()) location.hash = row.dataset.id;
  });
}
