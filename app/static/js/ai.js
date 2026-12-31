// Verwaltung, KI und Suche: alle Einstellungen für Sprachmodell, Textsuche, Graph, Antworten und das Protokoll der Fragen
import { $, errorHtml, esc, moment, option } from "./dom.js";
import { api } from "./api.js";
import { renderChatState } from "./chat.js";
import { tr, word } from "./lang.js";
import { state } from "./state.js";

const SERVICES = { llm: [["llm", tr("Verbindung testen", "Test connection")]], search: [["embed", tr("Embeddings testen", "Test embeddings")], ["rerank", tr("Reranker testen", "Test reranker")]] };
let data = null;
const drafts = new Map();           // geänderte, noch nicht gespeicherte Werte, null steht für „Standard“

export const aiDirty = () => drafts.size > 0;
export const discardAi = () => drafts.clear();

const items = () => data.groups.flatMap((g) => g.items);
const valueOf = (s) => (drafts.has(s.key) ? drafts.get(s.key) ?? s.standard : s.value);
/** Wert als Text für die Zeile „Standard“ */
function words(s, value) {
  if (s.kind === "flag") return value ? tr("ja", "yes") : tr("nein", "no");
  if (s.kind === "choice") return s.options.find((o) => o.id === value).label;
  if (s.kind === "multi") return value.map((v) => s.options.find((o) => o.id === v).label).join(", ");
  if (s.kind === "words") return tr("mitgelieferte Liste", "supplied list");
  return typeof value === "number" ? value.toLocaleString(tr("de", "en"), { useGrouping: false }) : value || tr("leer", "empty");
}

function control(s) {
  const id = `ai-${s.key}`, v = valueOf(s), common = `id="${id}" class="input" data-setting="${s.key}" aria-describedby="${id}-hint"`;
  if (s.kind === "flag") return `<select ${common}>${option("true", tr("ja", "yes"), String(v))}${option("false", tr("nein", "no"), String(v))}</select>`;
  if (s.kind === "choice") return `<select ${common}>${s.options.map((o) => option(o.id, o.label, v)).join("")}</select>`;
  if (s.kind === "multi") return `<div class="checks" role="group" aria-label="${esc(word(s.label))}">${s.options.map((o) => `<label><input type="checkbox" data-setting="${s.key}" value="${esc(o.id)}" ${v.includes(o.id) ? "checked" : ""}> ${esc(word(o.label))}</label>`).join("")}</div>`;
  if (s.kind === "words") return `<textarea ${common} rows="4" maxlength="${s.max_length}">${esc(v)}</textarea>`;
  if (s.kind === "secret") return `<input ${common} type="password" autocomplete="new-password" maxlength="4000" value="${esc(drafts.get(s.key) ?? "")}" placeholder="${s.set ? tr("gesetzt, wird nie angezeigt", "set, is never shown") : tr("nicht gesetzt", "not set")}">`;
  if (s.kind === "int" || s.kind === "number") return `<input ${common} type="number" min="${s.least}" max="${s.most}" step="${s.kind === "int" ? 1 : "any"}" value="${v}">`;
  return `<input ${common} type="${s.kind === "url" ? "url" : "text"}" maxlength="${s.max_length}" value="${esc(v)}" ${s.kind === "url" ? 'placeholder="http://server:8000/v1"' : ""}>`;
}

function row(s) {
  const id = `ai-${s.key}`, own = drafts.has(s.key) ? drafts.get(s.key) !== null : s.own, secret = s.kind === "secret";
  const range = s.least === null ? "" : ` ${tr(`Von ${words(s, s.least)} bis ${words(s, s.most)}.`, `From ${words(s, s.least)} to ${words(s, s.most)}.`)}`;
  const standard = secret ? "" : ` ${tr("Standard", "Default")}: ${words(s, s.standard)}.`;
  return `<div class="setting ${drafts.has(s.key) ? "changed" : ""}" data-row="${s.key}">${s.kind === "multi" ? `<span class="label-text setting-name">${esc(word(s.label))}</span>` : `<label class="setting-name" for="${id}">${esc(word(s.label))}</label>`}
    <div><div class="setting-line">${control(s)}${own ? `<button type="button" class="ghost" data-reset="${s.key}" aria-label="${esc(word(s.label))}: ${secret ? tr("Schlüssel entfernen", "remove key") : tr("Standard einsetzen", "restore default")}">${secret ? tr("Entfernen", "Remove") : tr("Standard", "Default")}</button>` : ""}</div>
    <p id="${id}-hint" class="hint">${esc(s.hint + standard + range)}${secret ? ` ${tr("Er gilt nur für die Adresse darüber und verfällt, wenn sie sich ändert.", "It only applies to the address above and expires when that changes.")}` : ""}</p></div></div>`;
}

/** Stand der Übersetzung aller Eingaben */
const textsLine = (t) => tr(`Eingaben auf Deutsch und Englisch: ${t.translated} übersetzt, ${t.pending} ${t.pending === 1 ? "wartet" : "warten"} auf ihre Übersetzung.`, `Entries in German and English: ${t.translated} translated, ${t.pending} waiting for translation.`)
  + (t.refused ? tr(` Bei ${t.refused} passte die Antwort des Modells nicht zum Original.`, ` For ${t.refused}, the answer of the model did not match the original.`) : "") + (t.pending && !t.ready ? tr(" Übersetzt wird, sobald hier ein Sprachmodell eingetragen ist.", " Translation starts as soon as a language model is entered here.") : "");

