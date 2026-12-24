"use strict";
const COMPS = {
  "ita-w": ["Serie A1", "w", "Italy", 'DAZN in Italy. Rai Sport shows one match per round, and the league streams selected matches on <a href="https://www.youtube.com/@LegaVolleyFemminile">YouTube</a>.', '<a href="https://en.wikipedia.org/wiki/Italian_Women%27s_Volleyball_League">Wikipedia</a>'],
  "ita-m": ["SuperLega", "m", "Italy", "VBTV worldwide. DAZN and Rai Sport show selected matches in Italy.", '<a href="https://www.legavolley.it/calendario/">Lega Volley</a>'],
  "ita-cup-m": ["Coppa Italia", "m", "Italy", "VBTV", '<a href="https://tv.volleyballworld.com/schedule">VBTV</a>'],
  "pol-w": ["TAURON Liga Kobiet", "w", "Poland", "Polsat Box Go in Poland", '<a href="https://www.tauronligakobiet.pl/games.html">TAURON Liga Kobiet</a>'],
  "pol-m": ["TAURON Liga", "m", "Poland", "VBTV outside Poland. Polsat Box Go in Poland.", '<a href="https://www.tauronliga.pl/games.html">TAURON Liga</a>'],
  "tur-w": ["Sultanlar Ligi", "w", "Turkey", 'Free on <a href="https://www.youtube.com/@tvfvoleyboltv">TVF Voleybol TV</a> on YouTube, or TRT Spor and tabii. VBTV carries some matches.', '<a href="https://tvf.org.tr/">Turkish federation</a>'],
  "tur-m": ["Efeler Ligi", "m", "Turkey", 'Free on <a href="https://www.youtube.com/@tvfvoleyboltv">TVF Voleybol TV</a> on YouTube, or TRT Spor and tabii. VBTV carries some matches.', '<a href="https://tvf.org.tr/">Turkish federation</a>'],
  "fra-w": ["Saforelle Volstar", "w", "France", '<a href="https://www.lnvtv.com/">LNV TV</a>. Sport en France shows selected matches.', '<a href="https://www.lnv.fr/competitions/saforelle-volstar">LNV</a>'],
  "fra-m": ["Alterna Volstar", "m", "France", '<a href="https://www.lnvtv.com/">LNV TV</a>. beIN Sports shows selected matches.', '<a href="https://www.lnv.fr/competitions/alterna-volstar">LNV</a>'],
  "cl-w": ["Champions League", "w", "Europe", '<a href="https://www.eurovolley.tv/">EuroVolley TV</a>, or <a href="https://championsleague.cev.eu/en/broadcasters/">your country\'s broadcaster</a>', '<a href="https://championsleague.cev.eu/en/women/">CEV</a>'],
  "cl-m": ["Champions League", "m", "Europe", '<a href="https://www.eurovolley.tv/">EuroVolley TV</a>, or <a href="https://championsleague.cev.eu/en/broadcasters/">your country\'s broadcaster</a>', '<a href="https://championsleague.cev.eu/en/men/">CEV</a>'],
  "cup-w": ["CEV Cup", "w", "Europe", '<a href="https://www.eurovolley.tv/">EuroVolley TV</a>', "Wikipedia"],
  "cup-m": ["CEV Cup", "m", "Europe", '<a href="https://www.eurovolley.tv/">EuroVolley TV</a>', "Wikipedia"],
  "ch-w": ["Challenge Cup", "w", "Europe", '<a href="https://www.eurovolley.tv/">EuroVolley TV</a>', "Wikipedia"],
  "ch-m": ["Challenge Cup", "m", "Europe", '<a href="https://www.eurovolley.tv/">EuroVolley TV</a>', "Wikipedia"],
};
const SEX = { w: "women", m: "men" };
const $ = id => document.getElementById(id);
const el = (tag, cls, txt) => { const n = document.createElement(tag); if (cls) n.className = cls; if (txt != null) n.textContent = txt; return n; };
const store = { get: k => { try { return localStorage.getItem(k); } catch { return null; } }, set: (k, v) => { try { localStorage.setItem(k, v); } catch { /* private mode */ } } };
const HOME_TZ = Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
const S = { tz: HOME_TZ, day: "", week: "", g: "", comp: "", q: "", free: false, hide: store.get("hide") === "1" };
let ALL = [], META = {}, dayFmt, timeFmt;

