// Detailseite einer KI-Anwendung: links das Factsheet, rechts Dokumentation und Verlauf
import { $, errorHtml, esc, moment, riskTag } from "./dom.js";
import { api } from "./api.js";
import { initCriteria, renderCriteria, showResult } from "./criteria.js";
import { fitTextareas, readFields } from "./fields.js";
import { initSections, sheetHtml } from "./sheet.js";
import { forget, initAssist, takenDrafts } from "./assist.js";
import { hideEmptyTabs, initTabs, showTab } from "./tabs.js";
import { initDatasets, renderDatasets } from "./datasets.js";
import { clearEvidence, initEvidence, renderEvidence } from "./evidence.js";
import { renderStandards } from "./standards.js";
import { renderUsed } from "./sources.js";
import { initSboms, renderSboms } from "./packages.js";
import { assessmentDirty, discardAssessment, initAssessment, renderAssessment } from "./vcio.js";
import { initMeasures } from "./measures.js";
import { showTrailOf } from "./trail.js";
import { discardMarketing, initMarketing, marketingDirty, renderMarketing } from "./marketing.js";
import { initShots, renderShots } from "./shots.js";
import { discardRisks, initRisks, renderRisks, risksDirty } from "./risks.js";
import { bought, classified, edits, reads, resultLabel, resultOf, state } from "./state.js";
import { aboutHtml } from "./twolang.js";
import { tr, word } from "./lang.js";

let current = null, chapter = "A1", editing = "", onChange = () => {};
const dirty = { sheet: false, chapter: false, criteria: false };

export const hasUnsaved = () => dirty.sheet || dirty.chapter || dirty.criteria || assessmentDirty() || risksDirty() || marketingDirty();
export const discard = () => { dirty.sheet = dirty.chapter = dirty.criteria = false; discardAssessment(); discardRisks(); discardMarketing(); };

function renderHead() {
  const s = current;
  $("detail-number").textContent = s.number;
  $("detail-title").textContent = s.values.name;
  $("detail-risk").innerHTML = classified() ? riskTag(resultOf(s), resultLabel(s)) : "";
  $("detail-state").textContent = !s.updated_by ? (s.reviewed ? tr("Geprüft", "Reviewed") : tr("Entwurf", "Draft")) : s.reviewed ? tr(`Geprüft von ${s.reviewed_by}, ${moment(s.reviewed_at)}`, `Reviewed by ${s.reviewed_by}, ${moment(s.reviewed_at)}`)
    : tr(`Entwurf, zuletzt geändert von ${s.updated_by}, ${moment(s.updated_at)}`, `Draft, last changed by ${s.updated_by}, ${moment(s.updated_at)}`);
  $("review").hidden = s.reviewed || !edits("action.review");
  $("remove").hidden = !edits("action.delete");
  document.querySelector(".sheet-foot .panel-foot").hidden = $("review").hidden && $("remove").hidden;
  $("ds-panel").hidden = !state.schema.dataset_fields.length;
  $("doc-panel").hidden = !state.schema.chapters.length;
  $("detail-docsi").hidden = !s.values.docsi;
  $("detail-docsi").href = s.values.docsi || "#";
  $("detail-export").href = api.exportUrl(s);
  $("detail-pdf").href = api.pdfUrl(s);
}

/** Factsheet neu zeichnen. Der offene Abschnitt bleibt offen, editing ist der Abschnitt im Bearbeiten */
function renderSheet() {
  const open = $("sheet-fields").querySelector("details.section[open]")?.dataset.section ?? "";
  $("sheet-fields").innerHTML = sheetHtml(current, editing, open);
  fitTextareas($("sheet-fields"));
  dirty.sheet = false;
}

function edit(section) {
  if (dirty.sheet) { $("sheet-msg").innerHTML = errorHtml(tr("Bitte die Änderungen zuerst speichern oder abbrechen.", "Please save or cancel your changes first.")); return; }
  const before = editing || section;
  editing = section;
  forget();
  $("sheet-msg").textContent = "";
  renderSheet();
  const box = $("sheet-fields").querySelector(`[data-section="${before}"]`);
  box.open = true;
  (section ? box.querySelector(".section-body input, .section-body select, .section-body textarea") : box.querySelector("summary"))?.focus();
}

/** Lücken bei Daten und Paketen bleiben am Reiter sichtbar, auch wenn er zu ist */
function renderNotes() {
  const gaps = bought(current) ? [] : [state.schema.dataset_fields.length && !current.test_datasets && tr("Testdatensatz fehlt", "Test data set missing"), reads("area.sbom") && !current.packages && tr("SBOM fehlt", "SBOM missing")].filter(Boolean);
  $("tab-data-note").textContent = gaps.join(", ");
  $("tab-data-note").hidden = !gaps.length;
}

