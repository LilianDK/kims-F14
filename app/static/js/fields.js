// Formular des Factsheets, für "Neue KI-Anwendung" und die Detailseite
import { esc } from "./dom.js";
import { criteriaHtml } from "./criteria.js";
import { state } from "./state.js";

function control(f, value) {
  const common = `class="input" name="${esc(f.key)}" id="f-${esc(f.key)}" maxlength="${state.schema.limits[f.key]}"`;
  if (f.options) {
    return `<select class="input" name="${esc(f.key)}" id="f-${esc(f.key)}"><option value="">offen</option>
      ${f.options.map((o) => `<option value="${esc(o.id)}" ${o.id === value ? "selected" : ""}>${esc(o.label)}</option>`).join("")}</select>`;
  }
  if (f.long) return `<textarea ${common} rows="3" placeholder="offen">${esc(value)}</textarea>`;
  return `<input ${common} value="${esc(value)}" placeholder="offen" ${f.required ? "required" : ""}>`;
}

/** system fehlt bei einer neuen Anwendung */
export const fieldsHtml = (values = {}, system = null) => state.schema.fields.map((f) => `
  ${f.key === "eu_ai" ? criteriaHtml(f, values, system) : `<div class="field"><label for="f-${esc(f.key)}">${f.number ? `<span class="mono">${f.number}</span> ` : ""}${esc(f.label)}${f.required ? " (Pflicht)" : ""}</label>
    ${f.hint ? `<p class="hint">${esc(f.hint)}</p>` : ""}${control(f, values[f.key] ?? f.default)}</div>`}`).join("");

export const readFields = (form) => Object.fromEntries(new FormData(form));

/** Textfelder so hoch wie ihr Inhalt */
export function fitTextareas(root) {
  root.querySelectorAll("textarea").forEach((t) => { t.style.height = "auto"; t.style.height = `${t.scrollHeight + 2}px`; });
}
