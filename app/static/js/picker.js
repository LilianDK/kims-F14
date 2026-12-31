// Auswahl mehrerer Einträge aus einer langen Liste: tippen, wählen, als Marke anzeigen
import { esc } from "./dom.js";
import { tr } from "./lang.js";

const lists = new Map();        // Kennung der Liste -> Map(Bezeichnung -> Verweis)

/** Mögliche Einträge einer Liste: [{ref, label}] */
export function setOptions(id, options) {
  lists.set(id, new Map(options.map((o) => [o.label, o.ref])));
  document.getElementById(id).innerHTML = options.map((o) => `<option value="${esc(o.label)}"></option>`).join("");
}

const chip = (ref, label, readonly) => `<span class="chip" data-ref="${esc(ref)}">${esc(label)}${readonly ? "" : `<button type="button" data-unpick aria-label="${tr(`${esc(label)} entfernen`, `Remove ${esc(label)}`)}">✕</button>`}</span>`;

/** list: Kennung des datalist-Elements, chosen: [{ref, label}] */
export const pickerHtml = (list, title, placeholder, chosen, readonly = false) => `<div class="picker" data-list="${list}" role="group" aria-label="${esc(title)}"><span class="chips">${chosen.map((c) => chip(c.ref, c.label, readonly)).join("")}</span>
  ${readonly ? "" : `<input class="input" list="${list}" data-pick placeholder="${esc(placeholder)}" aria-label="${tr(`${esc(title)} hinzufügen`, `Add ${esc(title)}`)}">`}</div>`;

export const picked = (root) => [...root.querySelectorAll(".picker [data-ref]")].map((c) => c.dataset.ref);

/** Einmal je Formular. Jede Änderung meldet sich wie eine Eingabe. */
export function initPickers(root) {
  const take = (input) => {
    const box = input.closest(".picker"), label = input.value.trim(), ref = lists.get(box.dataset.list)?.get(label);
    if (!ref) return;
    if (!picked(box.parentElement).includes(ref)) box.querySelector(".chips").insertAdjacentHTML("beforeend", chip(ref, label));
    input.value = "";
  };
  root.addEventListener("input", (e) => { if (e.target.matches("[data-pick]")) take(e.target); });
  root.addEventListener("keydown", (e) => { if (e.key === "Enter" && e.target.matches("[data-pick]")) e.preventDefault(); });      // nicht das Formular abschicken
  root.addEventListener("click", (e) => {
    const button = e.target.closest("[data-unpick]");
    if (!button) return;
    const box = button.closest(".picker");
    button.parentElement.remove();
    box.querySelector("[data-pick]").focus();
    box.dispatchEvent(new Event("input", { bubbles: true }));
  });
}
