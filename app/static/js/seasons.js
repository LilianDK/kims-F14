// Jahreszeiten: Aktionswochen mit Blütenblättern, Laub oder Schnee, Schalter für jede Bewegung und Vorschau in der Verwaltung.
// Gezeichnet wird in weather.js. Neue Aktionswoche: Eintrag in SEASONS und Form in KINDS. Hintergrund je Jahreszeit: theme-init.js, wind.css
import { $, settings } from "./dom.js";
import { colors, fastForward, initWeather, run, setKind } from "./weather.js";
import { tr } from "./lang.js";

const day = (year, month, date) => Date.UTC(year, month - 1, date), DAY = 86400000;
/** Dritter Advent: eine Woche vor dem letzten Sonntag vor dem 25. Dezember */
const thirdAdvent = (year) => { const eve = day(year, 12, 24); return eve - new Date(eve).getUTCDay() * DAY - 7 * DAY; };
/** Kalendarischer Herbstanfang in Deutschland, astronomisch berechnet bis 2099: 22. September, in diesen Jahren der 23. */
const autumn = (year) => day(year, 9, [2026, 2027, 2030, 2031, 2034, 2035, 2038, 2039, 2043, 2047, 2051, 2055, 2059, 2063, 2067].includes(year) ? 23 : 22);

// Beginn je Jahr, Dauer immer DAYS Tage. year = passender Hintergrund für die Vorschau
const DAYS = 7;
const YEAR = { spring: tr("Frühling", "Spring"), summer: tr("Sommer", "Summer"), autumn: tr("Herbst", "Autumn"), winter: "Winter" };
export const SEASONS = [
  { id: "petals", label: tr("Blütenblätter", "Petals"), begin: (year) => day(year, 5, 1), year: "spring" },
  { id: "leaves", label: tr("Herbstlaub", "Autumn leaves"), begin: autumn, year: "autumn" },
  { id: "snow", label: tr("Schnee", "Snow"), begin: thirdAdvent, year: "winter" },
];

/** Heutiges Datum in Deutschland als UTC-Mitternacht */
export function today(now = new Date()) {
  const part = Object.fromEntries(new Intl.DateTimeFormat("en", { timeZone: "Europe/Berlin", year: "numeric", month: "numeric", day: "numeric" }).formatToParts(now).map((p) => [p.type, +p.value]));
  return day(part.year, part.month, part.day);
}
export const seasonOn = (date) => SEASONS.find((s) => { const begin = s.begin(new Date(date).getUTCFullYear()); return date >= begin && date < begin + DAYS * DAY; }) ?? null;
/** Nächster oder laufender Zeitraum als [Beginn, letzter Tag] */
export function span(season, date) {
  const year = new Date(date).getUTCFullYear(), begin = season.begin(year) + DAYS * DAY > date ? season.begin(year) : season.begin(year + 1);
  return [begin, begin + (DAYS - 1) * DAY];
}

const still = matchMedia("(prefers-reduced-motion: reduce)");
const paused = () => settings.get("motion") === "off";
let season = null;

/** Läuft nur, wenn eine Aktionswoche ist, Bewegung erlaubt ist und der Tab zu sehen ist */
function update() {
  const button = $("motion-toggle"), label = paused() ? tr("Bewegung im Hintergrund starten", "Start background motion") : tr("Bewegung im Hintergrund anhalten", "Pause background motion");
  document.documentElement.dataset.motion = paused() ? "off" : "on";
  $("season").hidden = $("cover").hidden = !season || still.matches;
  button.hidden = still.matches;                 // dann bewegt sich ohnehin nichts
  button.innerHTML = `<span aria-hidden="true">${paused() ? "▶" : "❚❚"}</span>`;
  button.setAttribute("aria-label", label);
  button.title = label;
  run(!!season && !still.matches && !paused() && !document.hidden);
}

/** Aktionswoche setzen, ohne Angabe die von heute */
export function show(id) {
  season = id ? SEASONS.find((s) => s.id === id) : seasonOn(today());
  setKind(still.matches ? "" : season?.id ?? "");
  update();
}

export function initSeasons() {
  initWeather();
  $("motion-toggle").addEventListener("click", () => { settings.set("motion", paused() ? "on" : "off"); update(); });
  document.addEventListener("visibilitychange", update);
  still.addEventListener("change", () => show(season?.id));
  new MutationObserver(colors).observe(document.documentElement, { attributeFilter: ["data-theme"] });
  show();
}

/** Vorschau in der Verwaltung, gilt bis zum Neuladen der Seite */
export function initPreview() {
  const format = (t) => new Date(t).toLocaleDateString(tr("de-DE", "en-GB"), { timeZone: "UTC", day: "numeric", month: "long", year: "numeric" });
  const now = document.documentElement.dataset.year, background = (year) => { document.documentElement.dataset.year = year; $("year-list").querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", b.dataset.year === year)); };
  $("year-list").innerHTML = Object.entries(YEAR).map(([id, label]) => `<button type="button" class="ghost" data-year="${id}">${label}</button>`).join("");
  background(now);
  $("year-list").addEventListener("click", (e) => { const id = e.target.closest("[data-year]")?.dataset.year; if (id && e.target.tagName === "BUTTON") background(id); });
  $("season-list").innerHTML = SEASONS.map((s) => { const [from, to] = span(s, today()); return `<li><strong>${s.label}</strong> ${tr(`${format(from)} bis ${format(to)}`, `${format(from)} to ${format(to)}`)} <button type="button" class="ghost" data-season="${s.id}" aria-pressed="false">${tr("Vorschau", "Preview")}<span class="visually-hidden">: ${s.label}</span></button></li>`; }).join("");
  $("season-list").addEventListener("click", (e) => {
    const button = e.target.closest("[data-season]");
    if (!button) return;
    const on = button.getAttribute("aria-pressed") !== "true";
    $("season-list").querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", b === button && on));
    show(on ? button.dataset.season : "");
    background(on ? season.year : now);
    $("season-rush").hidden = !on || still.matches || paused();
    $("season-msg").textContent = !on ? tr("Vorschau beendet.", "Preview ended.") : still.matches ? tr("Dein System ist auf reduzierte Bewegung eingestellt, deshalb bleibt die Vorschau aus.", "Your system is set to reduced motion, so there is no preview.")
      : paused() ? tr("Bewegung ist oben rechts angehalten. Bitte dort starten.", "Motion is paused at the top right. Please start it there.") : tr("Die Vorschau läuft auf allen Seiten, bis du sie beendest oder neu lädst.", "The preview runs on all pages until you end it or reload.");
  });
  $("season-rush").addEventListener("click", () => { fastForward(); $("season-msg").textContent = tr("In etwa 15 Sekunden ist alles zugedeckt. Dann mit der Maus wegwischen.", "In about 15 seconds everything will be covered. Then wipe it away with the mouse."); });
}