function render() {
  const open = new Set([...$("ai-groups").querySelectorAll("details[open]")].map((d) => d.dataset.group));
  $("ai-groups").innerHTML = data.groups.map((g) => {
    const own = g.items.filter((s) => s.own).length;
    return `<details class="section" data-group="${g.id}" ${open.has(g.id) ? "open" : ""}><summary><span class="section-title">${esc(word(g.title))}</span><span class="sub">${own ? tr(`${own} eigene Werte`, `${own} own values`) : tr("alles Standard", "all default")}</span></summary>
      <div class="section-body"><p class="hint">${esc(g.text)}</p>${g.items.map(row).join("")}
      ${SERVICES[g.id] ? `<div class="chat-buttons">${SERVICES[g.id].map(([k, label]) => `<button type="button" class="secondary" data-test="${k}">${label}</button>`).join("")}</div><p class="msg" role="status" data-result="${g.id}"></p>` : ""}
      ${g.id === "llm" ? `<p class="hint" id="ai-texts">${textsLine(data.texts)}</p>` : ""}
      ${g.id === "log" && state.user.admin ? `<button type="button" class="secondary" data-log>${tr("Protokoll anzeigen", "Show log")}</button><div id="ai-chat-log"></div>` : ""}</div></details>`;
  }).join("");
  $("ai-log").innerHTML = data.log.map((l) => `<li>${esc(word(l.detail))}<span class="sub">${esc(l.user)}, ${moment(l.at)}</span></li>`).join("") || `<li>${tr("Noch keine Änderungen.", "No changes yet.")}</li>`;
  foot();
}
const foot = () => { $("ai-discard").hidden = !aiDirty(); $("ai-save").disabled = !aiDirty(); };

export async function openAi() {
  data = await api.settings();
  $("ai-msg").textContent = "";
  render();
}

function read(s, el) {
  if (s.kind === "flag") return el.value === "true";
  if (s.kind === "multi") return [...$("ai-groups").querySelectorAll(`[data-setting="${s.key}"]:checked`)].map((c) => c.value);
  if (s.kind === "int" || s.kind === "number") return el.value === "" ? null : Number(el.value);
  return el.value;
}

function keep(el) {
  const s = items().find((x) => x.key === el.dataset.setting), value = read(s, el);
  if (s.kind === "secret" ? !value : JSON.stringify(value) === JSON.stringify(s.value)) drafts.delete(s.key); else drafts.set(s.key, value);
  el.closest(".setting").classList.toggle("changed", drafts.has(s.key));
  foot();
}

function logHtml(log) {
  const heads = [tr("Wann", "When"), tr("Wer", "Who"), tr("Schritt", "Step"), tr("Abfrage", "Query"), tr("Frage", "Question"), tr("Weg", "Way"), tr("Dauer", "Duration"), tr("Treffer", "Hits"), tr("Einstellungen", "Settings"), "Prompts"];
  if (!log.rows.length) return `<p class="hint">${tr("Noch keine Einträge.", "No entries yet.")}</p>`;
  return `<p class="hint">${tr(`Die neuesten ${log.rows.length} von ${log.total} Einträgen.`, `The latest ${log.rows.length} of ${log.total} entries.`)}</p><div class="table-wrap" tabindex="0" role="region" aria-label="${tr("Protokoll der Fragen", "Question log")}"><table class="chat-table"><thead><tr>${heads.map((h) => `<th scope="col">${h}</th>`).join("")}</tr></thead>
    <tbody>${log.rows.map((r) => `<tr>${[moment(r.at), r.user, r.step, r.art, r.question || tr("nicht gespeichert", "not stored"), r.way, `${r.seconds.toLocaleString(tr("de", "en"))} s`, r.hits, tr(`Stand ${r.settings}`, `state ${r.settings}`), r.prompts].map((c) => `<td>${esc(c)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
}

export function initAi() {
  $("ai-groups").addEventListener("input", (e) => { if (e.target.dataset.setting) keep(e.target); });
  $("ai-groups").addEventListener("click", async (e) => {
    const hit = (name) => e.target.closest(`[data-${name}]`);
    if (hit("reset")) {
      const s = items().find((x) => x.key === hit("reset").dataset.reset);
      if (s.own) drafts.set(s.key, null); else drafts.delete(s.key);
      render();
      $("ai-msg").textContent = tr("Gilt erst nach dem Speichern.", "Only applies after saving.");
      $(`ai-${s.key}`)?.focus();
    } else if (hit("test")) {
      const button = hit("test"), out = button.closest("details").querySelector("[data-result]");
      out.textContent = aiDirty() ? tr("Getestet wird, was gespeichert ist …", "Testing what is saved …") : tr("Ich frage den Server …", "Asking the server …");
      button.disabled = true;
      try { const r = await api.testService(button.dataset.test); out.innerHTML = r.ok ? esc(r.text) : errorHtml(r.text); } catch (err) { out.innerHTML = errorHtml(err.message); }
      button.disabled = false;
    } else if (hit("log")) {
      try { $("ai-chat-log").innerHTML = logHtml(await api.chatLog()); } catch (err) { $("ai-chat-log").innerHTML = errorHtml(err.message); }
    }
  });
  $("ai-discard").addEventListener("click", () => { drafts.clear(); render(); $("ai-msg").textContent = ""; });
  $("ai-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!aiDirty()) return;
    try {
      data = await api.saveSettings(data.revision, Object.fromEntries(drafts));
      drafts.clear();
      render();
      $("ai-msg").textContent = tr("Gespeichert, gilt ab der nächsten Frage.", "Saved, applies from the next question.");
      state.schema = await api.schema();        // KI-Knöpfe und Hinweis auf der Startseite richten sich nach der Adresse
      renderChatState();
    } catch (err) {
      $("ai-msg").innerHTML = errorHtml(err.message);
    }
  });
}
