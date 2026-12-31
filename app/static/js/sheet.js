// Aufbau des Factsheets: Abschnitte zum Aufklappen, einer offen. Gelesen wird Text, Eingabefelder erscheinen erst beim Bearbeiten
import { esc } from "./dom.js";
import { assistHtml, originHtml } from "./assist.js";
import { resultHtml } from "./criteria.js";
import { control, fitTextareas, plain } from "./fields.js";
import { fieldOf, shown, state } from "./state.js";
import { aboutHtml } from "./twolang.js";
import { tr, word } from "./lang.js";

const isReason = (key) => key.endsWith("_reason");
const wordsOf = (text) => (text ?? "").trim().split(/\s+/).filter(Boolean).length;
const wordText = (n, most) => tr(`${n} von höchstens ${most} Wörtern${n > most ? tr(", bitte kürzen", ", please shorten") : ""}`, `${n} of at most ${most} words${n > most ? tr(", bitte kürzen", ", please shorten") : ""}`);

/** Eine Angabe zum Lesen. Die Begründung hängt eingeklappt an ihrem Ergebnis. */
function factHtml(keys, system) {
  const { values } = system;
  const part = (key) => {
    const f = fieldOf(key), text = values[key];
    if (key === "eu_ai") return `<dt>${esc(word(f.label))}</dt><dd>${resultHtml(values)}</dd>`;
    const reason = !isReason(key) && keys.includes(`${key}_reason`) ? `${key}_reason` : "";
    const lines = f.type === "tests" && text ? `<ul class="plain-lines">${shown(f, text).split("; ").map((t) => `<li>${esc(t)}</li>`).join("")}</ul>` : plain(f, text);
    return `<dt>${esc(word(f.label))}</dt><dd>${lines}
      ${reason ? (values[reason] ? `<details class="folded"><summary>${tr("Begründung", "Reason")}</summary><p class="read">${esc(values[reason])}</p>${aboutHtml(values[reason])}</details>` : tr('<span class="sub">Begründung offen</span>', '<span class="sub">Reason open</span>')) : ""}
      ${f.words && wordsOf(text) > f.words ? `<span class="sub warn-text">${wordText(wordsOf(text), f.words)}</span>` : ""}${originHtml(key, system)}</dd>`;
  };
  return keys.filter((k) => !(isReason(k) && keys.includes(k.replace("_reason", "")))).map((k, i) => `<div class="fact ${i ? "" : "first"}">${part(k)}</div>`).join("");       // first: hier beginnt eine neue Angabe
}

/** Ein Feld zum Bearbeiten, ohne Schreibrecht als Text */
function fieldHtml(key, values, system) {
  const f = fieldOf(key), edit = f.editable || (!system && f.required);
  if (key === "eu_ai") return `<div class="field"><span class="label-text">${esc(word(f.label))}</span><p class="hint">${system ? esc(f.hint) : tr("Ergibt sich nach dem Anlegen aus der Prüfung in Kapitel A1.", "Follows from the check in chapter A1 after creation.")}</p>${system ? resultHtml(values) : ""}</div>`;
  const label = esc(word(f.label)), value = values[key] ?? f.default, note = f.words && edit ? `w-${key}` : "";
  return `<div class="field">${edit && !["multi", "tests"].includes(f.type) ? `<label for="f-${esc(key)}">${label}${f.required ? tr(" (Pflicht)", " (required)") : ""}</label>` : `<span class="label-text">${label}</span>`}
    ${f.hint && edit ? `<p class="hint">${esc(f.hint)}</p>` : ""}${edit ? control(f, value) : plain(f, value)}
    ${note ? `<p class="sub words ${wordsOf(value) > f.words ? "warn-text" : ""}" id="${note}" data-words="${esc(key)}">${wordText(wordsOf(value), f.words)}</p>` : ""}${system && edit && key !== "risk" ? assistHtml(key === "risk_reason" ? fieldOf("risk") ?? f : f, system) : ""}</div>`;       // ein Vorschlag füllt Stufe und Begründung, deshalb steht die Hilfe darunter
}

