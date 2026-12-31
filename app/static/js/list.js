// Listenansicht: alle KI-Anwendungen mit den Feldern des Factsheets als Spalten
import { plant } from "./blossom.js";
import { $, esc, moment, riskTag } from "./dom.js";
import { classified, empty, fieldOf, missing, reads, resultLabel, resultOf, results, shown, some, state, testsOf } from "./state.js";
import { tr, word } from "./lang.js";

const docsiLink = (s) => (s.values.docsi
  ? `<a href="${esc(s.values.docsi)}" target="_blank" rel="noopener">${tr("In docsi öffnen", "Open in docsi")}</a>` : tr('<span class="open">offen</span>', '<span class="open">open</span>'));
const line = (text, none = tr("offen", "open")) => (text ? `<div class="line" title="${esc(text)}">${esc(text)}</div>` : `<span class="open">${esc(none)}</span>`);
const optionName = (f, value) => f.options?.find((o) => o.id === value)?.name;

/** Zelle eines Feldes. Das Flag steht als Zeichen und als Wort da, nie nur als Farbe. */
function cell(f, s) {
  const value = s.values[f.key], text = shown(f, value), name = optionName(f, value);
  if (f.type === "flag" && value === "ja") return tr('<span class="flagged"><span aria-hidden="true">⚑</span> Ja</span>', '<span class="flagged"><span aria-hidden="true">⚑</span> Yes</span>');
  if (f.type === "tests" && text) {
    const all = Object.values(testsOf(value)).filter((t) => t.state !== "entfaellt"), count = (wanted) => all.filter((t) => t.state === wanted).length, failed = count("nicht");
    if (!all.length) return `<span title="${esc(text)}">${tr("nicht relevant", "not relevant")}</span>`;
    return `<span title="${esc(text)}">${tr(`${count("bestanden")} von ${all.length} bestanden`, `${count("bestanden")} of ${all.length} passed`)}${failed ? `, <strong>${tr(`${failed} nicht`, `${failed} not`)}</strong>` : ""}</span>`;
  }
  return name ? `<div class="line" title="${esc(name)}">${esc(text)}</div>` : line(text, empty(f));
}

// Spalten kommen aus dem Datenmodell (app/schema.py und Verwaltung). Hier stehen nur Sonderfälle und Spalten, die keine Felder sind.
const SPECIAL = {
  exclusion: { cell: (s, f) => (s.values.eu_ai === "nein" && !s.values.exclusion ? tr("entfällt", "not applicable") : cell(f, s)) },
  risk: { needs: ["field.eu_ai", "field.exclusion", "field.risk"], cell: (s) => riskTag(resultOf(s), resultLabel(s)) },
  docsi: { cell: docsiLink },
};
const SBOM = { needs: ["area.sbom"], label: "SBOM", cell: (s) => (s.packages ? tr(`${s.packages} Pakete`, `${s.packages} packages`) : `<span class="open">${esc(missing(s))}</span>`) };
const RECORD = { title: tr("Eintrag", "Entry"), columns: [
  { needs: [], label: "Factsheet", cell: (s) => `${s.reviewed ? tr("Geprüft", "Reviewed") : tr("Entwurf", "Draft")}${s.open.length ? tr(`, ${s.open.length} offen`, `, ${s.open.length} open`) : ""}` },
  { needs: [], label: tr("Zuletzt geändert", "Last changed"), cell: (s) => moment(s.changed_at), sort: "changed" }] };
const column = (f) => ({ needs: SPECIAL[f.key]?.needs ?? [], label: f.short, sort: f.own ? `field.${f.key}` : "", cell: (s) => (SPECIAL[f.key]?.cell ?? ((x, y) => cell(y, x)))(s, f) });
const groups = () => [...state.schema.groups.map((title) => {
  const fields = state.schema.fields.filter((f) => f.column && f.group === title);
  return { title, columns: [...fields.filter((f) => !f.own).map(column), ...(title === "Entwicklung" ? [SBOM] : []), ...fields.filter((f) => f.own).map(column)] };
}), RECORD];
let GROUPS = [];

const OPEN = "(offen)";       // Wert des Filters für leere Felder
let counting = "alle";
let sort = { key: "number", down: false };
const sortValue = (key) => SORTS[key] ?? ((s) => { const f = fieldOf(key.slice(6)); return f && (["date", "number"].includes(f.type) ? s.values[f.key] : shown(f, s.values[f.key])); });
const SORTS = { number: (s) => s.number, name: (s) => s.values.name, changed: (s) => s.changed_at };
const sortable = (key, label, attributes) => {
  const active = sort.key === key;
  return `<th ${attributes} ${active ? `aria-sort="${sort.down ? "descending" : "ascending"}"` : ""}><button type="button" class="sort" data-sort="${key}">${esc(label)}<span aria-hidden="true">${active ? (sort.down ? " ▼" : " ▲") : " ↕"}</span></button></th>`;
};

