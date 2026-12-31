// Hell/Dunkel, im Browser gemerkt
import { $, settings } from "./dom.js";
import { tr } from "./lang.js";

function apply(theme) {
  document.documentElement.dataset.theme = theme;
  $("theme-toggle").innerHTML = theme === "dark" ? tr('<span aria-hidden="true">☀</span> Hell', '<span aria-hidden="true">☀</span> Light') : tr('<span aria-hidden="true">☾</span> Dunkel', '<span aria-hidden="true">☾</span> Dark');
}

export function initTheme() {
  apply(document.documentElement.dataset.theme || "light");
  $("theme-toggle").addEventListener("click", () => {
    const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    settings.set("theme", next);
    apply(next);
  });
}
