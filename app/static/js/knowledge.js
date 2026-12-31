// Seite „Wissensgraph“: der Weg von der Frage zur Antwort, die Ontologie, der Graph mit euren Daten und die Abfragen
import { $, errorHtml, esc } from "./dom.js";
import { api } from "./api.js";
import { ask } from "./chat.js";
import { tr, word } from "./lang.js";
import { drawModel } from "./model.js";
import { reads } from "./state.js";

const TABS = ["way", "ontology", "graph", "queries"];
let data = null, chosen = "system", node = null, wanted = "";

/** Von anderen Seiten aus einen Eintrag im Graphen zeigen, die Adresse #wissen öffnet ihn dann */
export function showNode(id) { wanted = id; }

function show(name, focus = false) {
  for (const t of TABS) {
    const tab = $(`kg-tab-${t}`), on = t === name;
    tab.setAttribute("aria-selected", String(on));
    tab.tabIndex = on ? 0 : -1;
    $(`kg-${t}`).hidden = !on;
    if (on && focus) tab.focus();
  }
}

// ---------- Weg ----------
function renderWay() {
  const values = (...groups) => `<ul class="values">${data.settings.filter((s) => groups.some((g) => s.group === g || s.key === g)).map((s) => `<li>${esc(word(s.label))}: <strong>${esc(s.value)}</strong></li>`).join("")}</ul>`;
  const { llm, embed, rerank } = data.services, model = data.settings.find((s) => s.key === "llm_model").value;
  const steps = [
    [tr("Frage", "Question"), tr("Du fragst auf der Startseite in eigenen Worten, auf Deutsch oder Englisch.", "You ask on the start page in your own words, in German or English."), ""],
    [tr("Verstehen", "Understanding"), llm ? tr(`Das Sprachmodell ${model} übersetzt die Frage in eine der ${data.queries.length} festen Abfragen. Es sieht dafür nur die Frage und die Namen der Felder, die du lesen darfst. Fällt es aus, gelten feste Regeln.`, `The language model ${model} translates the question into one of the ${data.queries.length} fixed queries. For this it only sees the question and the names of the fields you may read. If it fails, fixed rules apply.`)
      : tr("Es ist kein Sprachmodell eingerichtet. Feste Regeln suchen in der Frage nach Namen aus dem Graphen, Feldwerten und Schlüsselwörtern.", "No language model is set up. Fixed rules look for names from the graph, field values and keywords in the question."), llm ? values("chat_tries", "chat_earlier", "llm_temperature") : ""],
    [tr("Graph aufbauen", "Building the graph"), tr("KIMS baut den Graphen für jede Frage neu auf, nur aus Daten, die deine Rolle sehen darf. Er kann deshalb nicht veralten und nichts verraten.", "KIMS builds the graph anew for every question, only from data your role may see. So it cannot be outdated and cannot reveal anything."), values("graph")],
    [tr("Abfrage ausführen", "Running the query"), tr("KIMS folgt den Beziehungen im Graphen, zum Beispiel von einer Sicherheitslücke über das Paket zu Anwendungen und Abteilungen. Zählen und Filtern rechnet KIMS, nie das Sprachmodell.", "KIMS follows the relations in the graph, for example from a vulnerability via the package to applications and departments. Counting and filtering is done by KIMS, never by the language model."), ""],
    [tr("Texte durchsuchen", "Searching texts"), `${tr("Nur bei Fragen zu Inhalten aus Kapiteln und Begründungen: KIMS sucht passende Abschnitte und ergänzt zu jedem den Zusammenhang aus dem Graphen.", "Only for questions about the content of chapters and reasons: KIMS looks for matching passages and adds the context from the graph to each.")} ${tr("Wortsuche: an", "Word search: on")}, ${tr("Bedeutungssuche", "semantic search")}: ${embed ? tr("an", "on") : tr("aus", "off")}, Reranker: ${rerank ? tr("an", "on") : tr("aus", "off")}.`, values("search")],
    [tr("Antwort schreiben", "Writing the answer"), llm ? tr("Tabelle und Zahlen stehen sofort da. Dann bekommt das Sprachmodell die Fakten mit Nummern und schreibt daraus wenige Sätze.", "Table and numbers appear at once. Then the language model gets the numbered facts and writes a few sentences from them.")
      : tr("Tabelle und Zahlen stehen sofort da. Ein Text dazu entsteht erst, wenn ein Sprachmodell eingerichtet ist.", "Table and numbers appear at once. A text about them is only written once a language model is set up."), values("chat_facts", "chat_fact_length", "chat_material", "chat_length", "chat_rows")],
    [tr("Prüfen", "Checking"), tr("Jeder Satz braucht einen Beleg, und jede Zahl muss in einem seiner Belege stehen. Sonst verwirft KIMS den Text und zeigt nur die Tabelle. Diese Prüfung lässt sich nicht abschalten. Ob ein Satz den Beleg richtig wiedergibt, prüft sie nicht, deshalb stehen die Belege immer dabei.", "Every sentence needs evidence, and every number must appear in one of its facts. Otherwise KIMS drops the text and only shows the table. This check cannot be switched off. It does not check whether a sentence reflects the fact correctly, that is why the evidence is always shown."), ""],
    [tr("Protokollieren", "Logging"), tr("KIMS hält fest, wer wann welche Art von Frage gestellt hat und mit welchem Stand von Einstellungen und Prompts. Sehen können es nur Admins.", "KIMS records who asked which kind of question when, and with which state of settings and prompts. Only admins can see it."), values("log")]];
  $("kg-way").innerHTML = `<h2>${tr("Von der Frage zur Antwort", "From question to answer")}</h2><p class="hint">${tr("Die Werte sind die, mit denen KIMS gerade arbeitet.", "The values are the ones KIMS is working with right now.")} ${reads("admin.ai") ? `<a href="#verwaltung">${tr("In der Verwaltung unter „KI und Suche“ ändern", "Change them in the administration under “AI and search”")}</a>` : tr("Ändern kann sie die Verwaltung.", "The administration can change them.")}</p>
    <ol class="steps">${steps.map(([title, text, more]) => `<li><h3>${title}</h3><p>${esc(text)}</p>${more}</li>`).join("")}</ol>`;
}

