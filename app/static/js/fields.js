// Formular des Factsheets, für "Neue KI-Anwendung" und die Detailseite
import { esc } from "./dom.js";
import { resultHtml } from "./criteria.js";
import { empty, shown, state, testsOf } from "./state.js";

/** Nur lesen: Text statt Eingabefeld */
export const plain = (f, value) => `<div class="read ${value ? "" : "open"}">${esc(shown(f, value ?? "")) || empty(f)}</div>`;

/** Je Testart Stand, Datum und Ergebnis. Stillgelegte nur, wo sie eingetragen sind. */
function testRows(f, value) {
  const now = testsOf(value);
  return `<div data-tests="${esc(f.key)}" id="f-${esc(f.key)}" role="group" aria-label="${esc(f.label)}">${f.options.filter((o) => !o.retired || now[o.id]).map((o) => `<div class="test-row" data-test="${esc(o.id)}">
    <span><strong>${esc(o.label)}</strong><span class="sub">${esc(o.name)}</span>${now[o.id] ? `<span class="sub">${now[o.id].origin ? "über die Schnittstelle" : "von Hand"}</span>` : ""}</span>
    <select class="input" aria-label="${esc(o.label)}: Stand"><option value="">–</option>${Object.entries(state.schema.test_states).map(([k, label]) => `<option value="${k}" ${now[o.id]?.state === k ? "selected" : ""}>${esc(label)}</option>`).join("")}</select>
    <input class="input" type="date" max="9999-12-31" value="${esc(now[o.id]?.date)}" aria-label="${esc(o.label)}: zuletzt durchgeführt am">
    <textarea class="input" rows="2" maxlength="${state.schema.max_result}" placeholder="Ergebnis in zwei Sätzen" aria-label="${esc(o.label)}: Ergebnis">${esc(now[o.id]?.result)}</textarea></div>`).join("")}</div>`;
}

function checkboxes(f, value) {
  const now = (value ?? "").split(","), list = f.options.filter((o) => !o.retired || now.includes(o.id));
  return `<div class="checks" data-multi="${esc(f.key)}" role="group" aria-label="${esc(f.label)}">${list.map((o) => `<label><input type="checkbox" value="${esc(o.id)}" ${now.includes(o.id) ? "checked" : ""}> ${esc(o.label)}${o.name ? ` (${esc(o.name)})` : ""}</label>`).join("") || '<span class="open">Noch keine Werte angelegt.</span>'}</div>`;
}

/** id: Anfang der Kennung, damit zwei Formulare auf einer Seite nicht dieselben Kennungen haben */
export function control(f, value, id = "f") {
  if (f.type === "multi") return checkboxes(f, value);
  if (f.type === "tests") return testRows(f, value);
  const common = `class="input" name="${esc(f.key)}" id="${id}-${esc(f.key)}" maxlength="${state.schema.limits[f.key]}"`;
  if (f.options) {
    return `<select class="input" name="${esc(f.key)}" id="${id}-${esc(f.key)}"><option value="">${empty(f)}</option>
      ${f.options.filter((o) => !o.retired || o.id === value).map((o) => `<option value="${esc(o.id)}" ${o.id === value ? "selected" : ""}>${esc(o.label)}${f.own && o.name ? ` (${esc(o.name)})` : ""}</option>`).join("")}</select>`;
  }
  if (f.long) return `<textarea ${common} rows="3" placeholder="offen">${esc(value)}</textarea>`;
  if (f.type === "date") return `<input type="date" class="input auto" name="${esc(f.key)}" id="${id}-${esc(f.key)}" value="${esc(value)}" max="9999-12-31">`;
  return `<input ${common} ${f.type === "number" ? 'inputmode="decimal"' : ""} value="${esc(f.type === "number" ? shown(f, value) : value)}" placeholder="offen" ${f.required ? "required" : ""}>`;
}

/** system fehlt bei einer neuen Anwendung, dann erscheinen nur Felder, die sich ausfüllen lassen */
export const fieldsHtml = (values = {}, system = null) => state.schema.fields.filter((f) => system || f.editable || f.key === "name" || f.key === "eu_ai").map((f) => {
  if (f.key === "eu_ai") return resultHtml(f, values, system);
  const edit = f.editable || !system, label = `${f.number ? `<span class="mono">${f.number}</span> ` : ""}${esc(f.label)}`;
  return `<div class="field">${edit && !["multi", "tests"].includes(f.type) ? `<label for="f-${esc(f.key)}">${label}${f.required ? " (Pflicht)" : ""}</label>` : `<span class="label-text">${label}</span>`}
    ${f.hint && edit ? `<p class="hint">${esc(f.hint)}</p>` : ""}${edit ? control(f, values[f.key] ?? f.default) : plain(f, values[f.key])}</div>`;
}).join("");

export const readFields = (form) => ({ ...Object.fromEntries(new FormData(form)),
  ...Object.fromEntries([...form.querySelectorAll("[data-multi]")].map((list) => [list.dataset.multi, [...list.querySelectorAll(":checked")].map((c) => c.value).join(",")])), ...Object.fromEntries([...form.querySelectorAll("[data-tests]")].map((list) => [list.dataset.tests,
  JSON.stringify(Object.fromEntries([...list.children].map((row) => [row.dataset.test, { state: row.querySelector("select").value, date: row.querySelector("input").value, result: row.querySelector("textarea").value }])))])) });

/** Textfelder so hoch wie ihr Inhalt */
export function fitTextareas(root) {
  root.querySelectorAll("textarea").forEach((t) => { t.style.height = "auto"; t.style.height = `${t.scrollHeight + 2}px`; });
}
