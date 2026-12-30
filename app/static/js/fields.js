// Formular des Factsheets, für "Neue KI-Anwendung" und die Detailseite
import { esc } from "./dom.js";
import { criteriaHtml } from "./criteria.js";
import { shown, state } from "./state.js";

/** Nur lesen: Text statt Eingabefeld */
export const plain = (f, value) => `<div class="read ${value ? "" : "open"}">${esc(shown(f, value ?? "")) || "offen"}</div>`;

function control(f, value) {
  const common = `class="input" name="${esc(f.key)}" id="f-${esc(f.key)}" maxlength="${state.schema.limits[f.key]}"`;
  if (f.options) {
    return `<select class="input" name="${esc(f.key)}" id="f-${esc(f.key)}"><option value="">offen</option>
      ${f.options.map((o) => `<option value="${esc(o.id)}" ${o.id === value ? "selected" : ""}>${esc(o.label)}</option>`).join("")}</select>`;
  }
  if (f.long) return `<textarea ${common} rows="3" placeholder="offen">${esc(value)}</textarea>`;
  return `<input ${common} value="${esc(value)}" placeholder="offen" ${f.required ? "required" : ""}>`;
}

/** system fehlt bei einer neuen Anwendung, dann erscheinen nur Felder, die sich ausfüllen lassen */
export const fieldsHtml = (values = {}, system = null) => state.schema.fields.filter((f) => system || f.editable || f.key === "name" || f.key === "eu_ai").map((f) => {
  if (f.key === "eu_ai") return criteriaHtml(f, values, system);
  const edit = f.editable || !system, label = `${f.number ? `<span class="mono">${f.number}</span> ` : ""}${esc(f.label)}`;
  return `<div class="field">${edit ? `<label for="f-${esc(f.key)}">${label}${f.required ? " (Pflicht)" : ""}</label>` : `<span class="label-text">${label}</span>`}
    ${f.hint && edit ? `<p class="hint">${esc(f.hint)}</p>` : ""}${edit ? control(f, values[f.key] ?? f.default) : plain(f, values[f.key])}</div>`;
}).join("");

export const readFields = (form) => Object.fromEntries(new FormData(form));

/** Textfelder so hoch wie ihr Inhalt */
export function fitTextareas(root) {
  root.querySelectorAll("textarea").forEach((t) => { t.style.height = "auto"; t.style.height = `${t.scrollHeight + 2}px`; });
}