const plain = s => s.replace(/ı/g, "i").replace(/ł/g, "l").replace(/Ł/g, "L").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
const shift = (day, n) => { const d = new Date(day + "T12:00Z"); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };
const label = (day, opt) => new Intl.DateTimeFormat(undefined, { timeZone: "UTC", ...opt }).format(new Date(day + "T12:00Z"));
const monday = day => shift(day, -((new Date(day + "T12:00Z").getUTCDay() + 6) % 7));
const today = () => dayFmt.format(new Date());
const SAFE = /^https:\/\//;

function setZone(tz) {
  S.tz = tz;
  dayFmt = new Intl.DateTimeFormat("en-CA", { timeZone: tz, year: "numeric", month: "2-digit", day: "2-digit" });
  timeFmt = new Intl.DateTimeFormat(undefined, { timeZone: tz, hour: "numeric", minute: "2-digit" });
  for (const m of ALL) m._day = m.tbd ? m.day : dayFmt.format(m._t);
}
function passes(m) {
  return (!S.g || COMPS[m.comp][1] === S.g) && (!S.comp || m.comp === S.comp) && (!S.free || m.watch.some(w => w.cost === "free"));
}
function running(m) { const n = Date.now() - m._t; return !m.tbd && !m.score && n >= 0 && n < 9e6; }

