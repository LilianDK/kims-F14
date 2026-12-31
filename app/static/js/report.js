// Management-Report: wird bei jedem Öffnen aus der Liste der KI-Anwendungen berechnet, ohne eigene Daten
import { $, esc, moment, riskTag } from "./dom.js";
import { bought, classified, reads, resultLabel, resultOf, results, some, state } from "./state.js";
import { levelOf, renderMatrix, score } from "./matrix.js";
import { affected, allRisks } from "./risks.js";
import { hasDocs } from "./evidence.js";
import { levelTag } from "./vcio.js";
import { tr, word } from "./lang.js";

const link = (s) => `<a href="#${esc(s.id)}">${esc(s.values.name)}</a>`;
const figure = (value, label) => `<div class="figure"><strong>${value}</strong> <span>${esc(label)}</span></div>`;

function figures(all) {
  const count = (test) => all.filter(test).length;
  return [
    ...state.schema.countings.map((c) => figure(count((s) => Object.entries(c.where).every(([k, v]) => v.includes(s.values[k]))), c.label)),
    figure(tr(`${count((s) => s.reviewed)} von ${all.length}`, `${count((s) => s.reviewed)} of ${all.length}`), tr("Factsheets geprüft", "factsheets reviewed")),
    reads("area.vcio") && figure(tr(`${count((s) => s.vcio.done === s.vcio.total)} von ${all.length}`, `${count((s) => s.vcio.done === s.vcio.total)} of ${all.length}`), tr("vollständig bewertet", "fully assessed")),
    state.schema.dataset_docs && figure(tr(`${count(hasDocs)} von ${all.length}`, `${count(hasDocs)} of ${all.length}`), tr("mit Datensatz-Dokumentation", "with dataset documentation")),
  ].filter(Boolean).join("");
}

function risks(all) {
  return results().map(({ id, label }) => {
    const n = all.filter((s) => resultOf(s) === id).length;
    return `<tr><th scope="row">${riskTag(id, label)}</th><td class="number">${n}</td><td class="bar"><span class="bar-fill risk-${esc(id)}" data-share="${all.length ? (100 * n) / all.length : 0}"></span></td></tr>`;
  }).join("");
}

function matrix(all) {
  const { model } = state.schema.vcio;
  $("r-head").innerHTML = `<tr><th>${tr("KI-Anwendung", "AI application")}</th>${classified() ? tr("<th>Einstufung KI-VO</th>", "<th>AI Act classification</th>") : ""}${model.map((v) => `<th>${esc(word(v.title))}</th>`).join("")}<th>${tr("Bearbeitet", "Completed")}</th></tr>`;
  $("r-rows").innerHTML = all.map((s) => `<tr><td class="nowrap">${link(s)}</td>${classified() ? `<td>${riskTag(resultOf(s), resultLabel(s))}</td>` : ""}
    ${model.map((v) => `<td title="${esc(v.criteria.map((c) => `${c.id} ${word(c.title)}: ${s.vcio.criteria[c.id].level || tr("nicht bewertet", "not assessed")}`).join("\n"))}">${levelTag(s.vcio.values[v.id].level)}</td>`).join("")}
    <td class="nowrap">${tr(`${s.vcio.done} von ${s.vcio.total}`, `${s.vcio.done} of ${s.vcio.total}`)}</td></tr>`).join("");
}