// ---------- Ontologie ----------
const titleOf = (id) => data.objects.find((o) => o.id === id).title;
function renderOntology() {
  drawModel($("kg-model"), data, chosen);
  const o = data.objects.find((x) => x.id === chosen), line = (r) => `<li>${esc(titleOf(r.from))} <strong>${esc(word(r.label))}</strong> ${esc(titleOf(r.to))} <span class="sub">${esc(r.from_count)} ${tr("zu", "to")} ${esc(r.to_count)}${r.airo ? `, AIRO: ${esc(r.airo)}` : ""}</span></li>`;
  $("kg-class").innerHTML = `<h3>${esc(word(o.title))}</h3><p>${esc(o.text)}</p>${o.airo ? `<p class="hint">${tr("In der AI Risk Ontology (AIRO)", "In the AI Risk Ontology (AIRO)")}: <span class="mono">${esc(o.airo)}</span></p>` : ""}
    <ul class="relations">${data.relations.filter((r) => [r.from, r.to].includes(o.id)).map(line).join("")}</ul>`;
  $("kg-relations").innerHTML = `<details><summary>${tr(`Alle ${data.relations.length} Beziehungen als Liste`, `All ${data.relations.length} relations as a list`)}</summary><ul class="relations">${data.relations.map(line).join("")}</ul></details>`;
}

// ---------- Graph ----------
const BOX = 290, HIGH = 42, GAP = 8, HEAD = 26, MIDDLE = 260, WIDE = 1000;
const short = (text, most = 38) => (text.length > most ? `${text.slice(0, most - 1)}…` : text);

