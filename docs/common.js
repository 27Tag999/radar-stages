/* Shared by index.html and offre.html */
const $ = id => document.getElementById(id);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const TODAY = (() => { const d = new Date(); d.setHours(0, 0, 0, 0); return d; })();
const toDate = s => s ? new Date(s.length === 10 ? s + "T00:00:00" : s) : null;
const daysFrom = s => s ? Math.round((toDate(s.slice(0, 10)) - TODAY) / 864e5) : null;  // future = positive
const MOIS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."];
const fmt = (s, year) => { if (!s) return ""; const d = toDate(s.slice(0, 10)); return `${d.getDate()} ${MOIS[d.getMonth()]}${year ? " " + d.getFullYear() : ""}`; };
const hhmm = d => `${String(d.getHours()).padStart(2, "0")}h${String(d.getMinutes()).padStart(2, "0")}`;
const ago = iso => {
  const m = Math.round((Date.now() - new Date(iso)) / 6e4);
  if (m < 1) return "à l'instant";
  if (m < 60) return `il y a ${m} min`;
  const h = Math.floor(m / 60);
  return h < 24 ? `il y a ${h} h` : `il y a ${Math.floor(h / 24)} j`;
};
const todayISO = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };
const seenAt = j => (!j.seed && j.first_seen) ? j.first_seen : (j.published || "");
function whenLabel(j) {  // when the radar spotted it (precise), or the publication date
  if (!j.seed && j.first_seen) {
    const d = new Date(j.first_seen), days = Math.floor((TODAY - new Date(d.getFullYear(), d.getMonth(), d.getDate())) / 864e5);
    return days <= 0 ? hhmm(d) : days === 1 ? "hier" : days < 7 ? `il y a ${days} j` : fmt(j.first_seen);
  }
  return j.published ? fmt(j.published) : "—";
}
const isNew = j => !j.seed && j.first_seen && Date.now() - new Date(j.first_seen) < 24 * 36e5;
const ELIG = {eligible: "Éligible", check: "À vérifier", no: "Non éligible"};
const eligOf = j => (j.elig || {}).status || "check";
const SECTION_TAB = {startup: "startups", bigtech: "bigtech", autre: "toutes"};

function initials(name) {  // "Back Market" → "BM", "Qonto" → "QO"
  const w = String(name || "?").replace(/\(.*?\)/g, "").replace(/[^\p{L}\p{N} ]/gu, " ").split(/\s+/)
    .filter(x => x && !/^(the|de|du|des|la|le|and|et|group|groupe|&)$/i.test(x));
  if (!w.length) return "?";
  return (w.length > 1 ? w[0][0] + w[1][0] : w[0].slice(0, 2)).toUpperCase();
}
const logo = name => `<span class="logo" aria-hidden="true">${esc(initials(name))}</span>`;

/* ------------------------------------------------------------ links to job boards we don't scan */
const wttjSearch = q => `https://www.welcometothejungle.com/fr/jobs?query=${encodeURIComponent(q)}&refinementList%5Bcontract_type%5D%5B%5D=internship`;
const linkedinSearch = q => `https://www.linkedin.com/jobs/search/?keywords=${encodeURIComponent(q)}&location=France&f_E=1`;

/* ------------------------------------------------------------ local storage (this browser only, no login) */
const local = {
  get: (k, d) => { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch (e) { return d; } },
  set: (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} }
};
const STATUSES = ["À postuler", "Postulé", "Test / case", "Entretien", "Offre", "Refus", "Abandonné"];
const STATUS_CLS = {"À postuler": "todo", "Postulé": "sent", "Test / case": "mid", "Entretien": "mid", "Offre": "win", "Refus": "lost", "Abandonné": "lost"};
const Apps = {
  all: () => local.get("radar-apps", []),
  save: list => local.set("radar-apps", list),
  byJob: id => Apps.all().find(a => a.jobId === id),
  upsert(a) {
    const list = Apps.all();
    a.updated = new Date().toISOString();
    if (!a.id) a.id = "a" + Date.now().toString(36) + Math.random().toString(36).slice(2, 6);
    Apps.save([...list.filter(x => x.id !== a.id), a]);
    return a;
  },
  remove: id => Apps.save(Apps.all().filter(x => x.id !== id)),
  fromJob(j, status = "À postuler") {
    const have = Apps.byJob(j.id);
    if (have) return have;
    return Apps.upsert({jobId: j.id, company: j.company, title: j.title, url: j.url, sector: j.category || "", family: j.domain || "",
                        location: j.location || j.country || "", deadline: j.deadline || "", status, applied: status === "Postulé" ? todayISO() : "",
                        next: "", contact: "", notes: ""});
  }
};

