// Chat über das Inventar. Die Fakten kommen vom Server aus dem Graphen, der Text dazu vom Sprachmodell. Alles hier wird als reiner Text gezeigt.
import { $, errorHtml, esc } from "./dom.js";
import { api } from "./api.js";
import { edits, reads, state } from "./state.js";
import { showInGraph } from "./packages.js";
import { showNode } from "./knowledge.js";
import { tr, word } from "./lang.js";

const ROWS = 8;                 // so viele Zeilen stehen gleich da, der Rest nach einem Klick
let turns = [], busy = false, folded = false;   // [{question, answer, text, error}], nur in diesem Fenster

const cell = (value, link, first) => (first && link ? `<a href="${esc(link)}">${esc(value)}</a>` : esc(value));
function table(a, n) {
  if (!a.rows.length) return "";
  const line = (r, i) => `<tr${i >= ROWS ? ' class="more" hidden' : ""}>${r.cells.map((c, k) => (k ? `<td>${cell(c, r.link, false)}</td>` : `<th scope="row">${cell(c, r.link, true)}</th>`)).join("")}</tr>`;
  return `<div class="table-wrap" tabindex="0" role="region" aria-label="${tr("Tabelle zur Antwort", "Table for the answer")}"><table class="chat-table"><thead><tr>${a.columns.map((c) => `<th scope="col">${esc(c)}</th>`).join("")}</tr></thead><tbody>${a.rows.map(line).join("")}</tbody></table></div>
    ${a.rows.length > ROWS ? `<button type="button" class="expand" data-more="${n}">${tr(`Alle ${a.rows.length} Zeilen zeigen`, `Show all ${a.rows.length} rows`)}</button>` : ""}`;
}

/** Sätze mit Verweisen. Ein Verweis zeigt den Fakt, aus dem der Satz stammt. */
const sentences = (t, n) => t.sentences.map((s) => `${esc(s.text)}${s.facts.map((f) => ` <a class="cite" href="#" data-fact="${n}-${f}" aria-label="${tr("Beleg", "Evidence")} ${f}">[${f}]</a>`).join("")}`).join(" ");
const factList = (facts, n) => `<details data-facts="${n}"><summary>${tr("Belege", "Evidence")} (${facts.length})</summary><ol class="facts">${facts.map((f, i) => `<li id="fact-${n}-${i + 1}" tabindex="-1">${esc(f)}</li>`).join("")}</ol></details>`;

/** Weg zur Antwort: was verstanden wurde, wer es übersetzt hat und womit gesucht wurde */
function howHtml(a, n) {
  const h = a.how, q = Object.entries(a.query).filter(([, v]) => (Array.isArray(v) ? v.length : v)).map(([k, v]) => `${k}: ${Array.isArray(v) ? v.map((f) => `${f.feld} ${f.nicht ? "≠" : "="} ${f.wert || "offen"}`).join(", ") : v === true ? tr("ja", "yes") : v}`).join("; ");
  const rows = [[tr("Verstanden durch", "Understood by"), h.way], [tr("Abfrage", "Query"), q], ...(h.steps.length ? [[tr("Textsuche", "Text search"), h.steps.join(". ")]] : []), ...(h.prompts ? [[tr("Version der Prompts", "Prompt version"), h.prompts]] : []),
    [tr("Stand der Einstellungen", "State of the settings"), h.settings], [tr("Dauer", "Duration"), `${h.seconds.toLocaleString(tr("de", "en"))} s`]];
  return `<details data-how="${n}"><summary>${tr("So kam die Antwort zustande", "How this answer came about")}</summary><dl class="how">${rows.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join("")}</dl></details>`;
}

function turn(t, n) {
  const a = t.answer;
  const buttons = (list, kind) => list.map((c, i) => `<button type="button" class="secondary" data-${kind}="${n}-${i}">${esc(word(c.label))}</button>`).join("");
  return `<article class="chat-turn"><p class="chat-question">${esc(t.question)}</p>
    ${t.error ? errorHtml(t.error) : !a ? `<p class="chat-wait">${tr("Ich lese die Frage und hole die Daten …", "Reading the question and getting the data …")}</p>` : `
    <p class="sub">${tr("So verstanden:", "Understood as:")} ${esc(a.understood)}</p>
    ${t.text?.sentences.length ? `<p class="chat-text">${sentences(t.text, n)}</p>` : `<p class="chat-text">${esc(a.summary)}</p>`}
    ${t.writing ? `<p class="chat-wait">${tr("Die KI formuliert noch einen Text dazu …", "The AI is still writing a text about it …")}</p>` : ""}
    ${t.text?.refused ? `<p class="hint">${tr("Der Text der KI war nicht vollständig belegt und wird deshalb nicht gezeigt.", "The text of the AI was not fully backed by evidence and is therefore not shown.")}</p>` : ""}
    ${t.textError ? `<p class="hint">${tr("Ohne Text der KI:", "Without a text of the AI:")} ${esc(t.textError)}</p>` : ""}
    ${a.choices.length ? `<div class="chat-buttons">${buttons(a.choices, "choice")}</div>` : ""}
    ${table(a, n)}
    ${a.notes.map((x) => `<p class="hint">${esc(x)}</p>`).join("")}
    ${t.text?.sentences.length ? factList(t.text.facts, n) : ""}
    ${howHtml(a, n)}
    <div class="chat-buttons">${a.focus.package || a.focus.vulnerability ? `<button type="button" class="secondary" data-graph="${n}">${tr("Im Paketgraph zeigen", "Show in the package graph")}</button>` : ""}
      ${a.how.node ? `<button type="button" class="secondary" data-node="${esc(a.how.node)}">${tr("Im Wissensgraph zeigen", "Show in the knowledge graph")}</button>` : ""}
      ${a.rows.length && edits("action.export") ? `<button type="button" class="secondary" data-download="${n}">${tr("Als Tabelle herunterladen", "Download as a table")}</button>` : ""}${n === turns.length - 1 ? buttons(a.next, "next") : ""}</div>`}</article>`;
}

