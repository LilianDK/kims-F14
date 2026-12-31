// KI-Hilfe beim Ausfüllen: Text aus Stichpunkten, Einschätzung zum Inhalt, Vorschläge für Risikostufe und Fehlanwendungen.
// Ein Vorschlag steht neben dem Feld und kommt erst mit "Übernehmen" hinein. Gespeichert wird mit dem Abschnitt.
import { $, errorHtml, esc } from "./dom.js";
import { api } from "./api.js";
import { flag } from "./criteria.js";
import { fitTextareas, readFields } from "./fields.js";
import { edits, fieldOf, shown, state } from "./state.js";

const FITS = { ja: "Der Inhalt passt zu diesem Feld.", teilweise: "Der Inhalt passt nur teilweise zu diesem Feld.", nein: "Der Inhalt passt nicht zu diesem Feld." };
const SENT = ["domain", "goal", "capability", "misuse", "stakeholder"];      // ungespeicherte Eingaben, die die KI mitbekommt
const talks = new Map();       // Gespräch je Feld: {open, notes, wish, found, busy, error}
const taken = new Map();       // übernommene Vorschläge je Feld: {id, model, text}
let current = () => null;

export const takenDrafts = () => Object.fromEntries([...taken].map(([key, t]) => [key, t.id]));
export function forget() { talks.clear(); taken.clear(); }

const keysOf = (key) => (key === "risk" ? ["risk", "risk_reason"] : [key]);
const inputOf = (key) => $("sheet").elements[key];
const written = (key) => JSON.stringify(keysOf(key).map((k) => inputOf(k)?.value ?? ""));
const mayEdit = (key) => edits("action.generate") && keysOf(key).every((k) => fieldOf(k)?.editable) && ["domain", "goal", "capability"].every((k) => fieldOf(k));

/** Kennzeichnung beim Lesen, mit Knopf zum Bestätigen */
export function originHtml(key, system) {
  const origin = system.ai[key];
  if (!origin) return "";
  const confirm = origin.origin === "ki" && edits("action.confirm") && keysOf(key).every((k) => fieldOf(k)?.editable);
  return `<div class="cell-foot">${flag(origin)}${confirm ? `<button type="button" class="ghost" data-confirm-field="${key}" aria-label="${esc(fieldOf(key).label)}: KI-Text bestätigen">Bestätigen</button>` : ""}</div>`;
}

/** Knöpfe und Gespräch unter dem Eingabefeld */
export function assistHtml(f, system) {
  if (!f.assist) return "";
  return `<div data-origin="${f.key}">${flag(system.ai[f.key])}</div>${mayEdit(f.key) ? `<div class="assist" data-assist="${f.key}">${talkHtml(f)}</div>` : ""}`;
}

const list = (items) => `<ul>${items.map((q) => `<li>${esc(q)}</li>`).join("")}</ul>`;

function foundHtml(f, talk) {
  const { found } = talk, id = `a-${f.key}`;
  const judged = found.fits ? `<p><strong>${FITS[found.fits]}</strong> ${esc(found.comment)}</p>` : "";
  const questions = found.questions?.length ? `<p class="label-text">${f.assist === "risk" ? "Das fehlt für eine sichere Einstufung:" : "Rückfragen der KI:"}</p>${list(found.questions)}` : "";
  if (found.items) {
    return `<fieldset class="assist-items"><legend>Vorschläge, passende ankreuzen</legend>${found.items.map((t, i) => `<label><input type="checkbox" value="${i}"> <span>${esc(t)}</span></label>`).join("")}</fieldset>
      <div class="assist-bar"><button type="button" class="primary" data-ask="take">Ausgewählte übernehmen</button><button type="button" class="ghost" data-ask="drop">Verwerfen</button></div>`;
  }
  if (!found.values) return judged + questions;
  const text = f.assist === "risk" ? `<p><strong>${esc(shown(f, found.values.risk) || "Offen")}</strong></p><p class="read">${esc(found.values.risk_reason)}</p>` : `<p class="read">${esc(found.values[f.key])}</p>`;
  return `<p class="label-text">Vorschlag der KI</p>${text}${judged}${questions}
    <div class="assist-bar"><button type="button" class="primary" data-ask="take">Übernehmen</button><button type="button" class="ghost" data-ask="drop">Verwerfen</button></div>
    <label for="${id}-wish">Was soll anders werden? Hier kannst du auch die Rückfragen beantworten.</label><textarea class="input" id="${id}-wish" data-talk="wish" rows="2" maxlength="4000">${esc(talk.wish)}</textarea>
    <button type="button" class="secondary" data-ask="write">Neuer Vorschlag</button>`;
}

function talkHtml(f) {
  const talk = talks.get(f.key) ?? {}, off = state.schema.ai ? "" : "disabled", id = `a-${f.key}`;
  const button = (ask, label, more = "") => `<button type="button" class="secondary" data-ask="${ask}" ${off || (talk.busy ? "disabled" : "")} ${more}>${label}</button>`;
  const bar = f.assist === "text" ? button("open", "Mit KI schreiben", `aria-expanded="${!!talk.open}"`) + button("check", "Passt der Inhalt?")
    : button("write", f.assist === "risk" ? "Mit KI vorschlagen" : "KI-Vorschläge");
  const notes = talk.open ? `<label for="${id}-notes">Stichpunkte, gern ganz grob</label><textarea class="input" id="${id}-notes" data-talk="notes" rows="3" maxlength="4000">${esc(talk.notes)}</textarea>${button("write", "Text vorschlagen")}` : "";
  return `<div class="assist-bar">${bar}${off ? '<span class="sub">Es ist noch kein Sprachmodell eingerichtet.</span>' : ""}</div>${notes}
    <div role="status">${talk.busy ? "Die KI schreibt. Das kann einige Minuten dauern …" : talk.error ? errorHtml(talk.error) : talk.said ? esc(talk.said) : ""}</div>
    ${talk.found && !talk.busy ? `<div class="assist-found" tabindex="-1">${foundHtml(f, talk)}</div>` : ""}`;
}

