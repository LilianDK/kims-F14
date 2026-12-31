// Prüfung nach Art. 3 Nr. 1 KI-Verordnung in Kapitel A1: je Tatbestand eine Zeile mit Ergebnis, Begründung und Herkunft
import { $, errorHtml, esc, moment } from "./dom.js";
import { api } from "./api.js";
import { edits, shown, state } from "./state.js";

const LABELS = { ja: "Ja", nein: "Nein" };
const INPUTS = ["domain", "goal", "capability"];      // Zweckfelder

export function flag(origin) {
  if (!origin) return "";
  const who = origin.at ? `${origin.user}, ${moment(origin.at)}` : "";      // Namen nur mit Recht auf den Verlauf
  return `<div class="origin">${origin.origin === "ki"
    ? `<span class="flag flag-ai">KI-generiert</span> <span class="sub">${esc([origin.model, who].filter(Boolean).join(", "))}</span>`
    : `<span class="flag flag-human">Human Control</span> <span class="sub">${esc(who)}</span>`}
    ${origin.stale ? '<span class="sub stale">Die Zweckfelder wurden danach geändert, der Text kann veraltet sein.</span>' : ""}</div>`;
}

const fieldFor = (key) => state.schema.criteria_fields.find((f) => f.key === key);     // fehlt ohne Leserecht
const editable = (id) => !!fieldFor(id)?.editable && !!fieldFor(`${id}_reason`)?.editable;

/** Eine Zeile der Tabelle: links der Tatbestand mit Erklärung, rechts die Zelle zum Ausfüllen */
function row(c, n, values, system) {
  const id = c.id, origin = system.criteria.origins[id], result = fieldFor(id), reason = fieldFor(`${id}_reason`);
  if (!result && !reason) return "";
  const why = blocked(values), text = values[`${id}_reason`] ?? "";
  return `<tr><th scope="row"><details class="explain"><summary><span>${n}. ${esc(c.title)}</span><span class="info-icon" aria-hidden="true">i</span><span class="visually-hidden">, Erklärung anzeigen</span></summary>
      <p>${esc(c.explain)}</p><p class="sub">Wortlaut: „${esc(c.wording)}“</p></details>${c.required ? "" : '<span class="sub">kein Pflichtmerkmal</span>'}</th>
    <td><div class="cell-head">${!result ? "" : result.editable ? `<select class="input auto" name="${id}" aria-label="Ergebnis ${esc(c.title)}"><option value="">offen</option>
      ${result.options.map((o) => `<option value="${o.id}" ${o.id === values[id] ? "selected" : ""}>${esc(o.label)}</option>`).join("")}</select>` : `<strong>${esc(shown(result, values[id]) || "offen")}</strong>`}
      ${editable(id) && edits("action.generate") ? `<button type="button" class="secondary" data-generate="${id}" ${why ? `disabled title="${esc(why)}"` : ""} aria-label="${esc(c.title)}: ${text ? "neu mit KI generieren" : "mit KI generieren"}">${text ? "Neu mit KI" : "Mit KI generieren"}</button>` : ""}</div>
      ${!reason ? "" : reason.editable ? `<textarea class="input" name="${id}_reason" rows="3" maxlength="${state.schema.limits[`${id}_reason`]}" placeholder="offen" aria-label="Begründung ${esc(c.title)}">${esc(text)}</textarea>`
    : `<p class="read">${esc(text) || "offen"}</p>`}
      <div class="cell-foot">${flag(origin)}${origin?.origin === "ki" && editable(id) && edits("action.confirm") ? `<button type="button" class="ghost" data-confirm="${id}" aria-label="${esc(c.title)}: bestätigen">Bestätigen</button>` : ""}</div></td></tr>`;
}

/** Warum die KI gerade nichts erzeugen kann */
const blocked = (values) => (!state.schema.ai ? "Es ist noch kein Sprachmodell eingerichtet." : INPUTS.some((k) => values[k]) ? "" : "Bitte zuerst die Zweckfelder im Factsheet ausfüllen und speichern.");

/** Im Factsheet steht nur das Ergebnis, geprüft wird in Kapitel A1 */
export const resultHtml = (values) => `<span id="eu-ai-result">${LABELS[values.eu_ai] ?? "offen"}</span> ${state.schema.chapters.some((c) => c.id === "A1") && state.schema.criteria_fields.length ? '<button type="button" class="link" id="criteria-open">Zur Prüfung in Kapitel A1</button>' : ""}`;

export function showResult(values) { if ($("eu-ai-result")) $("eu-ai-result").textContent = LABELS[values.eu_ai] ?? "offen"; }

/** Kapitel A1: Tabelle mit den Tatbeständen aus Art. 3 Nr. 1 */
export function renderCriteria(system) {
  const { values } = system, why = blocked(values), all = state.schema.criteria.every((c) => editable(c.id)) && edits("action.generate");
  $("criteria-all").hidden = !all;
  $("criteria-all-button").disabled = !!why;
  $("criteria-hint").textContent = why || "Die KI liest nur die Zweckfelder. Texte unter Human Control bleiben dabei unverändert.";
  $("criteria-rows").innerHTML = state.schema.criteria.map((c, i) => row(c, i + 1, values, system)).join("");
  $("criteria-result").textContent = system.criteria.conclusion;
  $("criteria-result").hidden = !system.criteria.conclusion;
  $("criteria-foot").hidden = !state.schema.criteria_fields.some((f) => f.editable);
}

/** Knöpfe in der Tabelle. `current` liefert die Anwendung, `unsaved` ob es Eingaben gibt, `done` übernimmt den neuen Stand. */
export function initCriteria(current, unsaved, done) {
  $("criteria-form").addEventListener("click", async (e) => {
    const button = e.target.closest("[data-generate], [data-confirm]");
    if (!button) return;
    const say = (html) => { $("criteria-msg").innerHTML = html; };
    if (unsaved()) { say(errorHtml("Bitte zuerst speichern.")); return; }
    const { generate: one, confirm } = button.dataset, system = current();
    if (one && system.criteria.origins[one]?.origin === "mensch" && !button.dataset.sure) {     // erst der zweite Klick ersetzt eigenen Text
      button.dataset.sure = "1";
      button.textContent = "Eigenen Text wirklich ersetzen";
      say("Dieser Text steht unter Human Control. Noch einmal drücken, um ihn zu ersetzen.");
      return;
    }
    const controls = $("criteria-form").querySelectorAll("button, input, select, textarea"), locked = [...controls].filter((c) => !c.disabled);
    locked.forEach((c) => { c.disabled = true; });
    say(confirm ? "" : "Die KI schreibt. Das kann einige Minuten dauern …");
    try {
      const saved = await (confirm ? api.confirmCriterion(system, confirm) : api.generateCriteria(system, one ? [one] : null));
      if (current().id !== system.id) return;       // inzwischen eine andere Anwendung geöffnet
      locked.forEach((c) => { c.disabled = false; });
      done(saved);
      say(confirm ? "Bestätigt." : "Entwurf erzeugt, bitte prüfen.");
      $("criteria-form").querySelector(`[data-generate="${confirm ?? one}"]`)?.focus();      // der gedrückte Knopf wurde neu gezeichnet
    } catch (err) {
      if (current().id !== system.id) return;
      locked.forEach((c) => { c.disabled = false; });
      say(errorHtml(err.message));
      button.focus();
    }
  });
}
