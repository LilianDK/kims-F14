// Marketing Material einer KI-Anwendung: Folie aus dem Factsheet mit Herkunft jedes Teils, dazu Bilder, Dateien und Links
import { $, errorHtml, esc, moment } from "./dom.js";
import { api } from "./api.js";
import { fitTextareas } from "./fields.js";
import { renderShots } from "./shots.js";
import { edits, state } from "./state.js";

let current = null, editing = "", changed = false, draft = null, busy = "", done = () => {};
const may = () => edits("area.marketing");
const partOf = (key) => current.marketing.slide.parts.find((p) => p.key === key);
const wordsOf = (text) => text.trim().split(/\s+/).filter(Boolean).length;

export const marketingDirty = () => changed;
export const discardMarketing = () => { editing = ""; changed = false; draft = null; busy = ""; };

// ---------- Folie ----------
/** Schriftgröße für alle drei Teile, nach dem längsten Text */
const sizeOf = (parts) => { const most = Math.max(0, ...parts.map((p) => p.text.length)); return ["big", "middle", "small", "tiny"][[250, 400, 550].filter((n) => most > n).length]; };

const slideHtml = (s, parts) => `<article class="slide slide-${sizeOf(parts)}" aria-label="Folie zu ${esc(s.values.name)}"><h3>${esc(s.values.name)}</h3>
  <div class="slide-parts">${parts.map((p) => `<section><h4>${esc(p.title)}</h4><p class="${p.text ? "" : "open"}">${esc(p.text) || "Noch offen"}</p>${p.origin === "ki" ? '<span class="slide-mark">KI-generiert</span>' : ""}</section>`).join("")}</div></article>`;

const FLAGS = { ki: '<span class="flag flag-ai">KI-generiert</span>', mensch: '<span class="flag flag-human">Human Control</span>' };
const fieldList = (list) => `<ul class="plain-lines">${list.map((f) => `<li><span class="mono">${esc(f.id)}</span> ${esc(f.label)}${f.open ? ' <span class="open">offen</span>' : ""}</li>`).join("")}</ul>`;

/** Woher ein Teil kommt, in Worten */
function originHtml(p) {
  const who = p.at ? `<span class="sub">${esc([p.model, p.user].filter(Boolean).join(", "))}${p.model || p.user ? ", " : ""}${moment(p.at)}</span>` : "";
  const stale = p.stale ? '<span class="stale">Im Factsheet hat sich seitdem etwas geändert, bitte prüfen.</span>' : "";
  const text = { factsheet: `Aus dem Factsheet übernommen, ändert sich von selbst mit.${p.shortened ? " Bei langen Feldern stehen nur die ersten Sätze auf der Folie." : ""}`, offen: "Noch offen.", ki: "", mensch: p.drafted ? "Von der KI entworfen, von einem Menschen bestätigt." : "" }[p.origin];
  return `<div class="origin">${FLAGS[p.origin] ?? ""} ${text}${who}${stale}</div>`;
}

function lineageHtml(p) {
  const used = p.sources.filter((f) => f.used);
  const from = used.length ? fieldList(used) : p.origin === "mensch" ? "von Hand geschrieben" : "Dafür gibt es im Factsheet kein eigenes Feld.";
  const buttons = !may() || editing ? "" : `<div class="assist-bar">${p.origin === "ki" && edits("action.confirm") ? `<button type="button" class="ghost" data-part-confirm="${p.key}" aria-label="${esc(p.title)}: KI-Text bestätigen">Bestätigen</button>` : ""}
    <button type="button" class="secondary" data-part-edit="${p.key}" aria-label="${esc(p.title)} bearbeiten">Bearbeiten</button></div>`;
  return `<tr><th scope="row">${esc(p.title)}</th><td>${from}</td><td>${originHtml(p)}${buttons}</td></tr>`;
}