function draw(key, focus = "") {
  const box = $("sheet").querySelector(`[data-assist="${key}"]`);
  if (!box) return;       // Abschnitt inzwischen geschlossen
  box.innerHTML = talkHtml(fieldOf(key));
  fitTextareas(box);
  if (focus) box.querySelector(focus)?.focus();
}

/** Kennzeichnung, solange noch nicht gespeichert ist: Wer den KI-Text ändert, übernimmt ihn */
function relabel(key) {
  const label = $("sheet").querySelector(`[data-origin="${key}"]`), system = current(), draft = taken.get(key), now = written(key);
  if (!label) return;
  const saved = JSON.stringify(keysOf(key).map((k) => system.values[k] ?? ""));
  const kind = now === saved ? "" : draft?.text === now ? "ki" : draft || system.ai[key] ? "mensch" : "";
  const empty = keysOf(key).every((k) => !inputOf(k)?.value);
  label.innerHTML = empty ? "" : !kind ? (now === saved ? flag(system.ai[key]) : "")
    : `<div class="origin"><span class="flag ${kind === "ki" ? "flag-ai" : "flag-human"}">${kind === "ki" ? "KI-generiert" : "Human Control"}</span> <span class="sub">noch nicht gespeichert</span></div>`;
}

function take(key) {
  const { found } = talks.get(key), box = $("sheet").querySelector(`[data-assist="${key}"]`);
  let values = found.values;
  if (found.items) {
    const chosen = [...box.querySelectorAll(".assist-items :checked")].map((c) => found.items[c.value]);
    if (!chosen.length) { talks.get(key).error = "Bitte mindestens einen Vorschlag ankreuzen."; draw(key, ".assist-items input"); return; }
    values = { [key]: [inputOf(key).value.trim(), ...chosen].filter(Boolean).join("\n") };
  }
  for (const [k, text] of Object.entries(values)) inputOf(k).value = text;
  taken.set(key, { id: found.id, text: written(key) });
  talks.set(key, { said: "Übernommen. Bitte prüfen und speichern." });
  keysOf(key).forEach((k) => inputOf(k).dispatchEvent(new Event("input", { bubbles: true })));
  fitTextareas(box.closest(".section"));
  draw(key);
  inputOf(key).focus();
}

async function ask(key, mode) {
  const system = current(), talk = talks.get(key) ?? {}, entered = readFields($("sheet"));
  const values = Object.fromEntries(SENT.filter((k) => k in entered && fieldOf(k)?.editable).map((k) => [k, entered[k]]));
  const again = mode === "write" && talk.found?.values;
  const draft = !again ? "" : key === "risk" ? `${shown(fieldOf(key), again.risk) || "Offen"}. ${again.risk_reason}` : again[key];
  talks.set(key, { ...talk, busy: true, error: "", said: "" });
  draw(key);
  let next;
  try {
    const found = await api.assist(system, key, { mode, notes: talk.notes ?? "", draft, wish: again ? talk.wish ?? "" : "", values });
    next = { ...talk, found, wish: "", busy: false, error: "", said: "" };
  } catch (err) {
    next = { ...talk, busy: false, error: err.message, said: "" };
  }
  if (current().id !== system.id || !talks.has(key)) return;       // andere Anwendung geöffnet oder abgebrochen
  talks.set(key, next);
  draw(key, next.error ? `[data-ask="${mode}"]` : ".assist-found");
}

/** find liefert die Anwendung, done übernimmt den neuen Stand, unsaved ob es Eingaben gibt */
export function initAssist(find, done, unsaved) {
  current = find;
  $("sheet").addEventListener("input", (e) => {
    const box = e.target.closest("[data-assist]");
    if (box) { if (e.target.dataset.talk) talks.set(box.dataset.assist, { ...talks.get(box.dataset.assist), [e.target.dataset.talk]: e.target.value }); return; }
    const key = e.target.name === "risk_reason" ? "risk" : e.target.name;
    if (key && fieldOf(key)?.assist) relabel(key);
  });
  $("sheet").addEventListener("click", async (e) => {
    const { ask: action, confirmField } = e.target.dataset;
    if (confirmField) {
      if (unsaved()) { $("sheet-msg").innerHTML = errorHtml("Bitte zuerst speichern."); return; }
      try { done(await api.confirmField(find(), confirmField)); $("sheet-msg").textContent = "Bestätigt."; } catch (err) { $("sheet-msg").innerHTML = errorHtml(err.message); }
      return;
    }
    if (!action) return;
    const key = e.target.closest("[data-assist]").dataset.assist, talk = talks.get(key) ?? {};
    if (action === "open") { talks.set(key, { ...talk, open: !talk.open }); draw(key, talk.open ? '[data-ask="open"]' : '[data-talk="notes"]'); }
    if (action === "drop") { talks.set(key, { open: talk.open, notes: talk.notes }); draw(key, "[data-ask]"); }
    if (action === "take") take(key);
    if (action === "write" || action === "check") ask(key, action);
  });
}
