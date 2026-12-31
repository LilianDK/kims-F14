// Marketing Material einer KI-Anwendung: Folie und Zweiseiter aus dem Factsheet, je auf Deutsch und Englisch, mit Herkunft jedes Teils, dazu Bilder, Dateien und Links
import { $, errorHtml, esc, moment } from "./dom.js";
import { api } from "./api.js";
import { fitTextareas } from "./fields.js";
import { renderShots } from "./shots.js";
import { edits, state } from "./state.js";
import { aboutHtml } from "./twolang.js";
import { lang as uiLanguage, tr, word } from "./lang.js";

let current = null, editing = "", changed = false, draft = null, busy = "", chosen = "", preview = null, done = () => {};
const may = () => edits("area.marketing");
const all = () => [...current.marketing.slide.parts, ...current.marketing.slide.leaflet];
const partOf = (key) => all().find((p) => p.key === key);
/** Folie und Zweiseiter haben je eigene Stellen für Meldung, Editor und Herkunft */
const at = (name, key) => $(name + (current.marketing.slide.leaflet.some((p) => p.key === key) ? "-2" : ""));
const wordsOf = (text) => text.trim().split(/\s+/).filter(Boolean).length;

export const marketingDirty = () => changed;
export const discardMarketing = () => { editing = ""; changed = false; draft = null; busy = ""; };

// ---------- Vorschau, so wie die Dateien ----------
/** Schriftgröße für alle drei Teile, nach dem längsten Text */
const sizeOf = (parts) => { const most = Math.max(0, ...parts.map((p) => p.text.length)); return ["big", "middle", "small", "tiny"][[250, 400, 550].filter((n) => most > n).length]; };
/** Text in der Sprache der Vorschau, nicht der Oberfläche */
const own = (de, en) => (preview.lang === "en" ? en : de);
const markHtml = (p) => (p.origin === "ki" ? `<span class="slide-mark">${own("KI-generiert", "AI-generated")}</span>` : "");

const slideHtml = ({ name, slide }) => `<div class="slide-frame" lang="${preview.lang}"><article class="slide slide-${sizeOf(slide)}" aria-label="${own("Folie zu", "Slide for")} ${esc(name)}"><h3>${esc(name)}</h3>
  <div class="slide-parts">${slide.map((p) => `<section><h4>${esc(p.title)}</h4><p class="${p.text ? "" : "open"}">${esc(p.text) || own("Noch offen", "Still open")}</p>${markHtml(p)}</section>`).join("")}</div></article></div>`;

const block = (p, rows = []) => `<section><h4>${esc(p.title)}</h4>${p.text ? `<p>${esc(p.text)}</p>` : ""}${rows.map(([k, v]) => `<p class="fact">${esc(k)}: ${esc(v)}</p>`).join("")}${p.key ? markHtml(p) : ""}</section>`;
const pictureHtml = (m) => (m ? `<img src="${esc(api.materialUrl(current, m))}" alt="${esc(m.alt || m.title)}" loading="lazy">` : "");

function leafletHtml({ leaflet: page }) {
  const { parts: p, images, trust, state: stand } = page, list = (item) => item.items.map((t) => `<li>${esc(t)}</li>`).join("");
  const half = [p.example && block(p.example), p.roles && block(p.roles), (p.status || stand.rows.length) && block(p.status ?? stand, stand.rows), p.contact && block(p.contact), trust.rows.length && block(trust, trust.rows)].filter(Boolean);
  const sheet = (n, inner) => `<article class="sheet" aria-label="${own("Seite", "Page")} ${n}">${inner}<footer>${esc(page.foot)}<span>${n} / 2</span></footer></article>`;
  return `<div class="sheets" lang="${preview.lang}">${sheet(1, `<h3>${esc(page.name)}</h3>${p.message ? `<p class="sheet-message">${esc(p.message.text)}</p>${markHtml(p.message)}` : ""}${pictureHtml(images[0])}
    <div class="sheet-row">${[p.audience, p.complication, p.solution].filter(Boolean).map((x) => block(x)).join("")}</div>${p.benefit ? `<section class="sheet-band"><h4>${esc(p.benefit.title)}</h4><ul>${list(p.benefit)}</ul>${markHtml(p.benefit)}</section>` : ""}`)}
  ${sheet(2, `${p.steps ? `<h4 class="sheet-steps-title">${esc(p.steps.title)}</h4><ol class="sheet-steps">${list(p.steps)}</ol>${markHtml(p.steps)}` : ""}${pictureHtml(images[1])}<div class="sheet-row sheet-halves">${half.join("")}</div>`)}</div>`;
}