function offerRow(j, opts = {}) {
  const dl = j.deadline ? daysFrom(j.deadline) : null;
  const meta = [j.location || j.country, j.domain, j.category, j.cycle].filter(Boolean).join(" · ");
  const app = Apps.byJob(j.id);
  return `<a class="row" href="offre.html?id=${encodeURIComponent(j.id)}">
    ${logo(j.company)}
    <span><span class="firm">${esc(j.company)}</span>${isNew(j) ? '<span class="new">nouveau</span>' : ""}${app ? `<span class="st ${STATUS_CLS[app.status]}">${esc(app.status)}</span>` : ""}
      <span class="t">${esc(j.title)}</span>${opts.meta === false ? "" : `<span class="meta">${esc(meta)}</span>`}</span>
    <span class="right"><span class="el ${eligOf(j)}">${(j.elig || {}).early && eligOf(j) === "check" ? "Sans doute trop tôt" : ELIG[eligOf(j)]}</span>
      ${dl != null && dl >= 0 ? `<span class="dl ${dl <= 3 ? "urgent" : ""}">deadline ${dl === 0 ? "aujourd'hui" : "J-" + dl}</span>` : `<span class="when">${whenLabel(j)}</span>`}</span>
  </a>`;
}

let DATA = null, AUTRES = null;
async function loadData() {
  DATA = await (await fetch("jobs.json?" + Date.now())).json();
  return DATA;
}
async function loadAutres() {
  if (!AUTRES) AUTRES = (await (await fetch("autres.json?" + Date.now())).json()).jobs || [];
  return AUTRES;
}

/* last scan time, from GitHub itself (falls back on the data's own timestamp) */
async function lastScan() {
  const m = location.hostname.match(/^([^.]+)\.github\.io$/), repo = location.pathname.split("/")[1];
  if (m && repo) {
    try {
      const r = await fetch(`https://api.github.com/repos/${m[1]}/${repo}/actions/workflows/radar.yml/runs?per_page=1&status=completed`);
      const run = ((await r.json()).workflow_runs || [])[0];
      if (run) return new Date(run.updated_at);
    } catch (e) {}
  }
  return DATA && DATA.updated ? new Date(DATA.updated) : null;
}
async function showLive() {
  const d = await lastScan();
  if (!d || !$("live")) return;
  const late = (Date.now() - d) / 6e4 > 45;
  $("live").innerHTML = `<span class="dot ${late ? "late" : ""}"></span><span class="t">dernier scan </span>${hhmm(d)}<span class="ago"> · ${ago(d)}</span>`;
}

/* ------------------------------------------------------------ motion helpers (v2 skin) */
const REDUCED = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
function animateIn(root) {  // staggered entrance for cards and rows, count-up for big figures
  if (!root || REDUCED) return;
  root.querySelectorAll(".fig, .block, .firmcat, .toolbar, .doms, .rows > .row, .tablewrap tbody tr").forEach((el, i) => {
    if (i > 40) return;
    el.style.setProperty("--i", i);
    el.classList.remove("anim-in"); void el.offsetWidth; el.classList.add("anim-in");
  });
  root.querySelectorAll(".fig .n").forEach(el => {
    const m = el.textContent.trim().match(/^(\d+)(\s*%?)$/);
    if (!m || +m[1] < 2) return;
    const end = +m[1], suffix = m[2], t0 = performance.now(), dur = 700;
    const step = t => { const p = Math.min(1, (t - t0) / dur), e = 1 - Math.pow(1 - p, 3);
      el.textContent = Math.round(end * e) + suffix; if (p < 1) requestAnimationFrame(step); };
    requestAnimationFrame(step);
  });
}
function moveInk() {  // sliding pill under the active tab
  const nav = document.getElementById("tabs"), on = nav && nav.querySelector(".tab.on");
  if (!nav || !on) return;
  let ink = nav.querySelector(".tab-ink");
  if (!ink) { ink = document.createElement("span"); ink.className = "tab-ink"; nav.prepend(ink); }
  ink.style.width = on.offsetWidth + "px";
  ink.style.transform = `translateX(${on.offsetLeft}px)`;
}
addEventListener("resize", () => moveInk());