/** Einträge, die nach einer Zählweise mitzählen (Zählweisen: app/schema.py) */
const PAGE = 100;            // so viele Zeilen auf einmal, tausende auf einer Seite bremsen den Browser
let page = 0, waiting = 0, texts = new WeakMap();      // texts: durchsuchbarer Text je Eintrag, ein geänderter Eintrag ist ein neues Objekt
const textOf = (s) => {
  if (!texts.has(s)) texts.set(s, [s.number, ...[...state.schema.fields, ...state.schema.criteria_fields].map((f) => shown(f, s.values[f.key]))].join(" ").toLowerCase());
  return texts.get(s);
};
const order = new Intl.Collator("de", { numeric: true, sensitivity: "base" });
const counted = ({ where }) => state.systems.filter((s) => Object.entries(where).every(([key, value]) => value.includes(s.values[key])));

function renderCountings() {
  $("countings").innerHTML = state.schema.countings.map((c) => `<button type="button" data-counting="${esc(c.id)}" aria-pressed="${c.id === counting}">
    <strong>${counted(c).length}</strong> ${esc(word(c.label))}</button>`).join("");
}

/** Anzahl je Risikostufe nach der gewählten Zählweise. Ein Klick filtert die Tabelle, ein zweiter hebt den Filter auf. */
function renderStats(systems) {
  $("stats").innerHTML = results().map(({ id, label }) => {
    const [name, note = ""] = label.replace(/\)$/, "").split(/ \((.*)/s);
    const count = systems.filter((s) => resultOf(s) === id).length;
    return `<button type="button" class="stat stat-${esc(id)}" data-risk="${esc(id)}" aria-pressed="${$("filter-risk").value === id}">
      <span class="stat-name">${esc(name)}</span><strong>${count}</strong><span class="sub">${esc(note.replaceAll("-", "\u2011"))}</span></button>`;
  }).join("");
  plant($("stats"));
}

export function renderList() {
  const systems = counted(state.schema.countings.find((c) => c.id === counting)), inside = new Set(systems), left = state.systems.filter((s) => !inside.has(s));
  if (classified()) { renderCountings(); renderStats(systems); }
  $("counting-note").textContent = left.length ? `${tr("Nicht mitgezählt:", "Not counted:")} ${some(left, (s) => s.values.name, 20)}` : "";
  const words = $("search").value.trim().toLowerCase(), risk = $("filter-risk").value, review = $("filter-review").value, sourcing = $("filter-sourcing").value;
  const own = [...$("filter-own").querySelectorAll("select")].filter((x) => x.value).map((x) => [x.dataset.field, x.value]);
  const rows = systems.filter((s) =>
    (!risk || resultOf(s) === risk) && (!sourcing || s.values.sourcing === sourcing) && (!review || (review === "geprueft") === s.reviewed)
    && own.every(([key, wanted]) => (s.values[key] || OPEN).split(",").includes(wanted))
    && (!words || textOf(s).includes(words)));
  const by = sortValue(sort.key), values = new Map(rows.map((s) => [s, by(s) ?? ""])), value = (s) => values.get(s);
  rows.sort((a, b) => !value(a) - !value(b) || order.compare(value(a), value(b)) * (sort.down ? -1 : 1));      // Leeres immer unten
  const pages = Math.max(1, Math.ceil(rows.length / PAGE));
  page = Math.min(page, pages - 1);
  $("pages").hidden = pages === 1;
  $("page-now").textContent = tr(`Zeile ${page * PAGE + 1} bis ${Math.min(rows.length, (page + 1) * PAGE)}, Seite ${page + 1} von ${pages}`, `Rows ${page * PAGE + 1} to ${Math.min(rows.length, (page + 1) * PAGE)}, page ${page + 1} of ${pages}`);
  for (const [id, off] of [["page-first", !page], ["page-back", !page], ["page-next", page === pages - 1], ["page-last", page === pages - 1]]) { $(id).setAttribute("aria-disabled", off); $(id).dataset.to = { "page-first": 0, "page-back": page - 1, "page-next": page + 1, "page-last": pages - 1 }[id]; }
  $("count").textContent = rows.length === state.systems.length ? rows.length : tr(`${rows.length} von ${state.systems.length}`, `${rows.length} of ${state.systems.length}`);
  $("head").innerHTML = `<tr class="groups">${sortable("number", tr("Nr.", "No."), 'class="nr" rowspan="2" scope="col"')}${sortable("name", "Name", 'class="name" rowspan="2" scope="col"')}
    ${GROUPS.map((g) => `<th class="group-start" colspan="${g.columns.length}" scope="colgroup"><span>${g.title}</span></th>`).join("")}</tr>
    <tr>${GROUPS.map((g) => g.columns.map((c, i) => { const at = `scope="col" class="${i ? "" : "group-start"}"`; return c.sort ? sortable(c.sort, c.label, at) : `<th ${at}>${esc(word(c.label))}</th>`; }).join("")).join("")}</tr>`;
  $("rows").innerHTML = rows.slice(page * PAGE, (page + 1) * PAGE).map((s) => `<tr data-id="${esc(s.id)}"><td class="nr">${esc(s.number)}</td><th scope="row" class="name"><a class="line" href="#${esc(s.id)}" title="${esc(s.values.name)}">${esc(s.values.name)}</a></th>
    ${GROUPS.map((g) => g.columns.map((c, i) => `<td class="nowrap ${i ? "" : "group-start"}">${c.cell(s)}</td>`).join("")).join("")}</tr>`).join("");
  $("table-wrap").hidden = !rows.length;
  $("empty").hidden = !!rows.length;
  $("empty").textContent = state.systems.length ? tr("Keine KI-Anwendung passt zu Suche und Filter.", "No AI application matches search and filters.") : tr("Noch keine KI-Anwendungen erfasst.", "No AI applications recorded yet.");
}