const names = (keys) => keys.map((k) => esc(word(partOf(k)?.title ?? ""))).join(", ");

/** Vorschau in der gewählten Sprache holen. Die alte bleibt stehen, bis die neue da ist. */
async function drawPreview() {
  const { id } = current, lang = chosen || uiLanguage;
  for (const b of document.querySelectorAll("[data-mk-lang]")) b.setAttribute("aria-pressed", b.dataset.mkLang === lang);
  for (const a of document.querySelectorAll("[data-mk-file]")) a.href = api.marketingUrl(current, a.dataset.mkFile, lang);
  if (preview?.id !== id) $("mk-slide").innerHTML = $("mk-leaflet").innerHTML = "";
  let found;
  try { found = await api.marketing(current, lang); } catch (err) { $("mk-slide").innerHTML = errorHtml(err.message); return; }
  if (current.id !== id || lang !== (chosen || uiLanguage)) return;
  preview = { ...found, id };
  $("mk-slide").innerHTML = found.slide.length ? slideHtml(found) : tr('<p class="hint">Die Rolle darf die Felder hinter der Folie nicht lesen.</p>', '<p class="hint">Your role may not read the fields behind the slide.</p>');
  $("mk-leaflet").innerHTML = leafletHtml(found);
  const waiting = names(found.pending);

  $("mk-pending").innerHTML = found.pending.length ? `<p class="stale">${tr(`Übersetzung ausstehend, steht noch in der anderen Sprache: ${waiting}`, `Translation pending, still in the other language: ${waiting}`)}</p>` : "";
  $("mk-pending-2").innerHTML = $("mk-pending").innerHTML + (found.leaflet.open.length ? `<p class="hint">${tr("Noch offen und deshalb nicht auf dem Zweiseiter:", "Still open and therefore not on the leaflet:")} ${names(found.leaflet.open)}</p>` : "");
}

// ---------- Herkunft und Bearbeiten ----------
const FLAGS = { ki: tr('<span class="flag flag-ai">KI-generiert</span>', '<span class="flag flag-ai">AI-generated</span>'), mensch: '<span class="flag flag-human">Human Control</span>' };
const fieldList = (list) => `<ul class="plain-lines">${list.map((f) => `<li><span class="mono">${esc(f.id)}</span> ${esc(word(f.label))}${f.open ? tr(' <span class="open">offen</span>', ' <span class="open">open</span>') : ""}</li>`).join("")}</ul>`;

/** Woher ein Teil kommt, in Worten */
function originHtml(p) {
  const who = p.at ? `<span class="sub">${esc([p.model, p.user].filter(Boolean).join(", "))}${p.model || p.user ? ", " : ""}${moment(p.at)}</span>` : "";
  const stale = p.stale ? tr('<span class="stale">Im Factsheet hat sich seitdem etwas geändert, bitte prüfen.</span>', '<span class="stale">The factsheet has changed since then, please check.</span>') : "";
  const text = { factsheet: tr(`Aus dem Factsheet übernommen, ändert sich von selbst mit.${p.shortened ? tr(" Bei langen Feldern stehen nur die ersten Sätze da.", " For long fields, only the first sentences are used.") : ""}`, `Taken from the factsheet, updates automatically.${p.shortened ? tr(" Bei langen Feldern stehen nur die ersten Sätze da.", " For long fields, only the first sentences are used.") : ""}`), offen: tr("Noch offen.", "Still open."), ki: "", mensch: p.drafted ? tr("Von der KI entworfen, von einem Menschen bestätigt.", "Drafted by the AI, confirmed by a human.") : "" }[p.origin];
  return `<div class="origin">${FLAGS[p.origin] ?? ""} ${text}${who}${stale}</div>`;
}