function gameRow(m) {
  const [name, sex, where] = COMPS[m.comp];
  const li = el("li", "game");
  const meta = el("p", "meta");
  meta.append(el("b", "", `${name}, ${SEX[sex]}`), ` · ${[where, m.round, m.venue].filter(Boolean).join(" · ")}`);
  const teams = el("ul", "teams");
  const sc = m.score && !S.hide ? m.score.split("-") : null;
  [["home", 0], ["away", 1]].forEach(([k, i]) => {
    const t = el("li", sc && +sc[i] > +sc[1 - i] ? "win" : "");
    t.append(el("span", "", m[k] + (m[k + "Nat"] ? ` (${m[k + "Nat"]})` : "")));
    if (sc) t.append(el("i", "", sc[i]));
    teams.append(t);
  });
  const watch = el("div", "watch");
  for (const w of m.watch) {
    if (!SAFE.test(w.url)) continue;
    const a = el("a", w.direct ? "direct" : "", w.direct ? `Watch on ${w.name}` : w.name);
    a.href = w.url; a.target = "_blank"; a.rel = "noopener";
    const note = [w.note, w.cost === "free" ? "free" : w.cost === "sub" ? "subscription" : ""].filter(Boolean).join(", ");
    if (note) a.append(el("small", "", note));
    a.setAttribute("aria-label", `${w.name}: ${m.home} v ${m.away}${note ? ", " + note : ""}`);
    watch.append(a);
  }
  if (!watch.children.length) watch.append(el("span", "none", "Broadcaster not announced"));
  li.append(meta, teams, watch);
  if (sc && m.sets && m.sets.length) li.append(el("p", "sets", m.sets.join("  ")));
  return li;
}
function slots(ms) {
  const box = document.createDocumentFragment(), by = new Map();
  for (const m of ms) { const k = m.tbd ? "tbd" : +m._t; by.has(k) ? by.get(k).push(m) : by.set(k, [m]); }
  const keys = [...by.keys()].sort((a, b) => (a === "tbd") - (b === "tbd") || a - b);
  for (const k of keys) {
    const s = el("section", "slot"), h = el("h3", "", k === "tbd" ? "TBC" : timeFmt.format(k)), ul = el("ul", "games");
    if (k === "tbd") h.append(el("small", "", "time not set"));
    else if (by.get(k).some(running)) h.append(el("small", "on", "On now"));
    by.get(k).forEach(m => ul.append(gameRow(m)));
    s.append(h, ul); box.append(s);
  }
  return box;
}
const plural = n => `${n} match${n === 1 ? "" : "es"}`;
let limit = 40;
function drawSearch(list) {
  const words = plain(S.q).split(/\s+/).filter(Boolean);
  const hit = ALL.filter(m => passes(m) && words.every(w => m._s.includes(w)));
  const now = today(), next = hit.filter(m => m._day >= now), past = hit.filter(m => m._day < now).reverse();
  $("title").textContent = hit.length ? `${plural(next.length)} coming up, ${past.length} played for “${S.q}”` : `No matches for “${S.q}”`;
  if (!hit.length) { const e = el("div", "empty"); e.append(el("p", "", "Check the spelling, or clear the other filters.")); list.append(e); return; }
  const order = [...next, ...past], days = new Map();
  for (const m of order.slice(0, limit)) days.has(m._day) ? days.get(m._day).push(m) : days.set(m._day, [m]);
  for (const [d, ms] of days) { list.append(el("h3", "day", label(d, { weekday: "long", day: "numeric", month: "long", year: "numeric" })), slots(ms)); }
  if (order.length > limit) { const b = el("button", "more", "Show more matches"); b.onclick = () => { limit += 40; draw(); }; list.append(b); }
}
function drawDay(list) {
  const ms = ALL.filter(m => m._day === S.day && passes(m));
  $("title").textContent = `${label(S.day, { weekday: "long", day: "numeric", month: "long" })}: ${ms.length ? plural(ms.length) : "no matches"}`;
  if (ms.length) { list.append(slots(ms)); return; }
  const next = ALL.filter(m => m._day > S.day && passes(m)).reduce((a, m) => (!a || m._day < a ? m._day : a), "");
  const e = el("div", "empty");
  if (next) {
    e.append(el("p", "", `The next match day is ${label(next, { weekday: "long", day: "numeric", month: "long" })}.`));
    const b = el("button", "", "Go to that day"); b.onclick = () => go(next); e.append(b);
  } else e.append(el("p", "", "No later matches are scheduled yet for these filters."));
  list.append(e);
}
function drawStrip() {
  const count = {}; for (const m of ALL) if (passes(m)) count[m._day] = (count[m._day] || 0) + 1;
  const now = today(), box = $("strip"); box.replaceChildren();
  for (let i = 0; i < 7; i++) {
    const d = shift(S.week, i), n = count[d] || 0, b = el("button", d === now ? "now" : "");
    b.append(el("span", "", label(d, { weekday: "short" })), el("b", "", label(d, { day: "numeric" })), el("span", "", n || "–"));
    b.setAttribute("aria-label", `${label(d, { weekday: "long", day: "numeric", month: "long" })}, ${plural(n)}`);
    if (d === S.day && !S.q) b.setAttribute("aria-current", "date");
    b.onclick = () => go(d); box.append(b);
  }
  $("date").value = S.day;
}
function draw() {
  drawStrip();
  const list = $("list"); list.replaceChildren();
  S.q ? drawSearch(list) : drawDay(list);
  const p = new URLSearchParams();
  if (S.q) p.set("q", S.q); else if (S.day !== today()) p.set("day", S.day);
  if (S.comp) p.set("league", S.comp); if (S.g) p.set("g", S.g); if (S.free) p.set("free", "1");
  history.replaceState(null, "", p.size ? "?" + p : location.pathname);
}
function go(day) { S.day = day; S.week = monday(day); S.q = $("q").value = ""; draw(); }

