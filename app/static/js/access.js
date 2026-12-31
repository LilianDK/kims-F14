// Rollen und Rechte in der Verwaltung, nur für Admins: Personen zuordnen und die Rechte je Rolle als Matrix pflegen
import { $, errorHtml, esc, moment, option } from "./dom.js";
import { api } from "./api.js";
import { nameOf, state } from "./state.js";
import { tr, word } from "./lang.js";

const ADMIN = "admin", EXPORT = "action.export";
const WORDS = { "": "–", read: "lesen", edit: "bearbeiten", yes: "ja" };
let data = null;                    // Stand vom Server
const changed = new Map();          // Rolle -> geänderte Kopie, bis gespeichert wird

export const accessDirty = () => changed.size > 0;
export const discardAccess = () => changed.clear();

const current = (role) => changed.get(role.id) ?? role;
const groups = () => data.resources.reduce((all, r) => all.set(r.group, [...(all.get(r.group) ?? []), r]), new Map());
const rightOf = (role, r) => (role.id === ADMIN && r.id !== EXPORT ? r.levels.at(-1) : current(role).rights[r.id] ?? "");

function cell(role, r) {
  const now = rightOf(role, r);
  if (role.id === ADMIN && r.id !== EXPORT) return `<td><span class="right right-${now}">${WORDS[now]}</span></td>`;
  return `<td><select class="right right-${now}" data-role="${esc(role.id)}" data-right="${esc(r.id)}" aria-label="${esc(role.name)}: ${esc(word(r.label))}">${r.levels.filter((l) => l || !r.least).map((l) => option(l, WORDS[l], now)).join("")}</select></td>`;
}

/** Gruppenzeile: gemeinsames Recht aller Zeilen darunter oder "gemischt" */
function groupCell(role, name, rows) {
  if (role.id === ADMIN) return "<td></td>";
  const all = new Set(rows.map((r) => rightOf(role, r))), now = all.size === 1 ? [...all][0] : "mixed", levels = [...new Set(rows.flatMap((r) => r.levels))];
  return `<td><select class="right" data-role="${esc(role.id)}" data-group="${esc(name)}" aria-label="${tr(`${esc(role.name)}: alles unter ${esc(name)}`, `${esc(role.name)}: everything under ${esc(word(name))}`)}">${now === "mixed" ? option("mixed", "gemischt", now) : ""}${levels.map((l) => option(l, WORDS[l], now)).join("")}</select></td>`;
}

function renderMatrix() {
  const table = $("ac-table"), closed = new Set([...table.querySelectorAll("[data-toggle][aria-expanded=false]")].map((b) => b.dataset.toggle)), first = !table.rows.length;
  if (first) for (const name of [...groups().keys()]) if (![tr("Ansichten", "Views"), tr("Aktionen", "Actions")].includes(name)) closed.add(name);
  table.innerHTML = `<thead><tr><th scope="col">${tr("Recht", "Right")}</th>${data.roles.map((role) => `<th scope="col"><span class="role-name">${esc(current(role).name)}</span>${role.id === ADMIN ? tr('<span class="sub">steht fest</span>', '<span class="sub">fixed</span>') : `
      <select class="right" data-role="${esc(role.id)}" data-scope aria-label="${tr(`${esc(role.name)}: gilt für`, `${esc(role.name)}: applies to`)}">${Object.entries(data.scopes).map(([k, label]) => option(k, label, current(role).scope)).join("")}</select>
      <span class="role-tools"><button type="button" class="expand" data-rename="${esc(role.id)}" aria-label="${tr(`${esc(role.name)} umbenennen`, `Rename ${esc(role.name)}`)}">${tr("Umbenennen", "Rename")}</button>
      ${role.id === data.default_role ? "" : `<button type="button" class="expand" data-remove-role="${esc(role.id)}" aria-label="${tr(`${esc(role.name)} löschen`, `Delete ${esc(role.name)}`)}">${tr("Löschen", "Delete")}</button>`}</span>`}</th>`).join("")}</tr></thead>`
    + [...groups()].map(([name, rows]) => `<tbody><tr class="group"><th scope="rowgroup"><button type="button" class="expand" data-toggle="${esc(name)}" aria-expanded="${!closed.has(name)}"><span aria-hidden="true">${closed.has(name) ? "▸" : "▾"}</span> ${esc(name)} (${rows.length})</button></th>
      ${data.roles.map((role) => groupCell(role, name, rows)).join("")}</tr>
      ${closed.has(name) ? "" : rows.map((r) => `<tr><th scope="row">${esc(word(r.label))}${r.hint ? `<span class="sub">${esc(r.hint)}</span>` : ""}</th>${data.roles.map((role) => cell(role, r)).join("")}</tr>`).join("")}</tbody>`).join("");
  $("ac-save").hidden = $("ac-discard").hidden = !changed.size;
}