/** Spalten und Filter nach dem Datenmodell und den Rechten aufbauen, auch nach einer Änderung in der Verwaltung */
export function setupList() {
  texts = new WeakMap();
  GROUPS = groups().map((g) => ({ ...g, columns: g.columns.filter((c) => c.needs.every(reads)) })).filter((g) => g.columns.length);
  for (const id of ["stats", "countings", "filter-risk"]) $(id).hidden = !classified();
  $("filter-sourcing").hidden = !fieldOf("sourcing");
  $("filter-risk").innerHTML = tr('<option value="">Alle Risikostufen</option>', '<option value="">All risk levels</option>')
    + results().map((o) => `<option value="${esc(o.id)}">${esc(word(o.label))}</option>`).join("");
  $("filter-sourcing").innerHTML = tr('<option value="">Jede Herkunft</option>', '<option value="">Any origin</option>') + (fieldOf("sourcing")?.options ?? []).map((o) => `<option value="${esc(o.id)}">${esc(word(o.label))}</option>`).join("");
  $("filter-own").innerHTML = state.schema.fields.filter((f) => f.filter && f.options?.length).map((f) => `<select class="input" data-field="${esc(f.key)}" aria-label="${tr(`Nach ${esc(word(f.label))} filtern`, `Filter by ${esc(word(f.label))}`)}"><option value="">${tr(`${esc(word(f.label))}: alle`, `${esc(word(f.label))}: all`)}</option>
    ${f.options.map((o) => `<option value="${esc(o.id)}">${esc(word(o.label))}</option>`).join("")}<option value="${OPEN}">${tr("offen", "open")}</option></select>`).join("");
}

export function initList() {
  setupList();
  const again = () => { page = 0; renderList(); };
  for (const id of ["filter-risk", "filter-sourcing", "filter-review", "filter-own"]) $(id).addEventListener("input", again);
  $("search").addEventListener("input", () => { clearTimeout(waiting); if (state.systems.length > PAGE) waiting = setTimeout(again, 200); else again(); });      // bei vielen Einträgen erst, wenn das Wort fertig ist
  $("pages").addEventListener("click", (e) => {
    const button = e.target.closest("[data-to]");
    if (!button || button.getAttribute("aria-disabled") === "true") return;       // bleibt fokussierbar, sonst springt der Fokus auf der letzten Seite weg
    page = Number(button.dataset.to);
    renderList();
    $("table-wrap").scrollTop = 0;
    $("table-wrap").scrollIntoView({ block: "nearest" });
  });
  $("countings").addEventListener("click", (e) => {
    const id = e.target.closest("[data-counting]")?.dataset.counting;
    if (!id) return;
    counting = id;
    again();
    $("countings").querySelector(`[data-counting="${id}"]`).focus();
  });
  $("head").addEventListener("click", (e) => {
    const key = e.target.closest("[data-sort]")?.dataset.sort;
    if (!key) return;
    sort = { key, down: sort.key === key ? !sort.down : key === "changed" };      // Datum zuerst mit dem Neuesten oben
    again();
    $("head").querySelector(`[data-sort="${key}"]`).focus();
  });
  $("stats").addEventListener("click", (e) => {
    const id = e.target.closest("[data-risk]")?.dataset.risk;
    if (!id) return;
    $("filter-risk").value = $("filter-risk").value === id ? "" : id;
    again();
    $("stats").querySelector(`[data-risk="${id}"]`).focus();
  });
  $("rows").addEventListener("click", (e) => {
    const row = e.target.closest("tr");
    if (row && !e.target.closest("a") && !getSelection().toString()) location.hash = row.dataset.id;
  });
}
