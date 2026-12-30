// Rollen und Rechte in der Verwaltung, nur für Admins: Personen zuordnen und die Rechte je Rolle als Matrix pflegen
import { $, errorHtml, esc, moment } from "./dom.js";
import { api } from "./api.js";
import { state } from "./state.js";

const ADMIN = "admin", EXPORT = "action.export";
const WORDS = { "": "–", read: "lesen", edit: "bearbeiten", yes: "ja" };
let data = null;                    // Stand vom Server
const changed = new Map();          // Rolle -> geänderte Kopie, bis gespeichert wird

export const accessDirty = () => changed.size > 0;
export const discardAccess = () => changed.clear();

const current = (role) => changed.get(role.id) ?? role;
const groups = () => data.resources.reduce((all, r) => all.set(r.group, [...(all.get(r.group) ?? []), r]), new Map());
const rightOf = (role, r) => (role.id === ADMIN && r.id !== EXPORT ? r.levels.at(-1) : current(role).rights[r.id] ?? "");
const option = (value, label, now) => `<option value="${esc(value)}" ${value === now ? "selected" : ""}>${esc(label)}</option>`;

function cell(role, r) {
  const now = rightOf(role, r);
  if (role.id === ADMIN && r.id !== EXPORT) return `<td><span class="right right-${now}">${WORDS[now]}</span></td>`;
  return `<td><select class="right right-${now}" data-role="${esc(role.id)}" data-right="${esc(r.id)}" aria-label="${esc(role.name)}: ${esc(r.label)}">${r.levels.filter((l) => l || !r.least).map((l) => option(l, WORDS[l], now)).join("")}</select></td>`;
}

/** Gruppenzeile: gemeinsames Recht aller Zeilen darunter oder "gemischt" */
function groupCell(role, name, rows) {
  if (role.id === ADMIN) return "<td></td>";
  const all = new Set(rows.map((r) => rightOf(role, r))), now = all.size === 1 ? [...all][0] : "mixed", levels = [...new Set(rows.flatMap((r) => r.levels))];
  return `<td><select class="right" data-role="${esc(role.id)}" data-group="${esc(name)}" aria-label="${esc(role.name)}: alles unter ${esc(name)}">${now === "mixed" ? option("mixed", "gemischt", now) : ""}${levels.map((l) => option(l, WORDS[l], now)).join("")}</select></td>`;
}

function renderMatrix() {
  const table = $("ac-table"), closed = new Set([...table.querySelectorAll("[data-toggle][aria-expanded=false]")].map((b) => b.dataset.toggle)), first = !table.rows.length;
  if (first) for (const name of [...groups().keys()]) if (!["Ansichten", "Aktionen"].includes(name)) closed.add(name);
  table.innerHTML = `<thead><tr><th scope="col">Recht</th>${data.roles.map((role) => `<th scope="col"><span class="role-name">${esc(current(role).name)}</span>${role.id === ADMIN ? '<span class="sub">steht fest</span>' : `
      <select class="right" data-role="${esc(role.id)}" data-scope aria-label="${esc(role.name)}: gilt für">${Object.entries(data.scopes).map(([k, label]) => option(k, label, current(role).scope)).join("")}</select>
      <span class="role-tools"><button type="button" class="expand" data-rename="${esc(role.id)}" aria-label="${esc(role.name)} umbenennen">Umbenennen</button>
      ${role.id === data.default_role ? "" : `<button type="button" class="expand" data-remove-role="${esc(role.id)}" aria-label="${esc(role.name)} löschen">Löschen</button>`}</span>`}</th>`).join("")}</tr></thead>`
    + [...groups()].map(([name, rows]) => `<tbody><tr class="group"><th scope="rowgroup"><button type="button" class="expand" data-toggle="${esc(name)}" aria-expanded="${!closed.has(name)}"><span aria-hidden="true">${closed.has(name) ? "▸" : "▾"}</span> ${esc(name)} (${rows.length})</button></th>
      ${data.roles.map((role) => groupCell(role, name, rows)).join("")}</tr>
      ${closed.has(name) ? "" : rows.map((r) => `<tr><th scope="row">${esc(r.label)}${r.hint ? `<span class="sub">${esc(r.hint)}</span>` : ""}</th>${data.roles.map((role) => cell(role, r)).join("")}</tr>`).join("")}</tbody>`).join("");
  $("ac-save").hidden = $("ac-discard").hidden = !changed.size;
}