/** Der Eintrag in der Mitte, links Nachbarn, von denen eine Beziehung zu ihm führt, rechts die anderen */
function renderPicture() {
  const sides = [node.groups.filter((g) => !g.out), node.groups.filter((g) => g.out)], most = node.shown;
  const rows = (g) => Math.min(g.nodes.length, most) + (g.total > most ? 1 : 0), high = (g) => HEAD + rows(g) * (HIGH + GAP) + 12;
  const tall = Math.max(120, ...sides.map((s) => s.reduce((sum, g) => sum + high(g), 0))), cy = tall / 2, cx = (WIDE - MIDDLE) / 2;
  const box = (n, x, y, extra = "") => `<g class="kg-node" role="button" tabindex="0" data-node="${esc(n.id)}" aria-label="${esc(word(n.kind))} ${esc(word(n.label))}"><title>${esc(word(n.label))}</title><rect x="${x}" y="${y}" width="${BOX}" height="${HIGH}"/><text class="kind" x="${x + 10}" y="${y + 16}">${esc(word(n.kind))}</text><text x="${x + 10}" y="${y + 33}">${esc(short(n.label))}</text>${extra}</g>`;
  let html = "";
  sides.forEach((side, right) => {
    const x = right ? WIDE - BOX - 2 : 2;
    let y = (tall - side.reduce((sum, g) => sum + high(g), 0)) / 2;
    for (const g of side) {
      const edge = y + HEAD - 8, from = right ? cx + MIDDLE : x + BOX, to = right ? x : cx, a = right ? cy : edge, b = right ? edge : cy;
      html += `<path class="kg-edge" d="M${from} ${a}C${(from + to) / 2} ${a} ${(from + to) / 2} ${b} ${to} ${b}"/><text class="kg-relation" x="${x + 4}" y="${y + 18}">${esc(word(g.relation))} → (${g.total})</text>`;
      y += HEAD;
      for (const n of g.nodes.slice(0, most)) { html += box(n, x, y); y += HIGH + GAP; }
      if (g.total > most) { html += `<text class="kg-relation" x="${x + 10}" y="${y + 18}">${tr(`und ${g.total - most} weitere, siehe Liste`, `and ${g.total - most} more, see the list`)}</text>`; y += HIGH + GAP; }
      y += 12;
    }
  });
  html += `<g class="kg-node main"><title>${esc(word(node.label))}</title><rect x="${cx}" y="${cy - 32}" width="${MIDDLE}" height="64"/><text class="kind" x="${WIDE / 2}" y="${cy - 8}" text-anchor="middle">${esc(word(node.kind))}</text><text x="${WIDE / 2}" y="${cy + 13}" text-anchor="middle">${esc(short(node.label, 34))}</text></g>`;
  $("kg-svg").setAttribute("viewBox", `0 0 ${WIDE} ${tall}`);
  $("kg-svg").innerHTML = html;
  $("kg-node").innerHTML = `<h3 tabindex="-1">${esc(word(node.kind))}: ${esc(word(node.label))}</h3>${node.link ? `<p><a href="${esc(node.link)}">${tr("Factsheet öffnen", "Open factsheet")}</a></p>` : ""}${node.groups.length ? "" : `<p class="hint">${tr("Keine Nachbarn, die du sehen darfst.", "No neighbours you may see.")}</p>`}
    ${node.groups.map((g) => `<details><summary>${g.out ? esc(word(g.relation)) : `${tr("Eingehend", "Incoming")}: ${esc(word(g.relation))}`} (${g.total})</summary><div class="chat-buttons">${g.nodes.map((n) => `<button type="button" class="secondary" data-node="${esc(n.id)}">${esc(word(n.kind))}: ${esc(word(n.label))}</button>`).join("")}</div>${g.total > g.nodes.length ? `<p class="hint">${tr(`Gezeigt sind ${g.nodes.length}.`, `Showing ${g.nodes.length}.`)}</p>` : ""}</details>`).join("")}`;
}

async function pick(id, focus = false) {
  try {
    node = await api.graphNode(id);
    renderPicture();
    if (focus) $("kg-node").querySelector("h3").focus({ preventScroll: true });
  } catch (err) { $("kg-node").innerHTML = errorHtml(err.message); $("kg-svg").innerHTML = ""; }
}

function renderCounts() {
  const g = data.graph;
  $("kg-counts").textContent = `${tr("Für dich sichtbar", "Visible to you")}: ${g.kinds.map((k) => `${k.label} ${k.count}`).join(", ")}. ${tr("Beziehungen", "Relations")}: ${g.relations.map((r) => `${r.from} ${r.label} ${r.to} (${r.count})`).join(", ")}. ${tr("Klick auf einen Nachbarn stellt ihn in die Mitte.", "Click a neighbour to move it to the centre.")}`;
}

