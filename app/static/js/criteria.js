// Prüfung nach Art. 3 Nr. 1 KI-Verordnung in Kapitel A1: je Tatbestand eine Zeile mit Ergebnis, Begründung und Herkunft
import { $, errorHtml, esc, moment } from "./dom.js";
import { api } from "./api.js";
import { edits, shown, state } from "./state.js";
import { aboutHtml } from "./twolang.js";
import { tr, word } from "./lang.js";

const LABELS = { ja: tr("Ja", "Yes"), nein: tr("Nein", "No") };
const INPUTS = ["domain", "goal", "capability"];      // Zweckfelder

export function flag(origin) {
  if (!origin) return "";
  const who = origin.at ? `${origin.user}, ${moment(origin.at)}` : "";      // Namen nur mit Recht auf den Verlauf
  return `<div class="origin">${origin.origin === "ki"
    ? `<span class="flag flag-ai">${tr("KI-generiert", "AI-generated")}</span> <span class="sub">${esc([origin.model, who].filter(Boolean).join(", "))}</span>`
    : `<span class="flag flag-human">Human Control</span> <span class="sub">${esc(who)}</span>`}
    ${origin.stale ? tr('<span class="sub stale">Die Zweckfelder wurden danach geändert, der Text kann veraltet sein.</span>', '<span class="sub stale">The purpose fields were changed afterwards, the text may be outdated.</span>') : ""}</div>`;
}

const fieldFor = (key) => state.schema.criteria_fields.find((f) => f.key === key);     // fehlt ohne Leserecht
const editable = (id) => !!fieldFor(id)?.editable && !!fieldFor(`${id}_reason`)?.editable;

/** Eine Zeile der Tabelle: links der Tatbestand mit Erklärung, rechts die Zelle zum Ausfüllen */
function row(c, n, values, system) {
  const id = c.id, origin = system.criteria.origins[id], result = fieldFor(id), reason = fieldFor(`${id}_reason`);
  if (!result && !reason) return "";
  const why = blocked(values), text = values[`${id}_reason`] ?? "";
  return `<tr><th scope="row"><details class="explain"><summary><span>${n}. ${esc(word(c.title))}</span><span class="info-icon" aria-hidden="true">i</span><span class="visually-hidden">${tr(", Erklärung anzeigen", ", show explanation")}</span></summary>
      <p>${esc(c.explain)}</p><p class="sub">${tr(`Wortlaut: „${esc(c.wording)}“`, `Wording: “${esc(word(c.wording))}”`)}</p></details>${c.required ? "" : tr('<span class="sub">kein Pflichtmerkmal</span>', '<span class="sub">not a mandatory element</span>')}</th>
    <td><div class="cell-head">${!result ? "" : result.editable ? `<select class="input auto" name="${id}" aria-label="${tr(`Ergebnis ${esc(word(c.title))}`, `Result ${esc(word(c.title))}`)}"><option value="">${tr("offen", "open")}</option>
      ${result.options.map((o) => `<option value="${o.id}" ${o.id === values[id] ? "selected" : ""}>${esc(word(o.label))}</option>`).join("")}</select>` : `<strong>${esc(shown(result, values[id]) || tr("offen", "open"))}</strong>`}
      ${editable(id) && edits("action.generate") ? `<button type="button" class="secondary" data-generate="${id}" ${why ? `disabled title="${esc(why)}"` : ""} aria-label="${esc(word(c.title))}: ${text ? tr("neu mit KI generieren", "generate again with AI") : tr("mit KI generieren", "generate with AI")}">${text ? tr("Neu mit KI", "Again with AI") : tr("Mit KI generieren", "Generate with AI")}</button>` : ""}</div>
      ${!reason ? "" : reason.editable ? `<textarea class="input" name="${id}_reason" rows="3" maxlength="${state.schema.limits[`${id}_reason`]}" placeholder="offen" aria-label="${tr(`Begründung ${esc(word(c.title))}`, `Reason ${esc(word(c.title))}`)}">${esc(text)}</textarea>${aboutHtml(text, true)}`
    : `<p class="read">${esc(text) || tr("offen", "open")}</p>${aboutHtml(text)}`}
      <div class="cell-foot">${flag(origin)}${origin?.origin === "ki" && editable(id) && edits("action.confirm") ? `<button type="button" class="ghost" data-confirm="${id}" aria-label="${tr(`${esc(word(c.title))}: bestätigen`, `${esc(word(c.title))}: confirm`)}">${tr("Bestätigen", "Confirm")}</button>` : ""}</div></td></tr>`;
}

