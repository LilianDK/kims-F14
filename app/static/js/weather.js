// Was in den Aktionswochen fällt: Es stapelt sich auf den Oberkanten der Fenster. Bleibt jede Eingabe aus, legt es sich nach und nach
// über alles, nach 15 Minuten ist die Seite zugedeckt. Maus oder Finger wischen es weg, Esc oder der Knopf räumen alles auf einmal ab.
// Reine Zierde: Für Vorleseprogramme verborgen, Klicks gehen durch, nur auf ganz verdeckte Stellen nicht.
import { $ } from "./dom.js";

const FULL = 15 * 60, CALM = 60;                 // Sekunden ohne Eingabe: ab CALM bleibt etwas liegen, bei FULL ist alles zugedeckt
const EDGES = ".panel, .stat, .figure", TEXTS = ".page h1, .lead, .detail-head, .stats-head .hint, .figures";      // hinter Text auf dem Muster verblasst alles
const PILE = 40, BIN = 4, HIGHEST = 24, BRUSH = 46, LAYERS = 6;     // Pixel, LAYERS = wie oft jede Stelle im Schnitt getroffen wird
const AUTUMN = ["#c4691c", "#a83c22", "#d79a24", "#8c5a2b", "#b9801f"];
const PETAL = new Path2D("M0 6C-4 4-6-1-5-5C-4-7-2-8-.5-6.500C0-6 0-6 .5-6.500C2-8 4-7 5-5C6-1 4 4 0 6Z");
const LEAVES = [new Path2D("M0 9C-1 6-6 5-6-1C-6-5-2-8 0-11C2-8 6-5 6-1C6 5 1 6 0 9Z"),        // Buche
  new Path2D("M0 5L-5 6L-4 3L-10 1L-8-1L-10-5L-6-4L-5-7L-2-4L-3-10L0-13L3-10L2-4L5-7L6-4L10-5L8-1L10 1L4 3L5 6Z")];      // Ahorn
const random = (from, to) => from + Math.random() * (to - from);

// count = Höchstzahl in der Luft auf 1500 x 1000 Pixel, speed in Pixeln je Sekunde, gain = wie stark ein Stück den Haufen erhöht,
// cover = Größe beim Zudecken, area = Fläche eines Stücks dabei
export const KINDS = {
  petals: { count: 46, speed: 34, gain: 2.2, cover: 2.6, area: 620,
    draw(ctx, p, look) { ctx.scale(p.size, p.size * (0.35 + 0.65 * Math.abs(Math.cos(p.flip)))); ctx.fillStyle = look.petal; ctx.strokeStyle = look.petalLine; ctx.lineWidth = 0.7; ctx.fill(PETAL); ctx.stroke(PETAL); } },
  leaves: { count: 30, speed: 46, gain: 3, cover: 2.2, area: 900,
    draw(ctx, p) {
      ctx.scale(p.size * (0.4 + 0.6 * Math.abs(Math.cos(p.flip))), p.size);
      ctx.fillStyle = AUTUMN[p.kind % AUTUMN.length]; ctx.fill(LEAVES[p.kind % 2]);
      ctx.strokeStyle = "rgba(60,30,10,.45)"; ctx.lineWidth = 0.7; ctx.beginPath(); ctx.moveTo(0, 11); ctx.lineTo(0, -7); ctx.stroke();
    } },
  snow: { count: 120, speed: 30, gain: 1.1, cover: 7, area: 560,
    draw(ctx, p, look) { ctx.beginPath(); ctx.arc(0, 0, p.size * 2.1, 0, 7); ctx.fillStyle = look.snow; ctx.fill(); ctx.strokeStyle = look.snowLine; ctx.lineWidth = 0.6 / Math.max(1, p.size / 2); ctx.stroke(); } },
};

let kind = null, name = "", pieces = [], piles = new Map(), edges = [], look = {}, sprites = [];
let frame = 0, last = 0, lastInput = performance.now(), placed = 0, covered = 0, rush = 0, hand = null, blocked = false, running = false;
const ratio = () => Math.min(2, devicePixelRatio || 1);
const canvas = (width, height) => Object.assign(document.createElement("canvas"), { width: Math.ceil(width * ratio()), height: Math.ceil(height * ratio()) });
const front = () => $("cover"), sky = () => $("season");