const nameOf = (id) => state.systems.find((s) => s.id === id)?.values.name ?? "";
function renderPeople() {
  const opened = new Set([...$("ac-people").querySelectorAll("details[open]")].map((d) => d.closest("[data-person]").dataset.person));
  const roles = data.roles.filter((r) => r.id !== ADMIN);
  $("ac-default").textContent = `„${data.roles.find((r) => r.id === data.default_role).name}“`;
  $("ac-people").innerHTML = data.people.map((p, n) => {
    const own = data.roles.find((r) => r.id === p.role_id)?.scope === "own";
    return `<div class="ds-entry person" data-person="${esc(p.name)}"><div><strong>${esc(p.name)}</strong>
      ${own && !p.systems.length ? '<span class="sub">Sieht noch nichts: Bitte Anwendungen zuordnen.</span>' : ""}
      <details ${opened.has(p.name) ? "open" : ""}><summary>${p.systems.length} zugeordnete KI-Anwendungen${own ? "" : " (die Rolle sieht alle)"}</summary><div class="checks">${state.systems.map((s) =>
      `<label><input type="checkbox" value="${esc(s.id)}" ${p.systems.includes(s.id) ? "checked" : ""}> ${esc(nameOf(s.id))}</label>`).join("")}</div></details></div>
      <label class="visually-hidden" for="ac-p-${n}">Rolle von ${esc(p.name)}</label><select class="input auto" id="ac-p-${n}">${roles.map((r) => option(r.id, r.name, p.role_id)).join("")}</select>
      <button type="button" class="ghost" data-remove-person aria-label="${esc(p.name)} entfernen">Entfernen</button></div>`;
  }).join("") || '<p class="hint">Noch hat sich niemand außer Admins angemeldet.</p>';
}

function render() {
  renderMatrix();
  renderPeople();
  $("ac-copy").innerHTML = option("", "keine", "") + data.roles.filter((r) => r.id !== ADMIN).map((r) => option(r.id, r.name, "")).join("");
  $("ac-log").innerHTML = data.log.map((l) => `<li>${esc(l.detail)}<span class="sub">${esc(l.user)}, ${moment(l.at)}</span></li>`).join("") || "<li>Noch keine Änderungen.</li>";
}

async function run(action, done) {
  try {
    data = await action();
    render();
    $("ac-msg").textContent = done;
    return true;
  } catch (err) {
    $("ac-msg").innerHTML = errorHtml(err.message);
    return false;
  }
}

export async function openAccess() {
  data = await api.access();
  changed.clear();
  $("ac-msg").textContent = "";
  $("access-panel").hidden = false;
  render();
}

/** Geänderte Kopie einer Rolle anlegen. Ist sie wieder wie vorher, zählt sie nicht als Änderung. */
function edit(id, change) {
  const role = data.roles.find((r) => r.id === id), copy = structuredClone(current(role));
  change(copy);
  copy.rights = Object.fromEntries(Object.entries(copy.rights).filter(([, v]) => v));
  const same = copy.name === role.name && copy.scope === role.scope && data.resources.every((r) => (copy.rights[r.id] ?? "") === (role.rights[r.id] ?? ""));
  if (same) changed.delete(id); else changed.set(id, copy);
  renderMatrix();
}

