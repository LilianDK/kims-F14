// Prüfung nach Art. 3 Nr. 1 KI-Verordnung im Factsheet: je Merkmal Ergebnis, Begründung und Herkunft
import { $, errorHtml, esc, moment } from "./dom.js";
import { api } from "./api.js";
import { edits, state } from "./state.js";

const LABELS = { ja: "Ja", nein: "Nein" };
const INPUTS = ["domain", "goal", "capability"];      // Felder 6 bis 8

function flag(origin) {
  if (!origin) return "";
  const who = `${origin.user}, ${moment(origin.at)}`;
  return `<div class="origin">${origin.origin === "ki"
    ? `<span class="flag flag-ai">KI-generiert</span> <span class="sub">${esc(origin.model)}, ${esc(who)}</span>`
    : `<span class="flag flag-human">Human Control</span> <span class="sub">${esc(who)}</span>`}
    ${origin.stale ? '<span class="sub stale">Die Felder 6 bis 8 wurden danach geändert, der Text kann veraltet sein.</span>' : ""}</div>`;
}

const fieldFor = (key) => state.schema.criteria_fields.find((f) => f.key === key);     // fehlt ohne Leserecht
const editable = (id) => !!fieldFor(id)?.editable && !!fieldFor(`${id}_reason`)?.editable;

function criterion(c, n, values, system) {
  const id = c.id, origin = system?.criteria.origins[id], result = fieldFor(id), reason = fieldFor(`${id}_reason`);
  if (!result && !reason) return "";
  const shownResult = result?.options.find((o) => o.id === values[id])?.label ?? "offen";
  return `<fieldset class="criterion"><legend>${n}. ${esc(c.title)}${c.required ? "" : " (kein Pflichtmerkmal)"}</legend>
    <p class="hint">„${esc(c.wording)}“</p>
    ${!result ? "" : result.editable ? `<select class="input" name="${id}" aria-label="Ergebnis ${esc(c.title)}"><option value="">offen</option>
      ${result.options.map((o) => `<option value="${o.id}" ${o.id === values[id] ? "selected" : ""}>${esc(o.label)}</option>`).join("")}</select>` : `<p class="read"><strong>${esc(shownResult)}</strong></p>`}
    ${!reason ? "" : reason.editable ? `<textarea class="input" name="${id}_reason" rows="3" maxlength="${state.schema.limits[`${id}_reason`]}" placeholder="offen" aria-label="Begründung ${esc(c.title)}">${esc(values[`${id}_reason`])}</textarea>`
    : `<p class="read">${esc(values[`${id}_reason`]) || "offen"}</p>`}
    ${flag(origin)}
    ${system && editable(id) ? `<div class="criterion-foot">${origin?.origin === "ki" && edits("action.confirm") ? `<button type="button" class="ghost" data-confirm="${id}">Bestätigen</button>` : ""}
      ${edits("action.generate") ? `<button type="button" class="ghost" data-generate="${id}" ${state.schema.ai ? "" : "disabled"}>${origin ? "Neu erzeugen" : "Erzeugen"}</button>` : ""}</div>` : ""}</fieldset>`;
}

export function criteriaHtml(f, values, system) {
  const why = !state.schema.ai ? "Es ist noch kein Sprachmodell eingerichtet." : INPUTS.some((k) => values[k]) ? "" : "Bitte zuerst die Felder 6 bis 8 ausfüllen und speichern.";
  const all = state.schema.criteria.every((c) => editable(c.id)) && edits("action.generate"), rows = state.schema.criteria.map((c, i) => criterion(c, i + 1, values, system)).join("");
  if (!system && !state.schema.criteria_fields.some((x) => x.editable)) return "";
  return `<div class="field"><span class="label-text">${esc(f.label)}</span><p class="hint">${esc(f.hint)}</p>
    <div class="input derived" id="eu-ai-result">${LABELS[values.eu_ai] ?? "offen"}</div>
    ${rows ? `<details class="criteria" id="criteria"><summary>Merkmale nach Art. 3 Nr. 1 ${all ? "prüfen" : "ansehen"}</summary>
      ${!system ? '<p class="hint">Nach dem Anlegen kann die KI die Texte aus den Feldern 6 bis 8 entwerfen.</p>' : `${all ? `<div class="criteria-head"><button type="button" class="secondary" data-generate="" ${why ? "disabled" : ""}>Aus Feldern 6 bis 8 erzeugen</button>
        <p class="hint">${why || "Die KI entwirft Ergebnis und Begründung. Texte unter Human Control bleiben dabei unverändert."}</p></div>` : ""}
        <div id="criteria-msg" class="msg" role="status"></div>`}
      ${rows}
      ${system?.criteria.conclusion ? `<p class="notice">${esc(system.criteria.conclusion)}</p>` : ""}</details>` : ""}</div>`;
}

/** Knöpfe im Factsheet. `current` liefert die Anwendung, `unsaved` ob es Eingaben gibt, `done` übernimmt den neuen Stand. */
export function initCriteria(current, unsaved, done) {
  $("sheet").addEventListener("click", async (e) => {
    const button = e.target.closest("[data-generate], [data-confirm]");
    if (!button) return;
    const say = (html) => { $("criteria-msg").innerHTML = html; };
    if (unsaved()) { say(errorHtml("Bitte das Factsheet zuerst speichern.")); return; }
    const { generate: one, confirm } = button.dataset, system = current();
    if (one && system.criteria.origins[one]?.origin === "mensch" && !button.dataset.sure) {     // erst der zweite Klick ersetzt eigenen Text
      button.dataset.sure = "1";
      button.textContent = "Eigenen Text wirklich ersetzen";
      say("Dieser Text steht unter Human Control. Noch einmal drücken, um ihn zu ersetzen.");
      return;
    }
    const controls = $("sheet").querySelectorAll("button, input, select, textarea"), locked = [...controls].filter((c) => !c.disabled);
    locked.forEach((c) => { c.disabled = true; });
    say(confirm ? "" : "Die KI schreibt. Das kann einige Minuten dauern …");
    try {
      const saved = await (confirm ? api.confirmCriterion(system, confirm) : api.generateCriteria(system, one ? [one] : null));
      if (current().id !== system.id) return;       // inzwischen eine andere Anwendung geöffnet
      locked.forEach((c) => { c.disabled = false; });
      done(saved);
      say(confirm ? "Bestätigt." : "Entwurf erzeugt, bitte prüfen.");
      $("sheet").querySelector(`[data-generate="${confirm ?? one}"]`)?.focus();      // der gedrückte Knopf wurde neu gezeichnet
    } catch (err) {
      if (current().id !== system.id) return;
      locked.forEach((c) => { c.disabled = false; });
      say(errorHtml(err.message));
      button.focus();
    }
  });
}