function piece(anywhere) {
  return { x: random(-60, innerWidth), y: anywhere ? random(-innerHeight * 0.4, innerHeight) : random(-60, -12), size: random(0.75, 1.25), kind: Math.floor(random(0, 10)), turn: random(0, 6), spin: random(-0.9, 0.9),
    flip: random(0, 6), wave: random(0, 6), pace: random(0.7, 1.3), clear: 1, missed: null };
}

export function colors() {
  const style = getComputedStyle(document.documentElement), get = (k) => style.getPropertyValue(k).trim();
  look = { petal: get("--petal"), petalLine: get("--petal-line"), snow: get("--snow"), snowLine: get("--snow-line") };
  sprites = !kind ? [] : Array.from({ length: 16 }, (_, n) => {        // fertige Bilder, damit das Zudecken wenig Arbeit macht
    const size = 60, image = canvas(size, size), ctx = image.getContext("2d");
    ctx.setTransform(ratio(), 0, 0, ratio(), (size / 2) * ratio(), (size / 2) * ratio());
    ctx.rotate(random(0, 6.3));
    kind.draw(ctx, { size: kind.cover * random(0.8, 1.15), kind: n, flip: random(-0.4, 0.4) }, look);
    return image;
  });
}

// ---------- Haufen auf den Oberkanten ----------
const keyOf = (el, n) => el.id || `${el.closest("main > div[id]")?.id}-${el.classList[0]}-${n}`;     // Kacheln werden neu gezeichnet, ihr Haufen bleibt
function findEdges() {
  edges = [...document.querySelectorAll(EDGES)].map((el, n) => ({ key: keyOf(el, n), box: el.getBoundingClientRect() })).filter(({ box }) => box.width && box.top > 60 && box.top < innerHeight);
}

function pileOf(edge) {
  let pile = piles.get(edge.key);
  if (pile?.width === Math.round(edge.box.width)) return pile;
  const width = Math.round(edge.box.width), old = pile;
  pile = { width, image: canvas(width, PILE), heights: new Float32Array(Math.ceil(width / BIN)) };
  if (old) { pile.image.getContext("2d").drawImage(old.image, 0, 0); pile.heights.set(old.heights.subarray(0, pile.heights.length)); }
  piles.set(edge.key, pile);
  return pile;
}

function land(edge, p) {
  const pile = pileOf(edge), { heights } = pile;
  let bin = Math.max(1, Math.min(heights.length - 2, Math.floor((p.x - edge.box.left) / BIN)));
  for (let n = 0; n < 12; n++) {                 // rutscht zur tieferen Seite, so bleiben Haufen flach
    const next = heights[bin - 1] < heights[bin + 1] ? bin - 1 : bin + 1;
    if (heights[bin] - heights[next] < 1.5 || next < 1 || next > heights.length - 2) break;
    bin = next;
  }
  const height = heights[bin];
  if (height > HIGHEST) return;
  const ctx = pile.image.getContext("2d"), r = ratio(), x = (bin + 0.5) * BIN;
  if (name === "snow") { ctx.setTransform(r, 0, 0, r, 0, 0); ctx.fillStyle = look.snow; ctx.fillRect(x - 5, PILE - height, 10, height + 1); }
  ctx.setTransform(r, 0, 0, r, x * r, (PILE - height) * r);
  ctx.rotate(p.turn);
  kind.draw(ctx, { ...p, size: name === "snow" ? 1.7 : p.size, flip: name === "snow" ? 0 : random(-0.7, 0.7) }, look);
  for (let n = -3; n <= 3; n++) if (heights[bin + n] !== undefined) heights[bin + n] += kind.gain * (1 - Math.abs(n) / 4);
}

// ---------- Zudecken ohne Eingaben ----------
function stamp(x, y) {
  const image = sprites[Math.floor(Math.random() * sprites.length)];
  front().getContext("2d").drawImage(image, x * ratio() - image.width / 2, y * ratio() - image.height / 2);
}

const small = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
/** Anteil der verdeckten Fläche, grob gemessen. Liefert auch die freien Stellen. */
function measure() {
  const cols = 60, rows = 40, free = [];
  Object.assign(small.canvas, { width: cols, height: rows });
  small.drawImage(front(), 0, 0, cols, rows);
  const data = small.getImageData(0, 0, cols, rows).data;
  let sum = 0;
  for (let n = 0; n < cols * rows; n++) { sum += data[n * 4 + 3]; if (data[n * 4 + 3] < 252) free.push([((n % cols) + 0.5) / cols, (Math.floor(n / cols) + 0.5) / rows]); }
  covered = sum / 255 / cols / rows;
  $("cover-clear").hidden = covered < 0.02;
  return free;
}

