// Reiter der Detailseite. Pfeiltasten wechseln, wie es Vorleseprogramme bei Reitern ansagen
import { $ } from "./dom.js";

const tabs = () => [...$("tabs").querySelectorAll('[role="tab"]')];
const paneOf = (tab) => $(tab.getAttribute("aria-controls"));
let onShow = () => {};

export function showTab(name, focus = false) {
  for (const tab of tabs()) {
    const on = tab.id === `tab-${name}`;
    tab.setAttribute("aria-selected", on);
    tab.tabIndex = on ? 0 : -1;
    paneOf(tab).hidden = !on;
    if (on) { onShow(paneOf(tab)); if (focus) tab.focus(); }
  }
}

/** Reiter ohne Inhalt für diese Rolle weglassen */
export function hideEmptyTabs() {
  for (const tab of tabs()) tab.hidden = [...paneOf(tab).children].every((part) => part.hidden);
}

/** shown bekommt den Bereich, der gerade sichtbar wurde */
export function initTabs(shown) {
  onShow = shown;
  $("tabs").addEventListener("click", (e) => {
    const tab = e.target.closest('[role="tab"]');
    if (tab) showTab(tab.id.slice(4));
  });
  $("tabs").addEventListener("keydown", (e) => {
    const all = tabs().filter((t) => !t.hidden), now = all.indexOf(document.activeElement);
    const next = { ArrowRight: (now + 1) % all.length, ArrowLeft: (now - 1 + all.length) % all.length, Home: 0, End: all.length - 1 }[e.key];
    if (next === undefined || now < 0) return;
    e.preventDefault();
    showTab(all[next].id.slice(4), true);
  });
}
