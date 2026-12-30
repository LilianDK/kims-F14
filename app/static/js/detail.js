// Detailseite einer KI-Anwendung: links das Factsheet, rechts Dokumentation und Verlauf
import { $, errorHtml, esc, moment, riskTag } from "./dom.js";
import { api } from "./api.js";
import { initCriteria, renderCriteria, showResult } from "./criteria.js";
import { fieldsHtml, fitTextareas, readFields } from "./fields.js";
import { initDatasets, renderDatasets } from "./datasets.js";
import { renderStandards } from "./standards.js";
import { renderUsed } from "./sources.js";
import { initSboms, renderSboms } from "./packages.js";
import { assessmentDirty, discardAssessment, initAssessment, renderAssessment } from "./vcio.js";
import { initMeasures } from "./measures.js";
import { discardRisks, initRisks, renderRisks, risksDirty } from "./risks.js";
import { classified, edits, reads, resultLabel, resultOf, state } from "./state.js";

let current = null, chapter = "A1", onChange = () => {};
const dirty = { sheet: false, chapter: false, criteria: false };

export const hasUnsaved = () => dirty.sheet || dirty.chapter || dirty.criteria || assessmentDirty() || risksDirty();
export const discard = () => { dirty.sheet = dirty.chapter = dirty.criteria = false; discardAssessment(); discardRisks(); };

function renderHead() {
  const s = current;
  $("detail-number").textContent = s.number;
  $("detail-title").textContent = s.values.name;
  $("detail-risk").innerHTML = classified() ? riskTag(resultOf(s), resultLabel(s)) : "";
  $("detail-state").textContent = !s.updated_by ? (s.reviewed ? "Geprüft" : "Entwurf") : s.reviewed ? `Geprüft von ${s.reviewed_by}, ${moment(s.reviewed_at)}`
    : `Entwurf, zuletzt geändert von ${s.updated_by}, ${moment(s.updated_at)}`;
  $("review").hidden = s.reviewed || !edits("action.review");
  $("remove").hidden = !edits("action.delete");
  $("sheet-save").hidden = !state.schema.fields.some((f) => f.editable);
  document.querySelector(".sheet-foot .panel-foot").hidden = ["review", "remove", "sheet-save"].every((id) => $(id).hidden);
  $("ds-panel").hidden = !state.schema.dataset_fields.length;
  $("doc-panel").hidden = !state.schema.chapters.length;
  $("detail-docsi").hidden = !s.values.docsi;
  $("detail-docsi").href = s.values.docsi || "#";
  $("detail-export").href = api.exportUrl(s);
  $("detail-pdf").href = api.pdfUrl(s);
}

function renderSheet() {
  $("sheet-fields").innerHTML = fieldsHtml(current.values, current);
  fitTextareas($("sheet-fields"));
  dirty.sheet = false;
}

function renderChapters() {
  const groups = Object.groupBy ? Object.groupBy(state.schema.chapters, (c) => c.group)
    : state.schema.chapters.reduce((all, c) => { (all[c.group] ??= []).push(c); return all; }, {});
  $("chapters").innerHTML = Object.entries(groups).map(([group, chapters]) => `<div class="chapter-group"><span class="label">${esc(group)}</span>
    ${chapters.map((c) => `<button type="button" data-chapter="${c.id}" aria-pressed="${c.id === chapter}" title="${esc(c.original)}">
      <span class="mono">${c.id}</span> ${esc(c.title)}<span class="dot ${current.chapters.includes(c.id) ? "filled" : ""}">${current.chapters.includes(c.id) ? "ausgefüllt" : "leer"}</span></button>`).join("")}</div>`).join("");
}

function renderChapter() {
  if (!chapter) return;
  const c = state.schema.chapters.find((x) => x.id === chapter), doc = current.documentation[chapter];
  $("chapter-title").textContent = `${c.id} ${c.title}`;
  $("chapter-text").value = doc?.text ?? "";
  $("chapter-state").textContent = doc ? `Version ${doc.version}, ${doc.user}, ${moment(doc.at)}` : "Noch nichts eingetragen.";
  $("chapter-versions").hidden = !doc || doc.version < 2;
  $("chapter-old").innerHTML = "";
  $("chapter-msg").textContent = "";
  renderAuto();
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
  $("history").innerHTML = current.history.map((h) => `<li><strong>${esc(h.action)}</strong>${h.detail ? `: ${esc(h.detail)}` : ""}
    <span class="sub">${esc(h.user)}, ${moment(h.at)}</span></li>`).join("");
}

function accept(system) {
  current = system;
  onChange(system);
  renderHead();
  renderChapters();
  renderAuto();
  renderDatasets(system);
  if (reads("source.name") && reads("source.systems")) renderUsed(system);
  if (reads("area.standards")) renderStandards(system);
  if (reads("area.sbom")) renderSboms(system);
  if (reads("area.vcio")) renderAssessment(system);
  if (reads("area.risks")) renderRisks(system);
  renderHistory();
}

async function run(msg, action, done) {
  $(msg).textContent = "";
  try {
    accept(await action());
    done();
    $(msg).textContent = "Gespeichert.";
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
  $("detail").hidden = false;      // vor dem Füllen, sonst ist die Höhe der Textfelder 0
  accept(system);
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
  $("sheet").addEventListener("click", (e) => {
    if (e.target.id !== "criteria-open") return;
    if (chapter !== "A1") $("chapters").querySelector('[data-chapter="A1"]').click();
    $("chapter-title").scrollIntoView();
    $("chapter-title").focus({ preventScroll: true });
  });
  initDatasets(accept);
  initSboms(accept);
  initAssessment(accept);
  initRisks(accept);
  initMeasures(accept);
  $("sheet").addEventListener("input", () => { dirty.sheet = true; });
  $("sheet").addEventListener("submit", (e) => {
    e.preventDefault();
    run("sheet-msg", () => api.update(current, readFields($("sheet"))), renderSheet);
  });
  $("review").addEventListener("click", () => {
    if (dirty.sheet) { $("sheet-msg").innerHTML = errorHtml("Bitte das Factsheet zuerst speichern."); return; }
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
    if (dirty.criteria) { $("criteria-msg").innerHTML = errorHtml("Bitte die Prüfung zuerst speichern."); return; }
    if (dirty.chapter) { $("chapter-msg").innerHTML = errorHtml("Bitte das Kapitel zuerst speichern oder die Eingabe verwerfen."); return; }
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