/** share: 0 = eben erst ruhig, 1 = 15 Minuten vorbei. Anfangs sehr wenig, damit sich in Ruhe lesen lässt. */
function settle(share) {
  const wanted = Math.round((Math.min(1, share) ** 2.5 * LAYERS * innerWidth * innerHeight) / kind.area);
  for (; placed < wanted; placed++) stamp(random(0, innerWidth), innerHeight * (1 - Math.random() ** 1.3));       // von unten her dichter
  if (share >= 1 && covered < 0.999) for (const [x, y] of measure()) stamp((x + random(-0.01, 0.01)) * innerWidth, (y + random(-0.015, 0.015)) * innerHeight);
}

const erase = (ctx, draw) => { ctx.save(); ctx.globalCompositeOperation = "destination-out"; ctx.globalAlpha = 1; draw(ctx); ctx.restore(); };
function wipe(x, y) {
  const from = hand && performance.now() - hand.at < 200 ? hand : { x, y }, r = ratio();
  hand = { x, y, at: performance.now() };
  if (covered > 0) erase(front().getContext("2d"), (ctx) => { ctx.lineCap = "round"; ctx.lineWidth = BRUSH * 2 * r; ctx.beginPath(); ctx.moveTo(from.x * r, from.y * r); ctx.lineTo(x * r + 0.01, y * r); ctx.stroke(); });
  for (const edge of edges) {
    const pile = piles.get(edge.key), { box } = edge, left = Math.min(from.x, x) - 22 - box.left, right = Math.max(from.x, x) + 22 - box.left;
    if (!pile || y < box.top - PILE - 8 || y > box.top + 16 || right < 0 || left > box.width) continue;
    erase(pile.image.getContext("2d"), (ctx) => { ctx.setTransform(r, 0, 0, r, 0, 0); ctx.fillRect(left, 0, right - left, PILE); });
    pile.heights.fill(0, Math.max(0, Math.floor(left / BIN)), Math.max(0, Math.ceil(right / BIN)));
  }
}

/** Alles auf einmal abräumen */
export function clearAll() {
  front().getContext("2d").clearRect(0, 0, front().width, front().height);
  piles = new Map();
  placed = covered = rush = 0;
  lastInput = performance.now();
  $("cover-clear").hidden = true;
  if (kind) paint();
}

// ---------- Bild für Bild ----------
function step(p, time, seconds) {
  const before = p.y;
  p.x += (Math.sin(time / 2600 + p.wave) * 16 + 12) * seconds * p.pace;
  p.y += kind.speed * p.pace * seconds;
  p.turn += p.spin * seconds; p.flip += seconds * 1.6 * p.pace;
  for (const edge of edges) {
    const { box, key } = edge, pile = piles.get(key), top = box.top - (pile?.heights[Math.floor((p.x - box.left) / BIN)] ?? 0);
    if (p.missed === key || p.x < box.left + 4 || p.x > box.right - 4 || before > box.top || p.y < top) continue;
    if (Math.random() < 0.7) { land(edge, p); Object.assign(p, piece()); } else p.missed = key;       // der Rest fällt hinter dem Fenster weiter
    return;
  }
  if (p.y > innerHeight + 20 || p.x > innerWidth + 40) Object.assign(p, piece());
}

function resize() {
  const width = Math.round(innerWidth * ratio()), height = Math.round(innerHeight * ratio());
  if (sky().width === width && sky().height === height) return;
  Object.assign(sky(), { width, height });
  const old = canvas(1, 1);
  Object.assign(old, { width: front().width, height: front().height });
  if (covered > 0) old.getContext("2d").drawImage(front(), 0, 0);
  Object.assign(front(), { width, height });
  if (covered > 0) front().getContext("2d").drawImage(old, 0, 0, width, height);
}

function paint() {
  const ctx = sky().getContext("2d"), r = ratio(), texts = [...document.querySelectorAll(TEXTS)].map((el) => el.getBoundingClientRect()).filter((box) => box.width);
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.globalAlpha = 1;
  ctx.clearRect(0, 0, sky().width, sky().height);
  for (const edge of edges) { const pile = piles.get(edge.key); if (pile) ctx.drawImage(pile.image, edge.box.left * r, (edge.box.top - PILE + 2) * r); }
  for (const p of pieces) {
    if (p.y < -20) continue;
    const behind = texts.some((box) => p.x > box.left - 14 && p.x < box.right + 14 && p.y > box.top - 14 && p.y < box.bottom + 14);
    p.clear += Math.max(-0.08, Math.min(0.08, (behind ? 0.12 : 1) - p.clear));
    ctx.setTransform(r, 0, 0, r, p.x * r, p.y * r);
    ctx.globalAlpha = p.clear;
    ctx.rotate(p.turn);
    kind.draw(ctx, p, look);
  }
}