function lineageHtml(p) {
  const used = p.sources.filter((f) => f.used);
  const from = used.length ? fieldList(used) : p.origin === "mensch" ? tr("von Hand geschrieben", "written by hand") : tr("Dafür gibt es im Factsheet kein eigenes Feld.", "There is no separate field for this in the factsheet.");
  const buttons = !may() || editing ? "" : `<div class="assist-bar">${p.origin === "ki" && edits("action.confirm") ? `<button type="button" class="ghost" data-part-confirm="${p.key}" aria-label="${tr(`${esc(word(p.title))}: KI-Text bestätigen`, `${esc(word(p.title))}: confirm AI text`)}">${tr("Bestätigen", "Confirm")}</button>` : ""}
    <button type="button" class="secondary" data-part-edit="${p.key}" aria-label="${tr(`${esc(word(p.title))} bearbeiten`, `Edit ${esc(word(p.title))}`)}">${tr("Bearbeiten", "Edit")}</button></div>`;
  return `<tr><th scope="row">${esc(word(p.title))}</th><td>${from}</td><td>${originHtml(p)}${aboutHtml(p.text)}${buttons}</td></tr>`;
}

function editorHtml(p) {
  const off = !state.schema.ai, most = p.most;
  const help = !edits("action.generate") || !p.sources.length ? "" : `<div class="assist"><label for="mk-notes">${tr("Wunsch an die KI (freiwillig)", "Request to the AI (optional)")}</label><input id="mk-notes" class="input" maxlength="1000">
    <div class="assist-bar"><button type="button" class="secondary" id="mk-suggest" ${off || busy ? "disabled" : ""}>${tr("Mit KI vorschlagen", "Suggest with AI")}</button>${off ? tr('<span class="sub">Es ist noch kein Sprachmodell eingerichtet.</span>', '<span class="sub">No language model has been set up yet.</span>') : ""}</div>
    <p class="hint">${tr("Die KI bekommt:", "The AI receives:")} ${p.sources.map((f) => `${esc(f.id)} ${esc(word(f.label))}`).join(", ")}.</p>
    <div role="status">${busy ? tr("Die KI schreibt. Das kann einige Minuten dauern …", "The AI is writing. This can take a few minutes …") : draft?.questions?.length ? tr(`Rückfragen der KI: ${draft.questions.map(esc).join(" ")}`, `Questions from the AI: ${draft.questions.map(esc).join(" ")}`) : ""}</div></div>`;
  return `<form id="mk-form" class="mk-editor"><label for="mk-text">${esc(word(p.title))}</label>
    <textarea id="mk-text" class="input" rows="4" maxlength="800">${esc(draft?.text ?? p.text)}</textarea><p id="mk-words" class="sub"></p>${draft ? "" : aboutHtml(p.text, true)}${help}
    <div class="panel-foot">${p.automatic && p.origin !== "factsheet" ? tr('<button type="button" class="ghost" id="mk-auto">Wieder aus dem Factsheet übernehmen</button>', '<button type="button" class="ghost" id="mk-auto">Take from the factsheet again</button>') : ""}<span class="spacer"></span>
      <button type="button" class="ghost" id="mk-cancel">${tr("Abbrechen", "Cancel")}</button><button type="submit" class="primary">${tr("Speichern", "Save")}</button></div><p class="hint">${tr(`Höchstens ${most} Wörter, sonst reicht der Platz nicht.`, `At most ${most} words, otherwise there is not enough space.`)}${p.lines ? tr(` ${p.lines} Punkte, je Zeile einer.`, ` ${p.lines} points, one per line.`) : ""}</p></form>`;
}

function count() {
  const n = wordsOf($("mk-text").value), { most } = partOf(editing);
  $("mk-words").textContent = tr(`${n} von höchstens ${most} Wörtern${n > most ? tr(", bitte kürzen", ", please shorten") : ""}`, `${n} of at most ${most} words${n > most ? tr(", bitte kürzen", ", please shorten") : ""}`);
  $("mk-words").classList.toggle("warn-text", n > most);
}

function drawTexts() {
  for (const [no, parts] of [["", current.marketing.slide.parts], ["-2", current.marketing.slide.leaflet]]) {
    $(`mk-lineage${no}`).innerHTML = parts.map(lineageHtml).join("");
    $(`mk-lineage${no}`).closest("div").hidden = !parts.length;
    $(`mk-editor${no}`).innerHTML = "";
  }
  if (!editing || !partOf(editing)) return;
  at("mk-editor", editing).innerHTML = editorHtml(partOf(editing));
  count();
  fitTextareas(at("mk-editor", editing));
}