/** Handlungsbedarf, das Wichtigste zuerst. Zeilen ohne Treffer entfallen. */
function actions(all) {
  const weak = (s) => Object.values(s.vcio.values).some((v) => v.level === "F" || v.level === "G");
  const legal = classified(), vcio = reads("area.vcio");
  return [       // [Text, Prüfung, darf die Rolle das sehen?]
    [tr("Als verboten eingestuft, Einsatz klären", "Classified as prohibited, clarify use"), (s) => resultOf(s) === "verboten", legal],
    [tr("Hochrisiko, Pflichten der KI-Verordnung umsetzen", "High-risk, implement the obligations of the AI Act"), (s) => resultOf(s) === "hoch", legal],
    [tr("Risiko der Stufe „Sehr hoch“, auch nach der Maßnahme oder ohne Bewertung danach", "Risk at level “Very high”, even after the measure or without an assessment afterwards"), (s) => Object.values(s.risks.ratings).some((r) => { const value = score(r, "after") || score(r, "before"); return value && levelOf(value).id === "sehr-hoch"; }), reads("area.risks")],
    [tr("Zutreffendes Risiko noch nicht bewertet", "Applicable risk not assessed yet"), (s) => Object.values(s.risks.ratings).some((r) => !score(r, "before")), reads("area.risks")],
    [tr("Stufe F oder G in mindestens einem Wert", "Level F or G in at least one value"), weak, vcio],
    [tr("Einordnung nach KI-Verordnung noch offen", "Classification under the AI Act still open"), (s) => resultOf(s) === "offen", legal],
    [tr("Bereichsausschluss noch offen", "Exclusion from scope still open"), (s) => s.values.eu_ai !== "nein" && !s.values.exclusion, legal],
    [tr("KI-generierte Begründungen zu Art. 3 Nr. 1 noch nicht bestätigt", "AI-generated reasons for Art. 3(1) not confirmed yet"), (s) => Object.values(s.criteria.origins).some((o) => o.origin === "ki"), true],
    [tr("KI-Texte im Factsheet noch nicht bestätigt", "AI texts in the factsheet not confirmed yet"), (s) => Object.values(s.ai).some((o) => o.origin === "ki"), true],
    [tr("Factsheet noch nicht geprüft", "Factsheet not reviewed yet"), (s) => !s.reviewed, true],
    [tr("Bewertung nach VDE SPEC 90012 unvollständig", "Assessment under VDE SPEC 90012 incomplete"), (s) => s.vcio.done < s.vcio.total, vcio],
    [tr("Risikokatalog noch nicht vollständig geprüft", "Risk catalogue not fully checked yet"), (s) => s.risks.done < s.risks.total, reads("area.risks")],
    [tr("Testdatensatz fehlt", "Test data set missing"), (s) => !s.test_datasets && !bought(s), state.schema.dataset_fields.length > 0],
    [tr("Datensatz-Dokumentation in docsi data fehlt", "Dataset documentation missing in docsi data"), (s) => s.dataset_docs.state === "fehlt", state.schema.dataset_docs],
    [tr("Datensatz-Dokumentation in docsi data unvollständig", "Dataset documentation in docsi data incomplete"), (s) => s.dataset_docs.state === "begonnen", state.schema.dataset_docs],
    [tr("SBOM fehlt", "SBOM missing"), (s) => !s.packages && !bought(s), reads("area.sbom")],
  ].filter(([, , allowed]) => allowed).map(([label, test]) => [label, all.filter(test)]).filter(([, hit]) => hit.length)
    .map(([label, hit]) => `<li><strong>${esc(label)}</strong> (${hit.length})<span class="sub">${hit.map(link).join(", ")}</span></li>`).join("");
}

/** Zutreffende Risiken, die häufigsten zuerst */
function catalog() {
  const hits = allRisks().map((r) => [r, affected(r.id)]).filter(([, apps]) => apps.length).sort((a, b) => b[1].length - a[1].length);
  $("r-risk-table").hidden = !hits.length;
  $("r-risk-empty").hidden = !!hits.length;
  $("r-risk-rows").innerHTML = hits.map(([r, apps]) => `<tr><td class="mono nowrap">${r.id}</td><td><strong>${esc(word(r.title))}</strong><span class="sub">${esc(r.text)}</span></td>
    <td class="number">${apps.length}</td><td>${some(apps, link)}</td></tr>`).join("");
}

export function openReport() {
  const all = state.systems;
  $("r-date").textContent = moment(new Date().toISOString());
  $("r-figures").innerHTML = figures(all);
  $("r-risks").innerHTML = risks(all);
  document.querySelectorAll("#r-risks [data-share]").forEach((bar) => { bar.style.width = `${bar.dataset.share}%`; });
  $("r-classes").hidden = !classified();
  if (reads("area.vcio")) matrix(all);
  if (reads("area.risks")) {
    const known = new Map(allRisks().map((r) => [r.id, r]));
    renderMatrix($("r-matrix"), all.flatMap((s) => s.risks.applies.map((id) => ({ risk: known.get(id), rating: s.risks.ratings[id], system: s }))));
    catalog();
  }
  $("r-actions").innerHTML = actions(all) || tr("<li>Nichts offen.</li>", "<li>Nothing open.</li>");
  $("report").hidden = false;
}

export function initReport() {
  $("r-source").textContent = state.schema.vcio.source.title;
  $("r-source").href = state.schema.vcio.source.url;
  $("r-print").addEventListener("click", () => print());
}
