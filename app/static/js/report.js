// Management-Report: wird bei jedem Öffnen aus der Liste der KI-Anwendungen berechnet, ohne eigene Daten
import { $, esc, moment, riskTag } from "./dom.js";
import { bought, classified, reads, resultLabel, resultOf, results, state } from "./state.js";
import { levelOf, renderMatrix, score } from "./matrix.js";
import { affected, allRisks } from "./risks.js";
import { levelTag } from "./vcio.js";

const link = (s) => `<a href="#${esc(s.id)}">${esc(s.values.name)}</a>`;
const figure = (value, label) => `<div class="figure"><strong>${value}</strong> <span>${esc(label)}</span></div>`;

function figures(all) {
  const count = (test) => all.filter(test).length;
  return [
    ...state.schema.countings.map((c) => figure(count((s) => Object.entries(c.where).every(([k, v]) => v.includes(s.values[k]))), c.label)),
    figure(`${count((s) => s.reviewed)} von ${all.length}`, "Factsheets geprüft"),
    reads("area.vcio") && figure(`${count((s) => s.vcio.done === s.vcio.total)} von ${all.length}`, "vollständig bewertet"),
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
  $("r-head").innerHTML = `<tr><th>KI-Anwendung</th>${classified() ? "<th>Einstufung KI-VO</th>" : ""}${model.map((v) => `<th>${esc(v.title)}</th>`).join("")}<th>Bearbeitet</th></tr>`;
  $("r-rows").innerHTML = all.map((s) => `<tr><td class="nowrap">${link(s)}</td>${classified() ? `<td>${riskTag(resultOf(s), resultLabel(s))}</td>` : ""}
    ${model.map((v) => `<td title="${esc(v.criteria.map((c) => `${c.id} ${c.title}: ${s.vcio.criteria[c.id].level || "nicht bewertet"}`).join("\n"))}">${levelTag(s.vcio.values[v.id].level)}</td>`).join("")}
    <td class="nowrap">${s.vcio.done} von ${s.vcio.total}</td></tr>`).join("");
}

/** Handlungsbedarf, das Wichtigste zuerst. Zeilen ohne Treffer entfallen. */
function actions(all) {
  const weak = (s) => Object.values(s.vcio.values).some((v) => v.level === "F" || v.level === "G");
  const legal = classified(), vcio = reads("area.vcio");
  return [       // [Text, Prüfung, darf die Rolle das sehen?]
    ["Als verboten eingestuft, Einsatz klären", (s) => resultOf(s) === "verboten", legal],
    ["Hochrisiko, Pflichten der KI-Verordnung umsetzen", (s) => resultOf(s) === "hoch", legal],
    ["Risiko der Stufe „Sehr hoch“, auch nach der Maßnahme oder ohne Bewertung danach", (s) => Object.values(s.risks.ratings).some((r) => { const value = score(r, "after") || score(r, "before"); return value && levelOf(value).id === "sehr-hoch"; }), reads("area.risks")],
    ["Zutreffendes Risiko noch nicht bewertet", (s) => Object.values(s.risks.ratings).some((r) => !score(r, "before")), reads("area.risks")],
    ["Stufe F oder G in mindestens einem Wert", weak, vcio],
    ["Einordnung nach KI-Verordnung noch offen", (s) => resultOf(s) === "offen", legal],
    ["Bereichsausschluss noch offen", (s) => s.values.eu_ai !== "nein" && !s.values.exclusion, legal],
    ["KI-generierte Begründungen zu Art. 3 Nr. 1 noch nicht bestätigt", (s) => Object.values(s.criteria.origins).some((o) => o.origin === "ki"), true],
    ["KI-Texte im Factsheet noch nicht bestätigt", (s) => Object.values(s.ai).some((o) => o.origin === "ki"), true],
    ["Factsheet noch nicht geprüft", (s) => !s.reviewed, true],
    ["Bewertung nach VDE SPEC 90012 unvollständig", (s) => s.vcio.done < s.vcio.total, vcio],
    ["Risikokatalog noch nicht vollständig geprüft", (s) => s.risks.done < s.risks.total, reads("area.risks")],
    ["Testdatensatz fehlt", (s) => !s.test_datasets && !bought(s), state.schema.dataset_fields.length > 0],
    ["SBOM fehlt", (s) => !s.packages && !bought(s), reads("area.sbom")],
  ].filter(([, , allowed]) => allowed).map(([label, test]) => [label, all.filter(test)]).filter(([, hit]) => hit.length)
    .map(([label, hit]) => `<li><strong>${esc(label)}</strong> (${hit.length})<span class="sub">${hit.map(link).join(", ")}</span></li>`).join("");
}

/** Zutreffende Risiken, die häufigsten zuerst */
function catalog() {
  const hits = allRisks().map((r) => [r, affected(r.id)]).filter(([, apps]) => apps.length).sort((a, b) => b[1].length - a[1].length);
  $("r-risk-table").hidden = !hits.length;
  $("r-risk-empty").hidden = !!hits.length;
  $("r-risk-rows").innerHTML = hits.map(([r, apps]) => `<tr><td class="mono nowrap">${r.id}</td><td><strong>${esc(r.title)}</strong><span class="sub">${esc(r.text)}</span></td>
    <td class="number">${apps.length}</td><td>${apps.map(link).join(", ")}</td></tr>`).join("");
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
  $("r-actions").innerHTML = actions(all) || "<li>Nichts offen.</li>";
  $("report").hidden = false;
}

export function initReport() {
  $("r-source").textContent = state.schema.vcio.source.title;
  $("r-source").href = state.schema.vcio.source.url;
  $("r-print").addEventListener("click", () => print());
}
