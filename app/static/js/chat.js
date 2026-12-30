// Chat über das Inventar. Die Fakten kommen vom Server aus dem Graphen, der Text dazu vom Sprachmodell. Alles hier wird als reiner Text gezeigt.
import { $, errorHtml, esc } from "./dom.js";
import { api } from "./api.js";
import { edits, state } from "./state.js";
import { showInGraph } from "./packages.js";

const ROWS = 8;                 // so viele Zeilen stehen gleich da, der Rest nach einem Klick
let turns = [], busy = false;   // [{question, answer, text, error}], nur in diesem Fenster

export const mayChat = () => state.schema.chat.length > 0;

const cell = (value, link, first) => (first && link ? `<a href="${esc(link)}">${esc(value)}</a>` : esc(value));
function table(a, n) {
  if (!a.rows.length) return "";
  const line = (r, i) => `<tr${i >= ROWS ? ' class="more" hidden' : ""}>${r.cells.map((c, k) => (k ? `<td>${cell(c, r.link, false)}</td>` : `<th scope="row">${cell(c, r.link, true)}</th>`)).join("")}</tr>`;
  return `<div class="table-wrap" tabindex="0" role="region" aria-label="Tabelle zur Antwort"><table class="chat-table"><thead><tr>${a.columns.map((c) => `<th scope="col">${esc(c)}</th>`).join("")}</tr></thead><tbody>${a.rows.map(line).join("")}</tbody></table></div>
    ${a.rows.length > ROWS ? `<button type="button" class="expand" data-more="${n}">Alle ${a.rows.length} Zeilen zeigen</button>` : ""}`;
}

/** Sätze mit Verweisen. Ein Verweis zeigt den Fakt, aus dem der Satz stammt. */
const sentences = (t, n) => t.sentences.map((s) => `${esc(s.text)}${s.facts.map((f) => ` <a class="cite" href="#" data-fact="${n}-${f}" aria-label="Beleg ${f}">[${f}]</a>`).join("")}`).join(" ");
const factList = (facts, n) => `<details data-facts="${n}"><summary>Belege (${facts.length})</summary><ol class="facts">${facts.map((f, i) => `<li id="fact-${n}-${i + 1}" tabindex="-1">${esc(f)}</li>`).join("")}</ol></details>`;

function turn(t, n) {
  const a = t.answer;
  const buttons = (list, kind) => list.map((c, i) => `<button type="button" class="secondary" data-${kind}="${n}-${i}">${esc(c.label)}</button>`).join("");
  return `<article class="chat-turn"><p class="chat-question">${esc(t.question)}</p>
    ${t.error ? errorHtml(t.error) : !a ? '<p class="chat-wait">Ich lese die Frage und hole die Daten …</p>' : `
    <p class="sub">So verstanden: ${esc(a.understood)}</p>
    ${t.text?.sentences.length ? `<p class="chat-text">${sentences(t.text, n)}</p>` : `<p class="chat-text">${esc(a.summary)}</p>`}
    ${t.writing ? '<p class="chat-wait">Die KI formuliert noch einen Text dazu …</p>' : ""}
    ${t.text?.refused ? '<p class="hint">Der Text der KI war nicht vollständig belegt und wird deshalb nicht gezeigt.</p>' : ""}
    ${t.textError ? `<p class="hint">Ohne Text der KI: ${esc(t.textError)}</p>` : ""}
    ${a.choices.length ? `<div class="chat-buttons">${buttons(a.choices, "choice")}</div>` : ""}
    ${table(a, n)}
    ${a.notes.map((x) => `<p class="hint">${esc(x)}</p>`).join("")}
    ${t.text?.sentences.length ? factList(t.text.facts, n) : ""}
    <div class="chat-buttons">${a.focus.package || a.focus.vulnerability ? `<button type="button" class="secondary" data-graph="${n}">Im Graphen zeigen</button>` : ""}
      ${a.rows.length && edits("action.export") ? `<button type="button" class="secondary" data-download="${n}">Als Tabelle herunterladen</button>` : ""}${n === turns.length - 1 ? buttons(a.next, "next") : ""}</div>`}</article>`;
}