function editorHtml(p) {
  const off = !state.schema.ai, most = state.schema.materials.slide_words;
  const help = !edits("action.generate") ? "" : `<div class="assist"><label for="mk-notes">Wunsch an die KI (freiwillig)</label><input id="mk-notes" class="input" maxlength="1000">
    <div class="assist-bar"><button type="button" class="secondary" id="mk-suggest" ${off || busy ? "disabled" : ""}>Mit KI vorschlagen</button>${off ? '<span class="sub">Es ist noch kein Sprachmodell eingerichtet.</span>' : ""}</div>
    <p class="hint">Die KI bekommt: ${p.sources.map((f) => `${esc(f.id)} ${esc(f.label)}`).join(", ")}.</p>
    <div role="status">${busy ? "Die KI schreibt. Das kann einige Minuten dauern …" : draft?.questions?.length ? `Rückfragen der KI: ${draft.questions.map(esc).join(" ")}` : ""}</div></div>`;
  return `<form id="mk-form" class="mk-editor"><label for="mk-text">${esc(p.title)}</label>
    <textarea id="mk-text" class="input" rows="4" maxlength="800">${esc(draft?.text ?? p.text)}</textarea><p id="mk-words" class="sub"></p>${help}
    <div class="panel-foot">${p.automatic && p.origin !== "factsheet" ? '<button type="button" class="ghost" id="mk-auto">Wieder aus dem Factsheet übernehmen</button>' : ""}<span class="spacer"></span>
      <button type="button" class="ghost" id="mk-cancel">Abbrechen</button><button type="submit" class="primary">Speichern</button></div><p class="hint">Höchstens ${most} Wörter, sonst passt der Text nicht auf die Folie.</p></form>`;
}

function count() {
  const n = wordsOf($("mk-text").value), most = state.schema.materials.slide_words;
  $("mk-words").textContent = `${n} von höchstens ${most} Wörtern${n > most ? ", bitte kürzen" : ""}`;
  $("mk-words").classList.toggle("warn-text", n > most);
}

function drawSlide() {
  const { parts } = current.marketing.slide;
  $("mk-slide").innerHTML = parts.length ? slideHtml(current, parts) : '<p class="hint">Die Rolle darf die Felder hinter der Folie nicht lesen.</p>';
  $("mk-lineage").innerHTML = parts.map(lineageHtml).join("");
  $("mk-lineage").closest("div").hidden = !parts.length;
  $("mk-editor").innerHTML = editing && partOf(editing) ? editorHtml(partOf(editing)) : "";
  if (editing) { count(); fitTextareas($("mk-editor")); }
  for (const kind of ["odp", "pdf"]) $(`mk-${kind}`).href = api.slideUrl(current, kind);
}

// ---------- Bilder, Dateien, Links ----------
const size = (n) => (n >= 1048576 ? `${(n / 1048576).toFixed(1).replace(".", ",")} MB` : `${Math.max(1, Math.round(n / 1024))} KB`);

