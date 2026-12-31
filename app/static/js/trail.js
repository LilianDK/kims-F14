// Änderungsprotokoll in der Verwaltung: filtern, alte und neue Werte ansehen, frühere Stände wiederherstellen
import { $, errorHtml, esc, option } from "./dom.js";
import { api } from "./api.js";
import { tr, word } from "./lang.js";
import { state } from "./state.js";

const FILTERS = ["system", "object", "user", "source", "q"], SHOWN = 6;       // so viele Angaben je Eintrag, der Rest auf Klick
let entries = [], settings = null, preset = null, waiting = 0, request = 0;

/** Aus der Detailseite: nur diese KI-Anwendung zeigen */
export const showTrailOf = (system) => { preset = system.id; };

const when = (iso) => new Date(iso).toLocaleString(tr("de-DE", "en-GB"), { dateStyle: "medium", timeStyle: "medium" });
/** Tag im Filter gilt in der Zeitzone des Browsers, im Protokoll steht UTC */
const day = (value, plus) => { const d = new Date(`${value}T00:00`); d.setDate(d.getDate() + plus); return d.toISOString(); };

function filters() {
  const found = Object.fromEntries(FILTERS.map((f) => [f, $(`t-${f}`).value.trim()]).filter(([, v]) => v));
  if ($("t-since").value) found.since = day($("t-since").value, 0);
  if ($("t-until").value) found.until = day($("t-until").value, 1);
  return found;
}

/** Zeitpunkte lesbar, alles andere wie gespeichert */
const nice = (value) => (/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?\+00:00$/.test(value) ? when(value) : word(value));
/** Pfad im Protokoll, jeder Teil einzeln übersetzt */
const path = (text) => text.split(" › ").map(word).join(" › ");
/** Im Protokoll heißt „Lücke“ eine fehlende Nummer, keine Sicherheitslücke */
const op = (e) => (e.op === "Lücke" ? tr("Lücke", "gap") : word(e.op));
const rows = (list) => list.map((c) => `<tr><th scope="row">${esc(path(c.field))}</th><td><div tabindex="${c.old.length > 100 ? 0 : -1}">${esc(nice(c.old)) || "–"}</div></td><td><div tabindex="${c.new.length > 100 ? 0 : -1}">${esc(nice(c.new)) || "–"}</div></td></tr>`).join("");
const table = (list) => `<table><thead><tr><th scope="col">${tr("Angabe", "Item")}</th><th scope="col">${tr("Alter Wert", "Old value")}</th><th scope="col">${tr("Neuer Wert", "New value")}</th></tr></thead><tbody>${rows(list)}</tbody></table>`;

function entryHtml(e) {
  const title = [word(e.object_label), path(e.entry ?? "")].filter(Boolean).join(": "), name = `${title}, Version ${e.version}`;
  const restore = !state.user.admin ? "" : e.restorable ? `<button type="button" class="secondary" data-restore="${e.seq}" data-name="${esc(name)}" aria-label="${tr("Diesen Stand wiederherstellen", "Restore this version")}: ${esc(name)}">${tr("Diesen Stand wiederherstellen", "Restore this version")}</button>` : `<span class="sub">${esc(word(e.why))}</span>`;
  const first = e.changes.slice(0, SHOWN), rest = e.changes.slice(SHOWN);
  const values = !e.changes.length ? "" : e.op === "angelegt" ? `<details><summary>${tr(`${e.changes.length} Angaben`, `${e.changes.length} items`)}</summary>${table(e.changes)}</details>`
    : table(first) + (rest.length ? `<details><summary>${tr(`${rest.length} weitere Angaben`, `${rest.length} more items`)}</summary>${table(rest)}</details>` : "");
  return `<li><strong>${esc(title)}</strong> ${esc(op(e))}, Version ${e.version}${e.system ? ` · ${esc(e.system)}` : ""}
    <span class="sub">${when(e.at)} · ${esc([e.user, word(e.role ?? "")].filter(Boolean).join(", "))} · ${esc(word(e.source))} · ${tr("Eintrag", "Entry")} ${e.seq}, <span class="mono" title="${esc(e.hash)}">${esc(e.hash.slice(0, 12))}</span></span>
    ${values}<div class="assist-bar">${e.op === "gelöscht" || e.op === "angelegt" ? "" : `<button type="button" class="ghost" data-whole="${e.seq}" aria-label="${tr("Ganzen Stand ansehen", "Show whole version")}: ${esc(name)}">${tr("Ganzen Stand ansehen", "Show whole version")}</button>`}${restore}</div><div data-state="${e.seq}"></div></li>`;
}

function choices(found) {
  const fill = (id, all, list) => { const now = $(id).value; $(id).innerHTML = option("", all, now) + list.map((x) => option(x.id ?? x, word(x.label ?? x), now)).join(""); };
  fill("t-system", tr("Alle KI-Anwendungen", "All AI applications"), found.systems);
  fill("t-object", tr("Alle Bereiche", "All areas"), found.objects);
  fill("t-user", tr("Alle Personen", "All people"), found.users);
  fill("t-source", tr("Alle Quellen", "All sources"), found.sources);
}

