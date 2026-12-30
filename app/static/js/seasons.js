// Jahreszeiten: In einzelnen Wochen fallen Blütenblätter, Laub oder Schnee hinter den Fenstern herab und bleiben kurz auf deren
// Oberkanten liegen. Reine Zierde, für Vorleseprogramme verborgen und nie über Text. Neue Jahreszeit: Eintrag in SEASONS und Form in DRAW.
import { $, settings } from "./dom.js";

const day = (year, month, date) => Date.UTC(year, month - 1, date), DAY = 86400000;
/** Dritter Advent: eine Woche vor dem letzten Sonntag vor dem 25. Dezember */
const thirdAdvent = (year) => { const eve = day(year, 12, 24); return eve - new Date(eve).getUTCDay() * DAY - 7 * DAY; };
/** Kalendarischer Herbstanfang in Deutschland, astronomisch berechnet bis 2099: 22. September, in diesen Jahren der 23. */
const autumn = (year) => day(year, 9, [2026, 2027, 2030, 2031, 2034, 2035, 2038, 2039, 2043, 2047, 2051, 2055, 2059, 2063, 2067].includes(year) ? 23 : 22);

// Beginn je Jahr, Dauer immer DAYS Tage. count = Höchstzahl auf 1500 x 1000 Pixel, rest = Sekunden auf einer Kante
const DAYS = 7;
export const SEASONS = [
  { id: "petals", label: "Blütenblätter", begin: (year) => day(year, 5, 1), count: 46, speed: 34, rest: [5, 12] },
  { id: "leaves", label: "Herbstlaub", begin: autumn, count: 30, speed: 46, rest: [6, 14] },
  { id: "snow", label: "Schnee", begin: thirdAdvent, count: 120, speed: 30, rest: [14, 30] },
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

const PETAL = new Path2D("M0 6C-4 4-6-1-5-5C-4-7-2-8-.5-6.500C0-6 0-6 .5-6.500C2-8 4-7 5-5C6-1 4 4 0 6Z");
const LEAVES = [new Path2D("M0 9C-1 6-6 5-6-1C-6-5-2-8 0-11C2-8 6-5 6-1C6 5 1 6 0 9Z"),        // Buche
  new Path2D("M0 5L-5 6L-4 3L-10 1L-8-1L-10-5L-6-4L-5-7L-2-4L-3-10L0-13L3-10L2-4L5-7L6-4L10-5L8-1L10 1L4 3L5 6Z")];      // Ahorn
const AUTUMN = ["#c4691c", "#a83c22", "#d79a24", "#8c5a2b", "#b9801f"];
const random = (from, to) => from + Math.random() * (to - from);

const DRAW = {
  petals(ctx, p, look) { ctx.scale(p.size, p.size * (0.35 + 0.65 * Math.abs(Math.cos(p.flip)))); ctx.fillStyle = look.petal; ctx.strokeStyle = look.petalLine; ctx.lineWidth = 0.7; ctx.fill(PETAL); ctx.stroke(PETAL); },
  leaves(ctx, p) {
    ctx.scale(p.size * (0.4 + 0.6 * Math.abs(Math.cos(p.flip))), p.size);
    ctx.fillStyle = AUTUMN[p.kind % AUTUMN.length]; ctx.fill(LEAVES[p.kind % 2]);
    ctx.strokeStyle = "rgba(60,30,10,.45)"; ctx.lineWidth = 0.7; ctx.beginPath(); ctx.moveTo(0, 11); ctx.lineTo(0, -7); ctx.stroke();
  },
  snow(ctx, p, look) { ctx.beginPath(); ctx.arc(0, 0, p.size * 2.1, 0, 7); ctx.fillStyle = look.snow; ctx.fill(); ctx.strokeStyle = look.snowLine; ctx.lineWidth = 0.6; ctx.stroke(); },
};

const still = matchMedia("(prefers-reduced-motion: reduce)");
const EDGES = ".panel, .stat, .figure";          // Fenster, auf denen etwas liegen bleibt
const TEXTS = ".page h1, .lead, .detail-head, .stats-head .hint, .figures";     // Text direkt auf dem Hintergrund, dahinter verblasst alles
let season = null, pieces = [], frame = 0, last = 0, look = {};

const canvas = () => $("season");
function piece(width, height, anywhere) {
  return { x: random(-60, width), y: anywhere ? random(-height * 0.4, height) : random(-60, -12), size: random(0.75, 1.25), kind: Math.floor(Math.random() * 10), turn: random(0, 6), spin: random(-0.9, 0.9),
    flip: random(0, 6), wave: random(0, 6), pace: random(0.7, 1.3), alpha: 1, clear: 1, on: null, left: 0 };
}

function step(p, time, seconds, edges, width, height) {
  if (p.on) {                                    // liegt auf einem Fenster und wandert beim Scrollen mit
    const box = edges.get(p.on);
    p.left -= seconds;
    if (box && p.left > 0) { p.x = box.left + p.at; p.y = box.top - p.sink; return; }
    p.on = null; p.gone = true;                  // verweht oder schmilzt
  }
  const gust = Math.sin(time / 2600 + p.wave) * 16 + 12, before = p.y;
  p.x += (gust + (p.gone ? 26 : 0)) * seconds * p.pace;
  p.y += season.speed * p.pace * seconds * (p.gone ? -0.25 : 1);
  p.turn += p.spin * seconds; p.flip += seconds * 1.6 * p.pace;
  if (p.gone) { p.alpha -= seconds * 0.7; if (p.alpha <= 0) Object.assign(p, piece(width, height), { gone: false }); return; }
  for (const [el, box] of edges) {
    if (before > box.top || p.y < box.top - 1 || p.x < box.left + 6 || p.x > box.right - 6 || p.missed === el) continue;
    if (Math.random() < 0.6) { p.on = el; p.at = p.x - box.left; p.sink = random(0, 3); p.left = random(...season.rest); if (season.id !== "snow") p.flip = random(1.1, 1.4); }
    else p.missed = el;                          // fällt hinter diesem Fenster weiter
    return;
  }
  if (p.y > height + 20 || p.x > width + 40) Object.assign(p, piece(width, height), { missed: null });
}

function tick(time) {
  frame = requestAnimationFrame(tick);
  if (time - last < 32) return;                  // etwa 30 Bilder je Sekunde reichen
  const seconds = Math.min(0.1, (time - last) / 1000), ctx = canvas().getContext("2d"), ratio = Math.min(2, devicePixelRatio || 1), width = innerWidth, height = innerHeight;
  last = time;
  if (canvas().width !== Math.round(width * ratio) || canvas().height !== Math.round(height * ratio)) { canvas().width = Math.round(width * ratio); canvas().height = Math.round(height * ratio); }
  const edges = new Map();
  for (const el of document.querySelectorAll(EDGES)) { const box = el.getBoundingClientRect(); if (box.width && box.top > 60 && box.top < height) edges.set(el, box); }
  const texts = [...document.querySelectorAll(TEXTS)].map((el) => el.getBoundingClientRect()).filter((box) => box.width);
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.clearRect(0, 0, canvas().width, canvas().height);
  for (const p of pieces) {
    step(p, time, seconds, edges, width, height);
    if (p.y < -20) continue;
    const hidden = texts.some((box) => p.x > box.left - 14 && p.x < box.right + 14 && p.y > box.top - 14 && p.y < box.bottom + 14);
    p.clear += Math.max(-seconds * 2.5, Math.min(seconds * 2.5, (hidden ? 0.12 : 1) - p.clear));
    ctx.setTransform(ratio, 0, 0, ratio, p.x * ratio, p.y * ratio);
    ctx.globalAlpha = Math.max(0, p.alpha) * p.clear;
    ctx.rotate(p.turn);
    DRAW[season.id](ctx, p, look);
  }
  ctx.globalAlpha = 1;
}

const colors = () => { const s = getComputedStyle(document.documentElement), get = (k) => s.getPropertyValue(k).trim(); look = { petal: get("--petal"), petalLine: get("--petal-line"), snow: get("--snow"), snowLine: get("--snow-line") }; };
const paused = () => settings.get("motion") === "off";

/** Läuft nur, wenn eine Jahreszeit dran ist, Bewegung erlaubt ist und der Tab zu sehen ist */
function update() {
  cancelAnimationFrame(frame);
  document.documentElement.dataset.motion = paused() ? "off" : "on";
  canvas().hidden = !season || still.matches;
  $("motion-toggle").hidden = still.matches;     // dann bewegt sich ohnehin nichts
  $("motion-toggle").innerHTML = `<span aria-hidden="true">${paused() ? "▶" : "❚❚"}</span>`;
  $("motion-toggle").setAttribute("aria-label", paused() ? "Bewegung im Hintergrund starten" : "Bewegung im Hintergrund anhalten");
  $("motion-toggle").title = $("motion-toggle").getAttribute("aria-label");
  if (!season || still.matches || paused() || document.hidden) return;
  last = performance.now();
  frame = requestAnimationFrame(tick);
}

/** Jahreszeit setzen, ohne Angabe die von heute */
export function show(id) {
  season = id ? SEASONS.find((s) => s.id === id) : seasonOn(today());
  const count = season ? Math.round(season.count * Math.min(1.4, (innerWidth * innerHeight) / 1500000)) : 0;
  pieces = Array.from({ length: count }, () => piece(innerWidth, innerHeight, true));
  colors();
  update();
}

export function initSeasons() {
  $("motion-toggle").addEventListener("click", () => { settings.set("motion", paused() ? "on" : "off"); update(); });
  document.addEventListener("visibilitychange", update);
  still.addEventListener("change", update);
  new MutationObserver(colors).observe(document.documentElement, { attributeFilter: ["data-theme"] });
  show();
}

/** Vorschau in der Verwaltung, gilt bis zum Neuladen der Seite */
export function initPreview() {
  const format = (t) => new Date(t).toLocaleDateString("de-DE", { timeZone: "UTC", day: "numeric", month: "long", year: "numeric" });
  $("season-list").innerHTML = SEASONS.map((s) => { const [from, to] = span(s, today()); return `<li><strong>${s.label}</strong> ${format(from)} bis ${format(to)} <button type="button" class="ghost" data-season="${s.id}" aria-pressed="false">Vorschau<span class="visually-hidden">: ${s.label}</span></button></li>`; }).join("");
  $("season-list").addEventListener("click", (e) => {
    const button = e.target.closest("[data-season]");
    if (!button) return;
    const on = button.getAttribute("aria-pressed") !== "true";
    $("season-list").querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", b === button && on));
    show(on ? button.dataset.season : "");
    $("season-msg").textContent = !on ? "Vorschau beendet." : still.matches ? "Dein System ist auf reduzierte Bewegung eingestellt, deshalb bleibt die Vorschau aus."
      : paused() ? "Bewegung ist oben rechts angehalten. Bitte dort starten." : "Die Vorschau läuft auf allen Seiten, bis du sie beendest oder neu lädst.";
  });
}