function materialHtml(m, n) {
  const about = `<span class="sub">${esc([m.kind === "link" ? m.url : `${m.name}, ${size(m.size)}`, m.user, moment(m.at)].filter(Boolean).join(", "))}</span>`;
  const title = m.kind === "image" ? `<strong>${esc(m.title)}</strong>` : `<a href="${esc(m.kind === "link" ? m.url : api.materialUrl(current, m))}" ${m.kind === "link" ? 'target="_blank" rel="noopener noreferrer"' : "download"}>${esc(m.title)}</a>`;
  return `<li class="material">${m.kind === "image" ? `<button type="button" class="thumb" data-shot="${esc(m.id)}" aria-label="${esc(m.title)} groß ansehen"><img src="${esc(api.materialUrl(current, m))}" alt="" loading="lazy"></button>` : ""}
    <div><div>${title}${m.alt ? `<span class="sub">${esc(m.alt)}</span>` : ""}${about}</div>
    ${may() || m.kind !== "link" ? `<div class="assist-bar">${m.kind === "link" ? "" : `<a class="button" href="${esc(api.materialUrl(current, m))}" download="${esc(m.name)}" aria-label="${esc(m.title)} herunterladen">Herunterladen</a>`}${!may() ? "" : `${m.kind === "image" && n ? `<button type="button" class="ghost" data-first="${esc(m.id)}" aria-label="${esc(m.title)} an den Anfang stellen">An den Anfang</button>` : ""}<button type="button" class="ghost" data-about="${esc(m.id)}" aria-label="${esc(m.title)} beschriften">Beschriften</button>
      <button type="button" class="ghost" data-drop="${esc(m.id)}" aria-label="${esc(m.title)} entfernen">Entfernen</button>`}</div>` : ""}</div></li>`;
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
  drawSlide();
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

const leave = (key) => { discardMarketing(); drawSlide(); $("mk-lineage").querySelector(`[data-part-edit="${key}"]`)?.focus(); };

async function savePart(texts, taken) {
  const key = editing, before = [editing, changed, draft];
  editing = ""; changed = false;
  if (await run("mk-msg", () => api.saveSlide(current, texts, taken), "Gespeichert.")) { draft = null; $("mk-lineage").querySelector(`[data-part-edit="${key}"]`)?.focus(); } else [editing, changed, draft] = before;
}

async function suggest() {
  const { id } = current, key = editing, notes = $("mk-notes").value, before = $("mk-text").value;
  busy = key; draft = { ...draft, text: before };
  drawSlide();
  let found = null, error = "";
  try { found = await api.suggestPart(current, key, notes); } catch (err) { error = err.message; }
  if (current.id !== id || editing !== key) return;       // inzwischen woanders
  busy = "";
  if (found) { draft = found; changed = true; }
  drawSlide();
  $("mk-notes").value = notes;
  $("mk-msg").innerHTML = error ? errorHtml(error) : "Vorschlag eingesetzt. Bitte prüfen und speichern.";
  $("mk-text").focus();
}

async function upload(input, msg) {
  const files = [...input.files];
  input.value = "";
  for (const file of files) if (!(await run(msg, () => api.addMaterial(current, file), files.length > 1 ? `${files.length} Dateien hochgeladen.` : "Hochgeladen."))) return;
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
    if (partEdit) { editing = partEdit; $("mk-msg").textContent = ""; drawSlide(); $("mk-text").focus(); }
    if (partConfirm) run("mk-msg", () => api.confirmPart(current, partConfirm), "Bestätigt.");
    if (button.id === "mk-cancel") leave(editing);
    if (button.id === "mk-suggest") suggest();
    if (button.id === "mk-auto") savePart({ [editing]: "" }, {});
    if (button.id === "mk-image-add") $("mk-image-file").click();
    if (button.id === "mk-file-add") $("mk-file-file").click();
    if (label) openAbout(label);
    if (first || drop) {
      const m = current.marketing.materials.find((x) => x.id === (first || drop)), msg = m.kind === "image" ? "mk-images-msg" : "mk-files-msg";
      if (first) run(msg, () => api.changeMaterial(current, m, m.title, m.alt, true), "Steht jetzt am Anfang.");
      else if (button.textContent === "Entfernen") button.textContent = "Endgültig entfernen";       // erst der zweite Klick löscht
      else run(msg, () => api.removeMaterial(current, m), "Entfernt.");
    }
  });
  $("mk-editor").addEventListener("input", (e) => { if (e.target.id === "mk-text") { changed = true; count(); } });
  $("mk-editor").addEventListener("submit", (e) => { e.preventDefault(); savePart({ [editing]: $("mk-text").value }, draft?.id ? { [editing]: draft.id } : {}); });
  $("mk-image-file").addEventListener("change", (e) => upload(e.target, "mk-images-msg"));
  $("mk-file-file").addEventListener("change", (e) => upload(e.target, "mk-files-msg"));
  $("mk-link-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    if (await run("mk-files-msg", () => api.addLink(current, $("mk-link-title").value, $("mk-link-url").value), "Link hinzugefügt.")) e.target.reset();
  });
  $("mt-dialog").querySelectorAll("[data-close]").forEach((b) => b.addEventListener("click", () => $("mt-dialog").close()));
  $("mt-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    if (await run("mt-msg", () => api.changeMaterial(current, about, $("mt-title").value, $("mt-alt").value, false), "")) $("mt-dialog").close();
  });
}