async function load(more = false) {
  const mine = ++request, chosen = filters();
  try {
    const found = await api.trail(more ? { ...chosen, before: entries.at(-1).seq } : chosen);
    if (mine !== request) return;         // inzwischen anders gefiltert
    entries = more ? [...entries, ...found.entries] : found.entries;
    ({ settings } = found);
    choices(found.filters);
    $("t-keep").value = settings.keep;
    $("t-keep").max = settings.most;
    $("t-keep-form").querySelector("button").hidden = !state.user.admin;
    $("t-keep").disabled = !state.user.admin;
    $("t-list").innerHTML = entries.map(entryHtml).join("");
    $("t-more").hidden = !found.more;
    $("t-count").textContent = found.total ? tr(`${entries.length} von ${found.total} Einträgen, neueste zuerst`, `${entries.length} of ${found.total} entries, newest first`) : tr("Kein Eintrag passt zu Suche und Filter.", "No entry matches search and filters.");
    $("t-exempt").innerHTML = Object.entries(found.exempt).map(([name, why]) => `<li><span class="mono">${esc(name)}</span> ${esc(why)}</li>`).join("") + `<li>${tr("Kennwörter und Schlüssel, sie stehen nirgends im Klartext", "Passwords and keys, they are never stored in plain text")}</li>`;
    for (const kind of ["xlsx", "jsonl"]) $(`t-${kind}`).href = api.trailUrl(kind, chosen);
  } catch (err) { $("t-msg").innerHTML = errorHtml(err.message); }
}

async function check() {
  try {
    const c = await api.trailCheck();
    $("t-check").classList.toggle("status-err", !c.ok);
    $("t-check").textContent = (c.ok ? tr(`Unverändert: Alle ${c.checked} Einträge sind lückenlos verkettet.`, `Intact: all ${c.checked} entries form an unbroken chain.`) : tr(`Achtung, das Protokoll stimmt nicht mehr. ${c.problem}`, `Warning, the log no longer adds up. ${c.problem}`))
      + (c.outside ? tr(` ${c.outside} Änderungen kamen an KIMS vorbei direkt in die Datenbank, Quelle „an KIMS vorbei geändert“.`, ` ${c.outside} changes were made directly in the database, bypassing KIMS.`) : "");
  } catch (err) { $("t-check").innerHTML = errorHtml(err.message); }
}

export async function openTrail() {
  const jump = preset;
  if (jump) { reset(); $("t-system").innerHTML = option(jump, "", jump); preset = null; }
  $("t-msg").textContent = "";
  await Promise.all([load(), check()]);
  if (jump) setTimeout(() => { $("trail-panel").scrollIntoView({ block: "start" }); $("trail-panel").querySelector("h2").focus({ preventScroll: true }); });
}

function reset() {
  for (const f of [...FILTERS, "since", "until"]) $(`t-${f}`).value = "";
}

async function restore(button) {
  if (!button.dataset.sure) { button.dataset.sure = "1"; button.textContent = tr("Wirklich wiederherstellen", "Really restore"); button.setAttribute("aria-label", `${button.textContent}: ${button.dataset.name}`); return; }      // erst der zweite Klick zählt
  try {
    const done = await api.restore(button.dataset.restore);
    await Promise.all([load(), check()]);
    $("t-msg").textContent = tr(`${done.object}: Version ${done.version} ist wiederhergestellt und steht als neue Version im Protokoll.`, `${done.object}: version ${done.version} has been restored and is in the log as a new version.`)
      + (done.together ? tr(` Zusammen gelöscht, zusammen zurück: ${done.together} weitere Einträge.`, ` Deleted together, back together: ${done.together} more entries.`) : "");
  } catch (err) { $("t-msg").innerHTML = errorHtml(err.message); }
  $("t-msg").scrollIntoView({ block: "center" });
}

async function whole(seq) {
  const box = document.querySelector(`[data-state="${seq}"]`);
  if (box.innerHTML) { box.innerHTML = ""; return; }
  try {
    const { parts } = await api.trailState(seq);
    box.innerHTML = `<table><thead><tr><th scope="col">${tr("Angabe", "Item")}</th><th scope="col">${tr("Wert", "Value")}</th></tr></thead><tbody>${parts.map((p) => `<tr><th scope="row">${esc(p.field)}</th><td>${esc(nice(p.value))}</td></tr>`).join("")}</tbody></table>`;
  } catch (err) { box.innerHTML = errorHtml(err.message); }
}

export function initTrail() {
  $("t-filters").addEventListener("input", (e) => { clearTimeout(waiting); waiting = setTimeout(() => load(), e.target.type === "search" ? 300 : 0); });
  $("t-reset").addEventListener("click", () => { reset(); load(); });
  $("t-more").addEventListener("click", () => load(true));
  $("t-list").addEventListener("click", (e) => {
    const button = e.target.closest("button");
    if (button?.dataset.restore) restore(button);
    if (button?.dataset.whole) whole(button.dataset.whole);
  });
  $("t-keep-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await api.saveKeep(settings.revision, Number($("t-keep").value));
      await load();
      $("t-msg").textContent = tr("Gespeichert.", "Saved.");
    } catch (err) { $("t-msg").innerHTML = errorHtml(err.message); }
  });
}