/** Wie viele Angaben ausgefüllt sind. Was leer bleiben darf, zählt nur, wenn etwas drinsteht. */
function progress(section, system) {
  const counted = section.items.filter((keys) => keys.some((k) => system.open.includes(k) || system.values[k]));
  const done = counted.filter((keys) => !keys.some((k) => system.open.includes(k))).length;
  const unsure = section.items.flat().filter((k) => system.ai[k]?.origin === "ki").length;
  return `${tr(`${done} von ${counted.length} ausgefüllt${unsure ? tr(`, ${unsure} ${unsure === 1 ? tr("KI-Text", "AI text") : tr("KI-Texte", "AI texts")} nicht bestätigt`, `, ${unsure} ${unsure === 1 ? tr("KI-Text", "AI text") : tr("KI-Texte", "AI texts")} not confirmed`) : ""}`, `${done} of ${counted.length} filled in${unsure ? tr(`, ${unsure} ${unsure === 1 ? tr("KI-Text", "AI text") : tr("KI-Texte", "AI texts")} nicht bestätigt`, `, ${unsure} ${unsure === 1 ? tr("KI-Text", "AI text") : tr("KI-Texte", "AI texts")} not confirmed`) : ""}`)}`;
}

const fold = (group, section, open, note, body) => `<details class="section" name="${group}" data-section="${section.id}" ${open ? "open" : ""}>
  <summary><span class="section-title">${esc(word(section.title))}</span> <span class="sub">${esc(note)}</span></summary><div class="section-body">${body}</div></details>`;

/** editing: Abschnitt im Bearbeiten, open: aufgeklappter Abschnitt */
export function sheetHtml(system, editing, open) {
  const sections = state.schema.sections, first = sections.some((s) => s.id === open) ? open : sections[0]?.id;
  return sections.map((s) => {
    const mayEdit = s.items.flat().some((k) => fieldOf(k).editable);
    const body = s.id === editing
      ? `${s.items.flat().map((k) => fieldHtml(k, system.values, system)).join("")}<div class="panel-foot"><span class="spacer"></span><button type="button" class="ghost" data-cancel-edit>${tr("Abbrechen", "Cancel")}</button><button type="submit" class="primary">${tr("Speichern", "Save")}</button></div>`
      : `<dl class="facts">${s.items.map((keys) => factHtml(keys, system)).join("")}</dl>${mayEdit ? `<button type="button" class="secondary" data-edit-section="${s.id}" aria-label="${tr(`${esc(word(s.title))} bearbeiten`, `Edit ${esc(word(s.title))}`)}">${tr("Bearbeiten", "Edit")}</button>` : ""}`;
    return fold("factsheet", s, s.id === first, progress(s, system), body);
  }).join("");
}

/** Neue Anwendung: dieselben Abschnitte, gleich zum Ausfüllen */
export const newSheetHtml = () => state.schema.sections.map((s) => ({ ...s, items: s.items.map((keys) => keys.filter((k) => fieldOf(k).editable || fieldOf(k).required || k === "eu_ai")).filter((keys) => keys.length) }))
  .filter((s) => s.items.length).map((s, i) => fold("new-factsheet", s, !i, i ? tr("kann später folgen", "can follow later") : "", s.items.flat().map((k) => fieldHtml(k, {}, null)).join(""))).join("");

export function initSections(root) {
  // Ein Pflichtfeld in einem geschlossenen Abschnitt kann der Browser sonst nicht zeigen
  root.addEventListener("invalid", (e) => { const box = e.target.closest("details.section"); if (box) box.open = true; }, true);
  root.addEventListener("toggle", (e) => { if (e.target.open) fitTextareas(e.target); }, true);       // geschlossen ist die Höhe 0
  root.addEventListener("input", (e) => {
    const note = e.target.name && root.querySelector(`[data-words="${e.target.name}"]`);
    if (!note) return;
    const n = wordsOf(e.target.value), most = fieldOf(e.target.name).words;
    note.textContent = wordText(n, most);
    note.classList.toggle("warn-text", n > most);
  });
}