// ---------- Bilder, Dateien, Links ----------
const size = (n) => (n >= 1048576 ? `${(n / 1048576).toFixed(1).replace(".", ",")} MB` : `${Math.max(1, Math.round(n / 1024))} KB`);

function materialHtml(m, n) {
  const about = `<span class="sub">${esc([m.kind === "link" ? m.url : `${m.name}, ${size(m.size)}`, m.user, moment(m.at)].filter(Boolean).join(", "))}</span>`;
  const title = m.kind === "image" ? `<strong>${esc(word(m.title))}</strong>` : `<a href="${esc(m.kind === "link" ? m.url : api.materialUrl(current, m))}" ${m.kind === "link" ? 'target="_blank" rel="noopener noreferrer"' : "download"}>${esc(word(m.title))}</a>`;
  return `<li class="material">${m.kind === "image" ? `<button type="button" class="thumb" data-shot="${esc(m.id)}" aria-label="${tr(`${esc(word(m.title))} groß ansehen`, `View ${esc(word(m.title))} enlarged`)}"><img src="${esc(api.materialUrl(current, m))}" alt="" loading="lazy"></button>` : ""}
    <div><div>${title}${m.alt ? `<span class="sub">${esc(m.alt)}</span>` : ""}${about}</div>
    ${may() || m.kind !== "link" ? `<div class="assist-bar">${m.kind === "link" ? "" : `<a class="button" href="${esc(api.materialUrl(current, m))}" download="${esc(m.name)}" aria-label="${tr(`${esc(word(m.title))} herunterladen`, `Download ${esc(word(m.title))}`)}">${tr("Herunterladen", "Download")}</a>`}${!may() ? "" : `${m.kind === "image" && n ? `<button type="button" class="ghost" data-first="${esc(m.id)}" aria-label="${tr(`${esc(word(m.title))} an den Anfang stellen`, `Move ${esc(word(m.title))} to the front`)}">${tr("An den Anfang", "To the front")}</button>` : ""}<button type="button" class="ghost" data-about="${esc(m.id)}" aria-label="${tr(`${esc(word(m.title))} beschriften`, `Add caption: ${esc(word(m.title))}`)}">${tr("Beschriften", "Add caption")}</button>
      <button type="button" class="ghost" data-drop="${esc(m.id)}" aria-label="${tr(`${esc(word(m.title))} entfernen`, `Remove ${esc(word(m.title))}`)}">${tr("Entfernen", "Remove")}</button>`}</div>` : ""}</div></li>`;
}

function drawMaterials() {
  const images = current.marketing.materials.filter((m) => m.kind === "image"), files = current.marketing.materials.filter((m) => m.kind !== "image");
  $("mk-images").innerHTML = images.map(materialHtml).join("");
  $("mk-files").innerHTML = files.map(materialHtml).join("");
  $("mk-images-none").hidden = images.length > 0;
  $("mk-files-none").hidden = files.length > 0;
}

export function renderMarketing(system) {
  if (current?.id !== system.id) discardMarketing();
  current = system;
  drawTexts();
  drawPreview();
  drawMaterials();
  renderShots(system);
}

/** Aktion ausführen, neuen Stand übernehmen, Meldung in msg */
async function run(msg, action, text) {
  $(msg).textContent = "";
  try {
    const system = await action();
    done(system);
    $(msg).textContent = text;
    return true;
  } catch (err) {
    $(msg).innerHTML = errorHtml(err.message);
    return false;
  }
}

const leave = (key) => { discardMarketing(); drawTexts(); at("mk-lineage", key).querySelector(`[data-part-edit="${key}"]`)?.focus(); };

async function savePart(texts, taken) {
  const key = editing, before = [editing, changed, draft];
  editing = ""; changed = false;
  if (await run(at("mk-msg", key).id, () => api.saveSlide(current, texts, taken), tr("Gespeichert.", "Saved."))) { draft = null; at("mk-lineage", key).querySelector(`[data-part-edit="${key}"]`)?.focus(); } else [editing, changed, draft] = before;
}