function render(scroll = false) {
  const log = $("chat-log"), open = [...log.querySelectorAll("details[open]")].map((d) => (d.dataset.facts ? `facts="${d.dataset.facts}"` : `how="${d.dataset.how}"`));
  log.hidden = !turns.length || folded;
  log.innerHTML = turns.map(turn).join("");
  for (const which of open) log.querySelector(`details[data-${which}]`)?.setAttribute("open", "");
  $("chat-send").disabled = busy;
  $("chat-clear").hidden = $("chat-fold").hidden = !turns.length;
  $("chat-fold").textContent = folded ? tr("Gespräch zeigen", "Show conversation") : tr("Einklappen", "Collapse");
  $("chat-fold").setAttribute("aria-expanded", String(!folded));
  if (scroll && log.lastElementChild) log.scrollTop = log.lastElementChild.offsetTop - log.offsetTop;
}

/** Hinweis, wenn kein Sprachmodell da ist. Wer es einstellen darf, bekommt den Weg dorthin. */
export function renderChatState() {
  const off = !state.schema.ai;
  $("chat-off").hidden = !off;
  $("chat-off").innerHTML = off ? `${tr("Es ist noch kein Sprachmodell eingerichtet. Der Chat versteht Fragen deshalb nur nach festen Regeln und antwortet mit Zahlen und Tabellen.", "No language model is set up yet. The chat therefore understands questions by fixed rules only and answers with numbers and tables.")}
    ${reads("admin.ai") ? `<a href="#verwaltung">${tr("In der Verwaltung unter „KI und Suche“ einrichten", "Set it up in the administration under “AI and search”")}</a>` : ""}` : "";
  $("chat-note").textContent = off ? tr("Zahlen und Tabellen kommen aus dem Graphen. Du siehst nur, was deine Rolle darf. Der Chat ändert nichts.", "Numbers and tables come from the graph. You only see what your role may see. The chat changes nothing.")
    : tr("Hier antwortet eine KI. Zahlen und Tabellen kommen aus dem Graphen, den Text formuliert ein Sprachmodell. Prüfe ihn an den Belegen. Der Chat ändert nichts.", "An AI answers here. Numbers and tables come from the graph, a language model writes the text. Check it against the evidence. The chat changes nothing.");
}

/** Frage oder fertige Abfrage (Knopf) stellen. Erst kommen Tabelle und Zahlen, dann der Text. */
export async function ask(question, query = null) {
  if (busy || (!question.trim() && !query)) return;
  folded = false;
  busy = true;
  const t = { question: question.trim(), answer: null }, earlier = turns.filter((x) => x.answer).slice(-4).map((x) => ({ question: x.question, understood: x.answer.understood }));
  turns.push(t);
  render(true);
  $("chat-status").textContent = tr("Die Frage wird beantwortet.", "The question is being answered.");
  try {
    t.answer = await api.ask(t.question, query, earlier);
    busy = false;
    t.writing = t.answer.writes;
    render(true);
    $("chat-status").textContent = `${tr("Antwort", "Answer")}: ${t.answer.summary}`;
    if (t.writing) {
      try { t.text = await api.askText(t.question, t.answer.query); } catch (err) { t.textError = err.message; }
      t.writing = false;
      if (turns.includes(t)) { render(); if (t.text?.sentences.length) $("chat-status").textContent = tr("Der Text dazu ist fertig.", "The text is ready."); }
    }
  } catch (err) {
    t.error = err.message;
    busy = false;
    render(true);
  }
}

export function initChat() {
  if (!edits("action.chat")) return;
  $("search").placeholder = tr("Suchen oder fragen, Eingabetaste stellt die Frage …", "Search or ask, Enter asks the question …");
  $("search").setAttribute("aria-label", tr("Liste durchsuchen, Eingabetaste stellt die Frage an den Chat", "Search the list, Enter sends the question to the chat"));
  $("chat-examples").innerHTML = state.schema.chat.map((x, i) => `<button type="button" class="secondary" data-example="${i}">${esc(word(x.label))}</button>`).join("");
  renderChatState();
  $("search").addEventListener("keydown", (e) => {
    if (e.key !== "Enter" || !$("search").value.trim()) return;
    e.preventDefault();
    const question = $("search").value;
    $("search").value = "";
    $("search").dispatchEvent(new Event("input"));      // die Liste zeigt wieder alles
    ask(question);
    $("chat").scrollIntoView({ block: "start" });
  });
  $("chat-fold").addEventListener("click", () => { folded = !folded; render(); });
  $("chat-clear").addEventListener("click", () => { turns = []; render(); $("chat-input").focus(); });
  $("chat-form").addEventListener("submit", (e) => { e.preventDefault(); if (busy) return; const question = $("chat-input").value; $("chat-input").value = ""; ask(question); });
  $("chat-input").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("chat-form").requestSubmit(); } });
  $("chat").addEventListener("click", async (e) => {
    const hit = (name) => e.target.closest(`[data-${name}]`)?.dataset[name];
    if (hit("example")) { const x = state.schema.chat[hit("example")]; ask(x.label, x.query); return; }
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
    else if (hit("node")) { showNode(hit("node")); location.hash = "wissen"; }
    else if (hit("download")) {
      const t = turns[hit("download")];
      try { await api.askTable(t.question, t.answer.query); } catch (err) { $("chat-status").textContent = err.message; }
    }
  });
}