export function initAccess() {
  const table = $("ac-table");
  const again = (selector) => table.querySelector(selector)?.focus();      // die Tabelle wurde neu gezeichnet
  table.addEventListener("change", (e) => {
    const { role, right, group, scope } = e.target.dataset, value = e.target.value;
    if (!role || value === "mixed") return;
    edit(role, (copy) => {
      if (scope !== undefined) copy.scope = value;
      else if (right) copy.rights[right] = value;
      else for (const r of groups().get(group)) copy.rights[r.id] = r.levels.includes(value) ? value : value ? r.levels.at(-1) : r.least;      // "bearbeiten" heißt bei reinen Lesefeldern "lesen"
    });
    again(`[data-role="${CSS.escape(role)}"]${right ? `[data-right="${right}"]` : group ? `[data-group="${CSS.escape(group)}"]` : "[data-scope]"}`);
  });
  table.addEventListener("click", async (e) => {
    const button = e.target.closest("button");
    if (!button) return;
    const { toggle, rename, removeRole } = button.dataset;
    if (toggle) { button.setAttribute("aria-expanded", button.getAttribute("aria-expanded") !== "true"); renderMatrix(); again(`[data-toggle="${CSS.escape(toggle)}"]`); }
    if (rename) {
      const head = button.closest("th"), role = data.roles.find((r) => r.id === rename);
      head.innerHTML = `<label class="visually-hidden" for="ac-rename">Name der Rolle</label><input id="ac-rename" class="input" maxlength="60" value="${esc(current(role).name)}">`;
      const input = $("ac-rename"), finish = (keep) => { input.onblur = null; if (keep && input.value.trim()) edit(rename, (copy) => { copy.name = input.value.trim(); }); else renderMatrix(); };
      input.onblur = () => finish(true);
      input.onkeydown = (k) => { if (k.key === "Enter" || k.key === "Escape") { finish(k.key === "Enter"); again(`[data-rename="${CSS.escape(rename)}"]`); } };
      input.select();
    }
    if (removeRole) {
      if (!button.dataset.sure) { button.dataset.sure = "1"; button.textContent = "Wirklich löschen"; return; }      // erst der zweite Klick löscht
      changed.delete(removeRole);
      await run(() => api.removeRole(removeRole), "Rolle gelöscht.");
    }
  });
  $("ac-save").addEventListener("click", async () => {
    for (const [id, copy] of [...changed]) if (await run(async () => { const saved = await api.saveRole(copy); changed.delete(id); return saved; }, "Gespeichert, gilt ab sofort.") === false) return;
  });
  $("ac-discard").addEventListener("click", () => { changed.clear(); renderMatrix(); $("ac-msg").textContent = "Verworfen."; });
  $("ac-role-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    if (await run(() => api.addRole($("ac-role").value, $("ac-copy").value), "Rolle angelegt.")) $("ac-role").value = "";
  });
  $("ac-person-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const name = $("ac-person").value.trim();
    if (data.people.some((p) => p.name === name)) { $("ac-msg").innerHTML = errorHtml("Diese Person steht schon in der Liste."); return; }
    if (await run(() => api.savePerson(name, data.default_role, []), "Person eingetragen.")) $("ac-person").value = "";
  });
  $("ac-people").addEventListener("change", (e) => {
    const entry = e.target.closest("[data-person]"), at = e.target.id || e.target.value;
    run(() => api.savePerson(entry.dataset.person, entry.querySelector("select").value, [...entry.querySelectorAll(":checked[type=checkbox]")].map((c) => c.value)), "Gespeichert, gilt ab sofort.")
      .then(() => [...$("ac-people").querySelectorAll("[data-person]")].find((x) => x.dataset.person === entry.dataset.person)?.querySelector(`#${CSS.escape(at)}, [value="${CSS.escape(at)}"]`)?.focus());
  });
  $("ac-people").addEventListener("click", (e) => {
    const button = e.target.closest("[data-remove-person]");
    if (!button) return;
    if (!button.dataset.sure) { button.dataset.sure = "1"; button.textContent = "Wirklich entfernen"; return; }
    run(() => api.removePerson(button.closest("[data-person]").dataset.person), "Zuordnung entfernt.");
  });
}