function renderPeople() {
  const opened = new Set([...$("ac-people").querySelectorAll("details[open]")].map((d) => d.closest("[data-person]").dataset.person));
  const roles = data.roles.filter((r) => r.id !== ADMIN);
  $("ac-default").textContent = `„${data.roles.find((r) => r.id === data.default_role).name}“`;
  $("ac-people").innerHTML = data.people.map((p, n) => {
    const own = data.roles.find((r) => r.id === p.role_id)?.scope === "own";
    return `<div class="ds-entry person" data-person="${esc(p.name)}"><div><strong>${esc(p.name)}</strong>
      ${own && !p.systems.length ? tr('<span class="sub">Sieht noch nichts: Bitte Anwendungen zuordnen.</span>', '<span class="sub">Sees nothing yet: please assign applications.</span>') : ""}
      <details ${opened.has(p.name) ? "open" : ""}><summary>${tr(`${p.systems.length} zugeordnete KI-Anwendungen`, `${p.systems.length} assigned AI applications`)}${own ? "" : tr(" (die Rolle sieht alle)", " (the role sees all)")}</summary><div class="checks">${state.systems.map((s) =>
      `<label><input type="checkbox" value="${esc(s.id)}" ${p.systems.includes(s.id) ? "checked" : ""}> ${esc(nameOf(s.id))}</label>`).join("")}</div></details></div>
      <label class="visually-hidden" for="ac-p-${n}">${tr(`Rolle von ${esc(p.name)}`, `Role of ${esc(p.name)}`)}</label><select class="input auto" id="ac-p-${n}">${roles.map((r) => option(r.id, r.name, p.role_id)).join("")}</select>
      <button type="button" class="ghost" data-remove-person aria-label="${tr(`${esc(p.name)} entfernen`, `Remove ${esc(p.name)}`)}">${tr("Entfernen", "Remove")}</button></div>`;
  }).join("") || tr('<p class="hint">Noch hat sich niemand außer Admins angemeldet.</p>', '<p class="hint">Nobody except administrators has signed in yet.</p>');
}

function render() {
  renderMatrix();
  renderPeople();
  $("ac-copy").innerHTML = option("", tr("keine", "none"), "") + data.roles.filter((r) => r.id !== ADMIN).map((r) => option(r.id, r.name, "")).join("");
  $("ac-log").innerHTML = data.log.map((l) => `<li>${esc(word(l.detail))}<span class="sub">${esc(l.user)}, ${moment(l.at)}</span></li>`).join("") || tr("<li>Noch keine Änderungen.</li>", "<li>No changes yet.</li>");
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
      head.innerHTML = `<label class="visually-hidden" for="ac-rename">${tr("Name der Rolle", "Name of the role")}</label><input id="ac-rename" class="input" maxlength="60" value="${esc(current(role).name)}">`;
      const input = $("ac-rename"), finish = (keep) => { input.onblur = null; if (keep && input.value.trim()) edit(rename, (copy) => { copy.name = input.value.trim(); }); else renderMatrix(); };
      input.onblur = () => finish(true);
      input.onkeydown = (k) => { if (k.key === "Enter" || k.key === "Escape") { finish(k.key === "Enter"); again(`[data-rename="${CSS.escape(rename)}"]`); } };
      input.select();
    }
    if (removeRole) {
      if (!button.dataset.sure) { button.dataset.sure = "1"; button.textContent = tr("Wirklich löschen", "Really delete"); return; }      // erst der zweite Klick löscht
      changed.delete(removeRole);
      await run(() => api.removeRole(removeRole), tr("Rolle gelöscht.", "Role deleted."));
    }
  });
  $("ac-save").addEventListener("click", async () => {
    for (const [id, copy] of [...changed]) if (await run(async () => { const saved = await api.saveRole(copy); changed.delete(id); return saved; }, tr("Gespeichert, gilt ab sofort.", "Saved, effective immediately.")) === false) return;
  });
  $("ac-discard").addEventListener("click", () => { changed.clear(); renderMatrix(); $("ac-msg").textContent = tr("Verworfen.", "Discarded."); });
  $("ac-role-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    if (await run(() => api.addRole($("ac-role").value, $("ac-copy").value), tr("Rolle angelegt.", "Role created."))) $("ac-role").value = "";
  });
  $("ac-person-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const name = $("ac-person").value.trim();
    if (data.people.some((p) => p.name === name)) { $("ac-msg").innerHTML = errorHtml(tr("Diese Person steht schon in der Liste.", "This person is already on the list.")); return; }
    if (await run(() => api.savePerson(name, data.default_role, []), tr("Person eingetragen.", "Person added."))) $("ac-person").value = "";
  });
  $("ac-people").addEventListener("change", (e) => {
    const entry = e.target.closest("[data-person]"), at = e.target.id || e.target.value;
    run(() => api.savePerson(entry.dataset.person, entry.querySelector("select").value, [...entry.querySelectorAll(":checked[type=checkbox]")].map((c) => c.value)), tr("Gespeichert, gilt ab sofort.", "Saved, effective immediately."))
      .then(() => [...$("ac-people").querySelectorAll("[data-person]")].find((x) => x.dataset.person === entry.dataset.person)?.querySelector(`#${CSS.escape(at)}, [value="${CSS.escape(at)}"]`)?.focus());
  });
  $("ac-people").addEventListener("click", (e) => {
    const button = e.target.closest("[data-remove-person]");
    if (!button) return;
    if (!button.dataset.sure) { button.dataset.sure = "1"; button.textContent = tr("Wirklich entfernen", "Really remove"); return; }
    run(() => api.removePerson(button.closest("[data-person]").dataset.person), tr("Zuordnung entfernt.", "Assignment removed."));
  });
}
