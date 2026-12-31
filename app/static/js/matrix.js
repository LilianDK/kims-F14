// Risikomatrix: Wahrscheinlichkeit mal Auswirkung, je 1 bis 5. Für eine Anwendung auf ihrer Seite und für alle im Report
import { esc } from "./dom.js";
import { state } from "./state.js";
import { tr, word } from "./lang.js";

const PAIRS = { before: ["likelihood", "impact"], after: ["likelihood_after", "impact_after"] };
export const score = (rating, when) => { const [a, b] = PAIRS[when].map((k) => rating[k]); return a && b ? a * b : 0; };
export const levelOf = (value) => state.schema.risks.levels[state.schema.risks.starts.from.filter((start) => value >= start).length];
export const levelTag = (value) => (value ? `<span class="level level-${levelOf(value).id}">${esc(word(levelOf(value).label))} ${value}</span>` : tr('<span class="open">nicht bewertet</span>', '<span class="open">not assessed</span>'));

/** items: [{risk, rating, system}], system nur im Report. Gewählte Ansicht und Zelle merkt sich das Element selbst */
export function renderMatrix(el, items) {
  const when = el.dataset.when ?? "before", [a, b] = PAIRS[when], { likelihood, impact } = state.schema.risks;
  const rated = items.filter((x) => score(x.rating, when)), open = items.filter((x) => !score(x.rating, when));
  const at = (l, i) => rated.filter((x) => x.rating[a] === l && x.rating[b] === i);
  const one = (n) => `${n} ${n === 1 ? tr("Risiko", "Risk") : tr("Risiken", "Risks")}`;
  const cell = (l, i) => {
    const hits = at(l, i), level = levelOf(l * i), key = `${l}-${i}`;
    return `<td class="level-${level.id}">${hits.length ? `<button type="button" data-cell="${key}" aria-pressed="${el.dataset.cell === key}" aria-label="${tr(`${one(hits.length)}, Wahrscheinlichkeit ${l}, Auswirkung ${i}, Stufe ${esc(word(level.label))}`, `${one(hits.length)}, likelihood ${l}, impact ${i}, level ${esc(word(level.label))}`)}">${hits.length}</button>` : ""}<span class="cell-level">${esc(word(level.label))}</span></td>`;
  };
  const chosen = el.dataset.cell === "open" ? open : el.dataset.cell ? at(...el.dataset.cell.split("-").map(Number)) : [];
  el._items = items;
  el.innerHTML = `<div class="matrix-tools"><div class="countings" role="group" aria-label="${tr("Zeitpunkt der Bewertung", "Time of the assessment")}">
      <button type="button" data-when="before" aria-pressed="${when === "before"}">${tr("Vor der Maßnahme", "Before the measure")}</button><button type="button" data-when="after" aria-pressed="${when === "after"}">${tr("Nach der Maßnahme", "After the measure")}</button></div>
      ${open.length ? `<button type="button" class="secondary" data-cell="open" aria-pressed="${el.dataset.cell === "open"}">${tr(`${one(open.length)} nicht bewertet`, `${one(open.length)} not assessed`)}</button>` : `<span class="hint">${items.length ? tr("Alle zutreffenden Risiken sind bewertet.", "All applicable risks have been assessed.") : tr("Bisher trifft kein Risiko zu.", "No risk applies so far.")}</span>`}</div>
    <div class="matrix-wrap"><table class="matrix"><caption class="visually-hidden">${tr(`Risikomatrix ${when === "before" ? "vor" : "nach"} der Maßnahme, Anzahl der Risiken je Feld`, `Risk matrix ${when === "before" ? "vor" : "nach"} the measure, number of risks per cell`)}</caption>
      <thead><tr><td></td><th scope="colgroup" colspan="5" class="axis">${tr("Auswirkung", "Impact")}</th></tr><tr><th scope="col" class="axis">${tr("Wahrscheinlichkeit", "Likelihood")}</th>${impact.map((t, n) => `<th scope="col"><strong>${n + 1}</strong> ${esc(t)}</th>`).join("")}</tr></thead>
      <tbody>${[5, 4, 3, 2, 1].map((l) => `<tr><th scope="row"><strong>${l}</strong> ${esc(likelihood[l - 1])}</th>${[1, 2, 3, 4, 5].map((i) => cell(l, i)).join("")}</tr>`).join("")}</tbody></table></div>
    <div class="matrix-list" role="status">${!chosen.length ? "" : `<h3>${el.dataset.cell === "open" ? tr("Nicht bewertet", "Not assessed") : tr(`Wahrscheinlichkeit ${el.dataset.cell[0]}, Auswirkung ${el.dataset.cell[2]}`, `Likelihood ${el.dataset.cell[0]}, impact ${el.dataset.cell[2]}`)}</h3><ul>${chosen.map((x) =>
    `<li><span class="mono">${esc(x.risk.id)}</span> ${esc(word(x.risk.title))}${x.system ? `, <a href="#${esc(x.system.id)}">${esc(x.system.values.name)}</a>` : ""} ${levelTag(score(x.rating, "before"))}${score(x.rating, "after") ? ` ${tr(`danach ${levelTag(score(x.rating, "after"))}`, `afterwards ${levelTag(score(x.rating, "after"))}`)}` : ""}</li>`).join("")}</ul>`}</div>`;
  if (el._ready) return;
  el._ready = true;
  el.addEventListener("click", (e) => {
    const button = e.target.closest("[data-when], [data-cell]");
    if (!button) return;
    const again = button.dataset.when ? `[data-when="${button.dataset.when}"]` : `[data-cell="${button.dataset.cell}"]`;
    if (button.dataset.when) { el.dataset.when = button.dataset.when; delete el.dataset.cell; }
    else if (el.dataset.cell === button.dataset.cell) delete el.dataset.cell;
    else el.dataset.cell = button.dataset.cell;
    renderMatrix(el, el._items);
    el.querySelector(again)?.focus();
  });
}