// ---------- Abfragen ----------
function renderQueries() {
  $("kg-queries").innerHTML = `<h2>${tr("Abfragen", "Queries")}</h2><p class="hint">${tr("Jede Frage wird in eine dieser Abfragen übersetzt. Etwas anderes kann der Chat nicht ausführen, und ändern kann er nichts.", "Every question is translated into one of these queries. The chat cannot run anything else, and it cannot change anything.")}</p>
    <div class="table-wrap" tabindex="0" role="region" aria-label="${tr("Abfragen", "Queries")}"><table class="chat-table"><thead><tr>${[tr("Abfrage", "Query"), tr("Beantwortet", "Answers"), tr("Weg durch den Graphen", "Path through the graph"), tr("Beispiel", "Example")].map((h) => `<th scope="col">${h}</th>`).join("")}</tr></thead>
    <tbody>${data.queries.map((q, i) => `<tr><th scope="row">${esc(word(q.title))}</th><td>${esc(q.text)}</td><td>${esc(q.way)}</td><td>${q.allowed ? `<button type="button" class="secondary" data-ask="${i}">${esc(q.example)}</button>` : `${esc(q.example)} <span class="sub">${tr("Für deine Rolle gesperrt", "Locked for your role")}</span>`}</td></tr>`).join("")}</tbody></table></div>`;
}

export async function openKnowledge() {
  data = await api.graph();
  renderWay();
  renderOntology();
  renderCounts();
  renderQueries();
  const id = wanted || node?.id || data.graph.start;
  show(wanted ? "graph" : TABS.find((t) => $(`kg-tab-${t}`).getAttribute("aria-selected") === "true") ?? "way");
  wanted = "";
  $("knowledge").hidden = false;
  if (id) await pick(id);
}

export function initKnowledge() {
  $("kg-tabs").addEventListener("click", (e) => { const tab = e.target.closest('[role="tab"]'); if (tab) show(tab.id.slice(7)); });
  $("kg-tabs").addEventListener("keydown", (e) => {
    const now = TABS.findIndex((t) => $(`kg-tab-${t}`) === document.activeElement), next = { ArrowRight: now + 1, ArrowLeft: now - 1, Home: 0, End: TABS.length - 1 }[e.key];
    if (next === undefined || now < 0) return;
    e.preventDefault();
    show(TABS[(next + TABS.length) % TABS.length], true);
  });
  const press = (el, run) => { el.addEventListener("click", run); el.addEventListener("keydown", (e) => { if (["Enter", " "].includes(e.key) && e.target.closest("g[role=button]")) { e.preventDefault(); run(e); } }); };
  press($("kg-model"), (e) => { const el = e.target.closest("[data-object]"); if (el) { chosen = el.dataset.object; renderOntology(); $("kg-model").querySelector(`[data-object="${chosen}"]`).focus(); } });
  press($("kg-svg"), (e) => { const el = e.target.closest("[data-node]"); if (el) pick(el.dataset.node, true); });
  $("kg-graph").addEventListener("click", (e) => { const el = e.target.closest("button[data-node]"); if (el) pick(el.dataset.node, true); });
  $("kg-find").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const hits = await api.graphNodes($("kg-search").value);
      $("kg-hits").innerHTML = hits.map((n) => `<button type="button" class="secondary" data-node="${esc(n.id)}">${esc(word(n.kind))}: ${esc(word(n.label))}</button>`).join("") || esc(tr("Nichts gefunden, was du sehen darfst.", "Nothing found that you may see."));
      if (hits.length === 1) await pick(hits[0].id);
    } catch (err) { $("kg-hits").innerHTML = errorHtml(err.message); }
  });
  $("kg-queries").addEventListener("click", (e) => {
    const q = data?.queries[e.target.closest("[data-ask]")?.dataset.ask];
    if (!q) return;
    location.hash = "";
    ask(q.example, q.query);
  });
}