async function suggest() {
  const { id } = current, key = editing, notes = $("mk-notes").value, before = $("mk-text").value;
  busy = key; draft = { ...draft, text: before };
  drawTexts();
  let found = null, error = "";
  try { found = await api.suggestPart(current, key, notes); } catch (err) { error = err.message; }
  if (current.id !== id || editing !== key) return;       // inzwischen woanders
  busy = "";
  if (found) { draft = found; changed = true; }
  drawTexts();
  $("mk-notes").value = notes;
  at("mk-msg", key).innerHTML = error ? errorHtml(error) : tr("Vorschlag eingesetzt. Bitte prüfen und speichern.", "Suggestion inserted. Please check and save.");
  $("mk-text").focus();
}

async function upload(input, msg) {
  const files = [...input.files];
  input.value = "";
  for (const file of files) if (!(await run(msg, () => api.addMaterial(current, file), files.length > 1 ? tr(`${files.length} Dateien hochgeladen.`, `${files.length} files uploaded.`) : tr("Hochgeladen.", "Uploaded.")))) return;
}

let about = null;
function openAbout(id) {
  about = current.marketing.materials.find((m) => m.id === id);
  $("mt-title").value = about.title;
  $("mt-alt").value = about.alt;
  $("mt-alt-field").hidden = about.kind === "link";
  $("mt-msg").textContent = "";
  $("mt-dialog").showModal();
}

/** accept übernimmt den neuen Stand der Anwendung */
export function initMarketing(accept) {
  done = accept;
  $("pane-marketing").addEventListener("click", (e) => {
    const button = e.target.closest("button");
    if (!button) return;
    const { partEdit, partConfirm, first, about: label, drop } = button.dataset;
    if (partEdit) { editing = partEdit; at("mk-msg", editing).textContent = ""; drawTexts(); $("mk-text").focus(); }
    if (partConfirm) run(at("mk-msg", partConfirm).id, () => api.confirmPart(current, partConfirm), tr("Bestätigt.", "Confirmed."));
    if (button.dataset.mkLang) { chosen = button.dataset.mkLang; drawPreview(); }
    if (button.id === "mk-cancel") leave(editing);
    if (button.id === "mk-suggest") suggest();
    if (button.id === "mk-auto") savePart({ [editing]: "" }, {});
    if (button.id === "mk-image-add") $("mk-image-file").click();
    if (button.id === "mk-file-add") $("mk-file-file").click();
    if (label) openAbout(label);
    if (first || drop) {
      const m = current.marketing.materials.find((x) => x.id === (first || drop)), msg = m.kind === "image" ? "mk-images-msg" : "mk-files-msg";
      if (first) run(msg, () => api.changeMaterial(current, m, m.title, m.alt, true), tr("Steht jetzt am Anfang.", "Now at the front."));
      else if (button.textContent === tr("Entfernen", "Remove")) button.textContent = tr("Endgültig entfernen", "Remove permanently");       // erst der zweite Klick löscht
      else run(msg, () => api.removeMaterial(current, m), tr("Entfernt.", "Removed."));
    }
  });
  for (const editor of [$("mk-editor"), $("mk-editor-2")]) {
    editor.addEventListener("input", (e) => { if (e.target.id === "mk-text") { changed = true; count(); } });
    editor.addEventListener("submit", (e) => { e.preventDefault(); savePart({ [editing]: $("mk-text").value }, draft?.id ? { [editing]: draft.id } : {}); });
  }
  $("mk-image-file").addEventListener("change", (e) => upload(e.target, "mk-images-msg"));
  $("mk-file-file").addEventListener("change", (e) => upload(e.target, "mk-files-msg"));
  $("mk-link-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    if (await run("mk-files-msg", () => api.addLink(current, $("mk-link-title").value, $("mk-link-url").value), tr("Link hinzugefügt.", "Link added."))) e.target.reset();
  });
  $("mt-dialog").querySelectorAll("[data-close]").forEach((b) => b.addEventListener("click", () => $("mt-dialog").close()));
  $("mt-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    if (await run("mt-msg", () => api.changeMaterial(current, about, $("mt-title").value, $("mt-alt").value, false), "")) $("mt-dialog").close();
  });
}