let counted = 0;
function tick(time) {
  frame = requestAnimationFrame(tick);
  if (time - last < 32) return;                  // etwa 30 Bilder je Sekunde reichen
  const seconds = Math.min(0.1, (time - last) / 1000), idle = (time - lastInput) / 1000;
  last = time;
  resize();
  findEdges();
  for (const p of pieces) step(p, time, seconds);
  if (rush) { rush = Math.min(1, rush + seconds / 14); settle(rush); if (rush === 1 && covered >= 0.999) rush = 0; }       // Vorschau: 15 Minuten in 14 Sekunden
  else if (idle > CALM) settle((idle - CALM) / (FULL - CALM));
  sky().classList.toggle("front", rush > 0 || idle > CALM);
  if (time - counted > 500 && (placed || covered)) { counted = time; measure(); }
  paint();
}

/** Läuft, solange go wahr ist. Angehalten bleibt liegen, was liegt, und lässt sich weiter wegwischen. */
export function run(go) {
  cancelAnimationFrame(frame);
  running = go && !!kind;
  if (!kind) return;
  resize();
  findEdges();
  if (!running) { paint(); return; }
  const idle = (performance.now() - lastInput) / 1000;
  if (idle > CALM) settle((idle - CALM) / (FULL - CALM));       // Tab war im Hintergrund: Versäumtes nachholen
  last = performance.now();
  frame = requestAnimationFrame(tick);
}

export function setKind(id) {
  name = id; kind = KINDS[id] ?? null;
  colors();
  clearAll();
  pieces = kind ? Array.from({ length: Math.round(kind.count * Math.min(1.4, (innerWidth * innerHeight) / 1500000)) }, () => piece(true)) : [];
}

export const fastForward = () => { if (kind) { placed = 0; rush = 0.001; } };

function touched() {
  lastInput = performance.now();
  if (!rush) placed = 0;                         // die Ruhezeit beginnt von vorn
}
const hides = (x, y) => covered > 0 && front().getContext("2d").getImageData(Math.floor(x * ratio()), Math.floor(y * ratio()), 1, 1).data[3] > 128;
function uncover(el) {
  if (!(covered > 0) || !el || el === document.body) return;
  const box = el.getBoundingClientRect(), r = ratio();
  erase(front().getContext("2d"), (ctx) => ctx.fillRect((box.left - 16) * r, (box.top - 16) * r, (box.width + 32) * r, (Math.min(box.height, innerHeight) + 32) * r));
}

export function initWeather() {
  const seen = (e) => { if (!kind) return; if (e.type === "pointermove" && hand && e.clientX === hand.x && e.clientY === hand.y) return; touched(); wipe(e.clientX, e.clientY); if (!running) { measure(); paint(); } };
  addEventListener("pointermove", seen, { passive: true });
  addEventListener("touchmove", (e) => { const t = e.touches[0]; if (kind && t) { touched(); wipe(t.clientX, t.clientY); } }, { passive: true });       // beim Scrollen meldet der Finger kein pointermove
  addEventListener("pointerdown", (e) => { if (!kind) return; blocked = !e.target.closest("#cover-clear, dialog") && hides(e.clientX, e.clientY); seen(e); }, { capture: true });
  for (const type of ["mousedown", "click"]) addEventListener(type, (e) => { if (blocked && e.detail) { e.preventDefault(); e.stopPropagation(); if (type === "click") blocked = false; } }, { capture: true });      // kein Klick auf Verdecktes
  addEventListener("wheel", () => kind && touched(), { passive: true });
  addEventListener("keydown", (e) => {
    if (!kind) return;
    touched();
    if (e.key === "Escape" && covered > 0 && !document.querySelector("dialog[open]")) clearAll(); else uncover(document.activeElement);
  });
  addEventListener("focusin", (e) => kind && uncover(e.target));
  $("cover-clear").addEventListener("click", () => { clearAll(); $("inhalt").focus({ preventScroll: true }); });
}