/** Warum die KI gerade nichts erzeugen kann */
const blocked = (values) => (!state.schema.ai ? tr("Es ist noch kein Sprachmodell eingerichtet.", "No language model has been set up yet.") : INPUTS.some((k) => values[k]) ? "" : tr("Bitte zuerst die Zweckfelder im Factsheet ausfüllen und speichern.", "Please fill in and save the purpose fields in the factsheet first."));

/** Im Factsheet steht nur das Ergebnis, geprüft wird in Kapitel A1 */
export const resultHtml = (values) => `<span id="eu-ai-result">${LABELS[values.eu_ai] ?? tr("offen", "open")}</span> ${state.schema.chapters.some((c) => c.id === "A1") && state.schema.criteria_fields.length ? tr('<button type="button" class="link" id="criteria-open">Zur Prüfung in Kapitel A1</button>', '<button type="button" class="link" id="criteria-open">Go to the check in chapter A1</button>') : ""}`;

export function showResult(values) { if ($("eu-ai-result")) $("eu-ai-result").textContent = LABELS[values.eu_ai] ?? tr("offen", "open"); }

/** Kapitel A1: Tabelle mit den Tatbeständen aus Art. 3 Nr. 1 */
export function renderCriteria(system) {
  const { values } = system, why = blocked(values), all = state.schema.criteria.every((c) => editable(c.id)) && edits("action.generate");
  $("criteria-all").hidden = !all;
  $("criteria-all-button").disabled = !!why;
  $("criteria-hint").textContent = why || tr("Die KI liest nur die Zweckfelder. Texte unter Human Control bleiben dabei unverändert.", "The AI reads only the purpose fields. Texts under Human Control stay unchanged.");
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
    if (unsaved()) { say(errorHtml(tr("Bitte zuerst speichern.", "Please save first."))); return; }
    const { generate: one, confirm } = button.dataset, system = current();
    if (one && system.criteria.origins[one]?.origin === "mensch" && !button.dataset.sure) {     // erst der zweite Klick ersetzt eigenen Text
      button.dataset.sure = "1";
      button.textContent = tr("Eigenen Text wirklich ersetzen", "Really replace own text");
      say(tr("Dieser Text steht unter Human Control. Noch einmal drücken, um ihn zu ersetzen.", "This text is under Human Control. Press again to replace it."));
      return;
    }
    const controls = $("criteria-form").querySelectorAll("button, input, select, textarea"), locked = [...controls].filter((c) => !c.disabled);
    locked.forEach((c) => { c.disabled = true; });
    say(confirm ? "" : tr("Die KI schreibt. Das kann einige Minuten dauern …", "The AI is writing. This can take a few minutes …"));
    try {
      const saved = await (confirm ? api.confirmCriterion(system, confirm) : api.generateCriteria(system, one ? [one] : null));
      if (current().id !== system.id) return;       // inzwischen eine andere Anwendung geöffnet
      locked.forEach((c) => { c.disabled = false; });
      done(saved);
      say(confirm ? tr("Bestätigt.", "Confirmed.") : tr("Entwurf erzeugt, bitte prüfen.", "Draft created, please check."));
      $("criteria-form").querySelector(`[data-generate="${confirm ?? one}"]`)?.focus();      // der gedrückte Knopf wurde neu gezeichnet
    } catch (err) {
      if (current().id !== system.id) return;
      locked.forEach((c) => { c.disabled = false; });
      say(errorHtml(err.message));
      button.focus();
    }
  });
}