function render(scroll = false) {
  const open = [...$("chat-log").querySelectorAll("details[data-facts][open]")].map((d) => d.dataset.facts);
  $("chat-start").hidden = turns.length > 0;
  $("chat-log").innerHTML = turns.map(turn).join("");
  for (const n of open) $("chat-log").querySelector(`details[data-facts="${n}"]`)?.setAttribute("open", "");
  $("chat-send").disabled = busy;
  $("chat-clear").hidden = !turns.length;
  if (scroll) $("chat-log").lastElementChild?.scrollIntoView({ block: "nearest" });
}

export function toggleChat(open) {
  $("chat").hidden = !open;
  $("chat-open").hidden = open;
  $("list-columns").classList.toggle("with-chat", open);
}

/** Frage oder fertige Abfrage (Knopf) stellen. Erst kommen Tabelle und Zahlen, dann der Text. */
async function ask(question, query = null) {
  if (busy || (!question.trim() && !query)) return;
  toggleChat(true);
  busy = true;
  const t = { question: question.trim(), answer: null }, earlier = turns.filter((x) => x.answer).slice(-3).map((x) => ({ question: x.question, understood: x.answer.understood }));
  turns.push(t);
  render(true);
  $("chat-status").textContent = "Die Frage wird beantwortet.";
  try {
    t.answer = await api.ask(t.question, query, earlier);
    busy = false;
    t.writing = t.answer.rows.length > 0;
    render(true);
    $("chat-status").textContent = `Antwort: ${t.answer.summary}`;
    if (t.writing) {
      try { t.text = await api.askText(t.question, t.answer.query); } catch (err) { t.textError = err.message; }
      t.writing = false;
      if (turns.includes(t)) { render(); if (t.text?.sentences.length) $("chat-status").textContent = "Der Text dazu ist fertig."; }
    }
  } catch (err) {
    t.error = err.message;
    busy = false;
    render(true);
  }
}

export function initChat() {
  const may = mayChat();
  $("chat-open").hidden = !may;
  if (!may) return;
  $("search").placeholder = "Suchen oder fragen, Eingabetaste stellt die Frage …";
  $("search").setAttribute("aria-label", "Liste durchsuchen, Eingabetaste stellt die Frage an den Chat");
  $("chat-examples").innerHTML = state.schema.chat.map((x) => `<button type="button" class="secondary" data-example>${esc(x)}</button>`).join("");
  $("search").addEventListener("keydown", (e) => {
    if (e.key !== "Enter" || !$("search").value.trim()) return;
    e.preventDefault();
    const question = $("search").value;
    $("search").value = "";
    $("search").dispatchEvent(new Event("input"));      // die Liste zeigt wieder alles
    ask(question);
  });
  $("chat-open").addEventListener("click", () => { toggleChat(true); $("chat-input").focus(); });
  $("chat-close").addEventListener("click", () => { toggleChat(false); $("chat-open").focus(); });
  $("chat-clear").addEventListener("click", () => { turns = []; render(); $("chat-input").focus(); });
  $("chat-form").addEventListener("submit", (e) => { e.preventDefault(); if (busy) return; const question = $("chat-input").value; $("chat-input").value = ""; ask(question); });
  $("chat-input").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("chat-form").requestSubmit(); } });
  $("chat").addEventListener("click", async (e) => {
    const hit = (name) => e.target.closest(`[data-${name}]`)?.dataset[name];
    if (e.target.closest("[data-example]")) { ask(e.target.closest("[data-example]").textContent); return; }
    for (const [kind, list] of [["choice", "choices"], ["next", "next"]]) {
      if (hit(kind)) { const [n, i] = hit(kind).split("-"), c = turns[n].answer[list][i]; ask(c.label, c.query); return; }
    }
    if (hit("fact")) {
      e.preventDefault();
      const fact = $(`fact-${hit("fact")}`);
      fact.closest("details").open = true;
      fact.focus();
    } else if (hit("more")) {
      const button = e.target.closest("[data-more]");
      button.previousElementSibling.querySelectorAll(".more").forEach((r) => { r.hidden = false; });
      button.remove();
    } else if (hit("graph")) { showInGraph(turns[hit("graph")].answer.focus); location.hash = "pakete"; }
    else if (hit("download")) {
      const t = turns[hit("download")];
      try { await api.askTable(t.question, t.answer.query); } catch (err) { $("chat-status").textContent = err.message; }
    }
  });
}