function setup() {
  const zones = [...new Set([HOME_TZ, "America/New_York", "America/Chicago", "America/Denver", "America/Los_Angeles", "Europe/London", "Europe/Rome", "Europe/Istanbul", "America/Sao_Paulo", "Asia/Tokyo", "Australia/Sydney", "UTC"])];
  zones.forEach((z, i) => $("tz").append(new Option(z.split("/").pop().replace(/_/g, " ") + (i ? "" : " (your time)"), z)));
  const have = new Set(ALL.map(m => m.comp));
  $("comp").append(new Option("All competitions", ""));
  for (const place of ["Italy", "Poland", "Turkey", "France", "Europe"]) {
    const g = document.createElement("optgroup"); g.label = place === "Europe" ? "European cups" : place;
    for (const [k, c] of Object.entries(COMPS)) if (c[2] === place && have.has(k)) g.append(new Option(`${c[0]} (${SEX[c[1]]})`, k));
    $("comp").append(g);
  }
  for (const c of Object.values(COMPS)) {
    const tr = document.createElement("tr"); // COMPS is fixed text in this file, never fetched data
    tr.innerHTML = `<td>${c[0]}, ${SEX[c[1]]}<br>${c[2]}</td><td>${c[3]}</td><td>${c[4]}</td>`;
    $("guide").tBodies[0].append(tr);
  }
  const p = new URLSearchParams(location.search);
  setZone(HOME_TZ);
  S.day = /^\d{4}-\d\d-\d\d$/.test(p.get("day") || "") && !isNaN(Date.parse(p.get("day"))) ? p.get("day") : today();
  S.week = monday(S.day); S.q = p.get("q") || ""; S.g = SEX[p.get("g")] ? p.get("g") : ""; S.free = p.get("free") === "1";
  S.comp = COMPS[p.get("league")] ? p.get("league") : "";
  $("q").value = S.q; $("comp").value = S.comp; $("free").checked = S.free; $("hide").checked = S.hide;
  const seg = () => document.querySelectorAll(".seg button").forEach(b => b.setAttribute("aria-pressed", b.dataset.g === S.g));
  seg();
  document.querySelectorAll(".seg button").forEach(b => b.onclick = () => {
    S.g = b.dataset.g; if (S.comp && S.g && COMPS[S.comp][1] !== S.g) S.comp = $("comp").value = ""; seg(); draw();
  });
  $("comp").onchange = e => { S.comp = e.target.value; if (S.comp && S.g && COMPS[S.comp][1] !== S.g) { S.g = ""; seg(); } draw(); };
  $("free").onchange = e => { S.free = e.target.checked; draw(); };
  $("hide").onchange = e => { S.hide = e.target.checked; store.set("hide", S.hide ? "1" : "0"); draw(); };
  $("q").oninput = e => { S.q = e.target.value.trim(); limit = 40; draw(); };
  $("tz").onchange = e => { const was = S.day === today(); setZone(e.target.value); if (was) { S.day = today(); S.week = monday(S.day); } draw(); };
  $("prev").onclick = () => { S.week = shift(S.week, -7); drawStrip(); };
  $("next").onclick = () => { S.week = shift(S.week, 7); drawStrip(); };
  $("today").onclick = () => go(today());
  $("date").onchange = e => e.target.value && go(e.target.value);
  const gen = new Date(META.generated.replace("Z", ":00Z"));
  $("updated").textContent = `Schedule last updated ${new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(gen)}.`;
  if (Date.now() - gen > 2 * 864e5) { $("stale").hidden = false; $("stale").textContent = "This schedule hasn't updated in over two days, so times and results may be out of date."; }
}
fetch("data/matches.json", { cache: "no-cache" }).then(r => { if (!r.ok) throw new Error(r.status); return r.json(); }).then(d => {
  META = d;
  ALL = d.matches.filter(m => COMPS[m.comp]);
  for (const m of ALL) { m._t = new Date(m.start.replace("Z", ":00Z")); m._s = plain(`${m.home} ${m.away}`); m.watch = m.watch || []; }
  setup(); draw();
}).catch(e => { console.error(e); $("title").textContent = "The schedule couldn't load. Refresh the page to try again."; });