function renderChapters() {
  const groups = Object.groupBy ? Object.groupBy(state.schema.chapters, (c) => c.group)
    : state.schema.chapters.reduce((all, c) => { (all[c.group] ??= []).push(c); return all; }, {});
  $("chapters").innerHTML = Object.entries(groups).map(([group, chapters]) => `<div class="chapter-group"><span class="label">${esc(group)}</span>
    ${chapters.map((c) => `<button type="button" data-chapter="${c.id}" aria-pressed="${c.id === chapter}" title="${esc(c.original)}">
      <span class="mono">${c.id}</span> ${esc(word(c.title))}<span class="dot ${current.chapters.includes(c.id) ? "filled" : ""}">${current.chapters.includes(c.id) ? tr("ausgefüllt", "filled in") : tr("leer", "empty")}</span></button>`).join("")}</div>`).join("");
}

function renderChapter() {
  if (!chapter) return;
  const c = state.schema.chapters.find((x) => x.id === chapter), doc = current.documentation[chapter];
  $("chapter-title").textContent = `${c.id} ${c.title}`;
  $("chapter-text").value = doc?.text ?? "";
  $("chapter-state").textContent = doc ? `Version ${doc.version}, ${doc.user}, ${moment(doc.at)}` : tr("Noch nichts eingetragen.", "Nothing entered yet.");
  $("chapter-about").innerHTML = aboutHtml(doc?.text, c.editable);
  $("chapter-versions").hidden = !doc || doc.version < 2;
  $("chapter-old").innerHTML = "";
  $("chapter-msg").textContent = "";
  renderAuto();
  clearEvidence();
  renderEvidence(current, chapter);
  $("chapter-text").readOnly = !c.editable;
  $("chapter-save").hidden = $("chapter-reset").hidden = !c.editable;
  $("chapter-template").hidden = !c.editable || !c.template || !!doc?.text;
  dirty.chapter = false;
}

/** Kapitel A1 ist die Tabelle mit den Tatbeständen, das Textfeld darunter ist dort nur für Ergänzungen */
function renderAuto() {
  const table = chapter === "A1" && state.schema.criteria_fields.length > 0;
  $("criteria-form").hidden = !table;
  $("chapter-more").hidden = !table;
  if (!table || dirty.criteria) return;       // Eingaben nicht verlieren, wenn etwas anderes gespeichert wird
  renderCriteria(current);
  fitTextareas($("criteria-rows"));
}

function renderHistory() {
  $("history").innerHTML = current.history.map((h) => `<li><strong>${esc(word(h.action))}</strong>${h.detail ? `: ${esc(word(h.detail))}` : ""}
    <span class="sub">${esc(h.user)}, ${moment(h.at)}</span></li>`).join("");
}

function accept(system) {
  current = system;
  onChange(system);
  renderHead();
  renderNotes();
  hideEmptyTabs();
  renderChapters();
  renderAuto();
  renderEvidence(system, chapter);
  renderDatasets(system);
  if (reads("source.name") && reads("source.systems")) renderUsed(system);
  if (reads("area.standards")) renderStandards(system);
  if (reads("area.sbom")) renderSboms(system);
  if (reads("area.vcio")) renderAssessment(system);
  if (reads("area.risks")) renderRisks(system);
  if (reads("area.marketing")) renderMarketing(system); else renderShots(system);
  renderHistory();
}

async function run(msg, action, done) {
  $(msg).textContent = "";
  try {
    accept(await action());
    done();
    $(msg).textContent = tr("Gespeichert.", "Saved.");
  } catch (err) {
    $(msg).innerHTML = errorHtml(err.message);
  }
}

export async function openDetail(id) {
  const system = await api.system(id);
  current = system;
  chapter = state.schema.chapters[0]?.id;
  $("sheet-msg").textContent = "";
  $("remove-confirm").hidden = true;
  editing = "";
  forget();
  $("sheet-fields").innerHTML = "";        // sonst bliebe der Abschnitt der vorigen Anwendung offen
  $("detail").hidden = false;      // vor dem Füllen, sonst ist die Höhe der Textfelder 0
  accept(system);
  showTab("sheet");
  renderSheet();
  renderChapter();
}

