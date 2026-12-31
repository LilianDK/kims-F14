// Nachweise in der Dokumentation: was docsi data über die Datensätze meldet und hochgeladene Berichte zu Evaluation und Performance
import { $, errorHtml, esc, moment } from "./dom.js";
import { api } from "./api.js";
import { state } from "./state.js";
import { tr } from "./lang.js";

const ROLES = { test: tr("Testdatensatz", "Test data set"), validation: tr("Validierungsdatensatz", "Validation data set"), training: tr("Trainingsdatensatz", "Training data set") };
let system = null, chapter = "", accept = () => {};
const uploads = () => state.schema.reports.chapters.includes(chapter);
const size = (n) => (n >= 1048576 ? `${(n / 1048576).toFixed(1).replace(".", tr(",", "."))} MB` : `${Math.max(1, Math.round(n / 1024))} KB`);
const link = (url, text, name) => (url ? `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer" aria-label="${text}: ${esc(name)}">${text}</a>` : "");

// ---------- docsi data ----------
export const docState = (s) => ({ vorhanden: tr("vorhanden", "available"), begonnen: tr("begonnen", "started"), fehlt: tr("fehlt", "missing") })[s.dataset_docs.state];

const docHtml = (d) => `<li><strong>${esc(d.name)}</strong> <span class="sub">${[ROLES[d.role], d.version && `Version ${esc(d.version)}`].filter(Boolean).join(", ")}</span>
  <span class="sub">${[tr(`Datenprofil: ${d.profile_filled} von ${d.profile_total} ausgefüllt`, `Data profile: ${d.profile_filled} of ${d.profile_total} filled in`), d.analysis ? tr("Analyse vorhanden", "analysis available") : tr("Analyse fehlt", "analysis missing"),
    d.data_handling ? tr("Umgang mit Daten beschrieben", "data handling described") : tr("Umgang mit Daten nicht beschrieben", "data handling not described")].join(", ")}</span>
  <span class="doc-links">${[link(d.url, tr("In docsi data öffnen", "Open in docsi data"), d.name), link(d.report_url, tr("Bericht als PDF", "Report as PDF"), d.name)].filter(Boolean).join(" ")}</span></li>`;

const docsHtml = () => `<h4>${tr("Datensatz-Dokumentation aus docsi data", "Dataset documentation from docsi data")}: ${docState(system)}</h4>
  ${system.dataset_docs_list.length ? `<ul class="evidence">${system.dataset_docs_list.map(docHtml).join("")}</ul>` : `<p class="hint">${tr("docsi data hat zu dieser Anwendung noch nichts gemeldet.", "docsi data has not reported anything about this application yet.")}</p>`}
  <p class="hint">${tr("Vorhanden heißt: Bei mindestens einem Datensatz ist das Datenprofil ganz ausgefüllt, und es gibt eine Analyse zur aktuellen Version.", "Available means: for at least one dataset the data profile is fully filled in and there is an analysis of the current version.")}</p>`;

// ---------- Berichte ----------
const reportHtml = (r, may) => `<li><a href="${esc(api.reportUrl(system, r))}" download="${esc(r.name)}">${esc(r.name)}</a> <span class="sub">${esc([size(r.size), r.user, moment(r.at)].filter(Boolean).join(", "))}</span>
  ${may ? `<button type="button" class="ghost" data-report-drop="${esc(r.id)}" aria-label="${tr(`${esc(r.name)} entfernen`, `Remove ${esc(r.name)}`)}">${tr("Entfernen", "Remove")}</button>` : ""}</li>`;

function reportsHtml() {
  const c = state.schema.chapters.find((x) => x.id === chapter), found = system.reports.filter((r) => r.chapter === chapter);
  return `<div class="results-head"><h4>${tr("Berichte", "Reports")}</h4><span class="spacer"></span>${c.editable ? `<button type="button" id="report-add" class="secondary">${tr("Bericht hochladen", "Upload report")}</button>` : ""}</div>
    ${found.length ? `<ul class="evidence">${found.map((r) => reportHtml(r, c.editable)).join("")}</ul>` : `<p class="hint">${tr("Noch kein Bericht hochgeladen.", "No report uploaded yet.")}</p>`}
    ${c.editable ? `<p class="hint">${tr("PDF, Word, Excel, ODT oder ODS, höchstens 25 MB. Später kommen die Berichte aus docsi eval.", "PDF, Word, Excel, ODT or ODS, at most 25 MB. Later, the reports will come from docsi eval.")}</p>` : ""}`;
}

/** Nachweise zum offenen Kapitel und beim Reiter Daten */
export function renderEvidence(current, open) {
  system = current;
  chapter = open;
  const docs = state.schema.dataset_docs && ["B1", "B2"].includes(chapter);
  $("chapter-evidence").innerHTML = docs ? docsHtml() : uploads() ? reportsHtml() : "";
  $("ds-docs").innerHTML = state.schema.dataset_docs ? docsHtml().replaceAll("h4>", "h3>") : "";
}

async function run(action, text) {
  $("evidence-msg").textContent = "";
  try {
    accept(await action());
    $("evidence-msg").textContent = text;
    $("report-add")?.focus();
    return true;
  } catch (err) {
    $("evidence-msg").innerHTML = errorHtml(err.message);
    return false;
  }
}

export function initEvidence(onChange) {
  accept = onChange;
  const input = $("report-file");
  input.accept = state.schema.reports.types.map((t) => `.${t}`).join(",");
  $("chapter-evidence").addEventListener("click", (e) => {
    const button = e.target.closest("button");
    if (button?.id === "report-add") input.click();
    const { reportDrop } = button?.dataset ?? {};
    if (!reportDrop) return;
    if (button.textContent === tr("Entfernen", "Remove")) button.textContent = tr("Endgültig entfernen", "Remove permanently");       // erst der zweite Klick löscht
    else run(() => api.removeReport(system, reportDrop), tr("Entfernt.", "Removed."));
  });
  input.addEventListener("change", async () => {
    const files = [...input.files];
    input.value = "";
    for (const file of files) if (!(await run(() => api.addReport(system, chapter, file), tr("Hochgeladen.", "Uploaded.")))) return;
  });
}

export const clearEvidence = () => { $("evidence-msg").textContent = ""; };
export const hasDocs = (s) => s.dataset_docs.state === "vorhanden";