export function initDetail(changed, removed) {
  onChange = changed;
  const afterCheck = () => { if (dirty.sheet) showResult(current.values); else renderSheet(); };
  initCriteria(() => current, () => dirty.sheet || dirty.criteria, (system) => { accept(system); afterCheck(); });
  $("criteria-form").addEventListener("input", () => { dirty.criteria = true; });
  $("criteria-form").addEventListener("submit", (e) => {
    e.preventDefault();
    run("criteria-msg", async () => { const saved = await api.update(current, readFields($("criteria-form"))); dirty.criteria = false; return saved; }, afterCheck);
  });
  initTabs((pane) => { fitTextareas(pane); $("detail").classList.toggle("no-shots", pane.id === "pane-marketing"); });      // dort sind die Bilder ohnehin zu sehen
  initSections($("sheet-fields"));
  initAssist(() => current, (system) => { accept(system); renderSheet(); }, () => dirty.sheet);
  $("sheet").addEventListener("click", (e) => {
    const section = e.target.dataset.editSection;
    if (section) edit(section);
    if ("cancelEdit" in e.target.dataset) { dirty.sheet = false; edit(""); }
    if (e.target.id !== "criteria-open") return;
    showTab("docs");
    if (chapter !== "A1") $("chapters").querySelector('[data-chapter="A1"]').click();
    $("chapter-title").scrollIntoView();
    $("chapter-title").focus({ preventScroll: true });
  });
  initDatasets(accept);
  initEvidence(accept);
  initSboms(accept);
  initAssessment(accept);
  initRisks(accept);
  initMeasures(accept);
  initMarketing(accept);
  $("history-all").addEventListener("click", () => { showTrailOf(current); location.hash = "verwaltung"; });
  initShots(() => { showTab("marketing", true); $("mk-image-add").focus(); });
  $("sheet").addEventListener("input", (e) => { if (!e.target.closest(".assist")) dirty.sheet = true; });      // Stichpunkte an die KI gehören nicht zum Factsheet
  $("sheet").addEventListener("submit", (e) => {
    e.preventDefault();
    if (!editing) return;
    run("sheet-msg", () => api.update(current, readFields($("sheet")), takenDrafts()), () => { dirty.sheet = false; edit(""); });
  });
  $("review").addEventListener("click", () => {
    if (dirty.sheet) { $("sheet-msg").innerHTML = errorHtml(tr("Bitte das Factsheet zuerst speichern.", "Please save the factsheet first.")); return; }
    run("sheet-msg", () => api.review(current), () => {});
  });
  $("remove").addEventListener("click", () => { $("remove-confirm").hidden = false; });
  $("remove-cancel").addEventListener("click", () => { $("remove-confirm").hidden = true; });
  $("remove-yes").addEventListener("click", async () => {
    try {
      await api.remove(current);
      discard();
      removed(current.id);
    } catch (err) {
      $("sheet-msg").innerHTML = errorHtml(err.message);
    }
  });
  $("chapters").addEventListener("click", (e) => {
    const button = e.target.closest("[data-chapter]");
    if (!button || button.dataset.chapter === chapter) return;
    if (dirty.criteria) { $("criteria-msg").innerHTML = errorHtml(tr("Bitte die Prüfung zuerst speichern.", "Please save the check first.")); return; }
    if (dirty.chapter) { $("chapter-msg").innerHTML = errorHtml(tr("Bitte das Kapitel zuerst speichern oder die Eingabe verwerfen.", "Please save the chapter first or discard your input.")); return; }
    chapter = button.dataset.chapter;
    renderChapters();
    renderChapter();
  });
  $("chapter-text").addEventListener("input", () => { dirty.chapter = true; });
  $("chapter-template").addEventListener("click", () => {
    const text = $("chapter-text"), { template } = state.schema.chapters.find((c) => c.id === chapter);
    text.value = text.value.trim() ? `${text.value.trim()}\n\n${template}` : template;
    dirty.chapter = true;
    $("chapter-template").hidden = true;
    text.focus();
  });
  $("chapter-reset").addEventListener("click", renderChapter);
  $("chapter-form").addEventListener("submit", (e) => {
    e.preventDefault();
    run("chapter-msg", () => api.saveChapter(current, chapter, current.documentation[chapter]?.version ?? 0, $("chapter-text").value), renderChapter);
  });
  $("chapter-versions").addEventListener("click", async () => {
    try {
      const versions = await api.chapterVersions(current, chapter);
      $("chapter-old").innerHTML = versions.slice(1).map((v) => `<details><summary>Version ${v.version}, ${esc(v.user)}, ${moment(v.at)}</summary><pre>${esc(v.text) || "(leer)"}</pre></details>`).join("");
    } catch (err) {
      $("chapter-msg").innerHTML = errorHtml(err.message);
    }
  });
}
