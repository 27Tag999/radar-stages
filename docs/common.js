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
  set: (k, v, quiet) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} if (!quiet && typeof Sync !== "undefined") Sync.touch(k); }
};

/* ------------------------------------------------------------ sync between devices through the Google Sheet (Apps Script) */
const SYNC_KEYS = ["radar-apps", "radar-contacts", "radar-prefs", "radar-firmnotes", "radar-taste", "radar-prepcheck"];
const Sync = {
  cfg: () => local.get("radar-sync-cfg", null),
  meta: () => local.get("radar-sync-meta", {}),
  status: "",
  _t: null,
  touch(k) {
    if (!SYNC_KEYS.includes(k)) return;
    const m = Sync.meta(); m[k] = new Date().toISOString(); localStorage.setItem("radar-sync-meta", JSON.stringify(m));
    const p = local.get("radar-sync-pending", []); if (!p.includes(k)) { p.push(k); localStorage.setItem("radar-sync-pending", JSON.stringify(p)); }
    clearTimeout(Sync._t); Sync._t = setTimeout(() => Sync.push(), 1200);
  },
  _apply(items) {  // take every remote key that is newer than ours (and not waiting to be sent)
    const m = Sync.meta(), pending = local.get("radar-sync-pending", []);
    let changed = false;
    for (const [k, it] of Object.entries(items || {})) {
      if (!SYNC_KEYS.includes(k) || pending.includes(k) || !it || it.data == null) continue;
      if (String(it.updated) > String(m[k] || "")) { local.set(k, it.data, true); m[k] = String(it.updated); changed = true; }
    }
    localStorage.setItem("radar-sync-meta", JSON.stringify(m));
    return changed;
  },
  async pull() {
    const c = Sync.cfg(); if (!c || !c.url) return false;
    try {
      await Sync.push();
      const ctl = new AbortController(); const to = setTimeout(() => ctl.abort(), 8000);
      const r = await (await fetch(`${c.url}?token=${encodeURIComponent(c.token)}&t=${Date.now()}`, {signal: ctl.signal})).json();
      clearTimeout(to);
      if (!r.ok) { Sync.status = "erreur : " + (r.error || "réponse inattendue"); return false; }
      const changed = Sync._apply(r.items);
      Sync.status = "synchronisé à " + hhmm(new Date()); local.set("radar-sync-last", new Date().toISOString(), true);
      return changed;
    } catch (e) { Sync.status = "hors ligne (" + (e.name === "AbortError" ? "délai dépassé" : "réseau") + ")"; return false; }
  },
  async push() {
    const c = Sync.cfg(), pending = local.get("radar-sync-pending", []);
    if (!c || !c.url || !pending.length) return;
    const m = Sync.meta();
    try {
      const r = await (await fetch(c.url, {method: "POST", headers: {"Content-Type": "text/plain;charset=utf-8"},
        body: JSON.stringify({token: c.token, items: pending.map(k => ({key: k, updated: m[k] || new Date().toISOString(), data: local.get(k, null)}))})})).json();
      if (!r.ok) { Sync.status = "erreur : " + (r.error || "réponse inattendue"); return; }
      const still = local.get("radar-sync-pending", []).filter(k => !pending.includes(k) || Sync.meta()[k] !== m[k]);
      localStorage.setItem("radar-sync-pending", JSON.stringify(still));
      Sync.status = "synchronisé à " + hhmm(new Date()); local.set("radar-sync-last", new Date().toISOString(), true);
    } catch (e) { Sync.status = "hors ligne : les changements partiront à la prochaine connexion"; }
  },
  async connect() {  // first connection of this device: merge what it has with what the sheet has, then send the result
    const c = Sync.cfg();
    const r = await (await fetch(`${c.url}?token=${encodeURIComponent(c.token)}&t=${Date.now()}`)).json();
    if (!r.ok) throw new Error(r.error || "réponse inattendue");
    const byId = (a, b) => { const m = new Map(); [...(b || []), ...(a || [])].forEach(x => { const o = m.get(x.id);
      if (!o || String(x.updated || x.updated_at || "") >= String(o.updated || o.updated_at || "")) m.set(x.id, x); }); return [...m.values()]; };
    const now = new Date().toISOString(), m = Sync.meta();
    for (const k of SYNC_KEYS) {
      const mine = local.get(k, null), theirs = ((r.items || {})[k] || {}).data;
      let merged = mine ?? theirs;
      if (mine != null && theirs != null) {
        if (Array.isArray(mine)) merged = byId(mine, theirs);
        else if (k === "radar-prefs") { merged = {...theirs, ...mine}; for (const f of ["fav", "hiddenJobs", "hiddenFirms", "checked", "follow"]) merged[f] = {...(theirs[f] || {}), ...(mine[f] || {})}; }
        else merged = {...theirs, ...mine};
      }
      if (merged == null) continue;
      local.set(k, merged, true); m[k] = now;
    }
    localStorage.setItem("radar-sync-meta", JSON.stringify(m));
    localStorage.setItem("radar-sync-pending", JSON.stringify(SYNC_KEYS.filter(k => localStorage.getItem(k) != null)));
    await Sync.push();
    return true;
  }
};
addEventListener("online", () => Sync.pull());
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
  const meta = [j.location || j.country, j.domain, j.category, j.stage, j.cycle].filter(Boolean).join(" · ");
  const app = Apps.byJob(j.id);
  return `<a class="row" href="offre.html?id=${encodeURIComponent(j.id)}">
    ${logo(j.company)}
    <span><span class="firm">${esc(j.company)}</span>${isNew(j) ? '<span class="new">nouveau</span>' : ""}${app ? `<span class="st ${STATUS_CLS[app.status]}">${esc(app.status)}</span>` : ""}
      <span class="t">${isFav(j) ? '<span class="star">★</span> ' : ""}${esc(j.title)}</span>${opts.meta === false ? "" : `<span class="meta">${esc(meta)}</span>`}</span>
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

/* ------------------------------------------------------------ favourites, hidden offers / firms (this browser) */
const Prefs = {
  get: () => local.get("radar-prefs", {}),
  update(fn) { const p = Prefs.get(); fn(p); local.set("radar-prefs", p); return p; }
};
const isFav = j => !!(Prefs.get().fav || {})[j.id];
const isHidden = j => { const p = Prefs.get(); return !!((p.hiddenJobs || {})[j.id] || (p.hiddenFirms || {})[j.company]); };
const toggleFav = id => Prefs.update(p => { p.fav = p.fav || {}; if (p.fav[id]) delete p.fav[id]; else p.fav[id] = new Date().toISOString(); });
const setHiddenJob = (id, on) => Prefs.update(p => { p.hiddenJobs = p.hiddenJobs || {}; if (on) p.hiddenJobs[id] = 1; else delete p.hiddenJobs[id]; });
const setHiddenFirm = (name, on) => Prefs.update(p => { p.hiddenFirms = p.hiddenFirms || {}; if (on) p.hiddenFirms[name] = 1; else delete p.hiddenFirms[name]; });

/* ------------------------------------------------------------ more outside links */
const cleanName = n => String(n || "").replace(/\s*\(.*\)/, "");
const alumniSearch = n => `https://www.linkedin.com/search/results/people/?keywords=${encodeURIComponent(cleanName(n) + " EDHEC")}`;
const glassdoorSearch = n => `https://www.glassdoor.fr/Search/results.htm?keyword=${encodeURIComponent(cleanName(n))}`;
const linkedinCompany = n => `https://www.linkedin.com/search/results/companies/?keywords=${encodeURIComponent(cleanName(n))}`;
const crunchbaseSearch = n => `https://www.google.com/search?q=${encodeURIComponent(cleanName(n) + " levée de fonds")}`;
const firmPage = n => `boite.html?n=${encodeURIComponent(n)}`;

/* ------------------------------------------------------------ calendar export (.ics) */
function downloadICS(events, filename) {
  const d = s => s.replace(/-/g, "");
  const next = s => { const x = new Date(s + "T00:00:00"); x.setDate(x.getDate() + 1); return `${x.getFullYear()}${String(x.getMonth() + 1).padStart(2, "0")}${String(x.getDate()).padStart(2, "0")}`; };
  const escI = s => String(s || "").replace(/[\\;,]/g, m => "\\" + m).replace(/\n/g, "\\n");
  const stamp = new Date().toISOString().replace(/[-:]/g, "").slice(0, 15) + "Z";
  const lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Radar Stages Tech//FR", "CALSCALE:GREGORIAN"];
  events.forEach((e, i) => lines.push("BEGIN:VEVENT", `UID:radar-${i}-${d(e.date)}-${Math.abs([...e.title].reduce((h, c) => h * 31 + c.charCodeAt(0) | 0, 7))}@radar`,
    `DTSTAMP:${stamp}`, `DTSTART;VALUE=DATE:${d(e.date)}`, `DTEND;VALUE=DATE:${next(e.date)}`, `SUMMARY:${escI(e.title)}`,
    ...(e.url ? [`URL:${e.url}`, `DESCRIPTION:${escI(e.url)}`] : []), "BEGIN:VALARM", "TRIGGER:-PT9H", "ACTION:DISPLAY", `DESCRIPTION:${escI(e.title)}`, "END:VALARM", "END:VEVENT"));
  lines.push("END:VCALENDAR");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([lines.join("\r\n")], {type: "text/calendar"}));
  a.download = filename; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}
function agendaEvents(jobs) {  // follow-ups and deadlines of my applications + deadlines of my favourites
  const ev = [], seen = new Set();
  for (const a of Apps.all()) {
    if (["Refus", "Abandonné"].includes(a.status)) continue;
    if (a.next) ev.push({date: a.next, title: `Relance — ${a.company} : ${a.title}`, url: a.url});
    if (a.deadline) { ev.push({date: a.deadline, title: `Deadline — ${a.company} : ${a.title}`, url: a.url}); seen.add(a.jobId); }
  }
  for (const j of jobs || []) if (isFav(j) && j.deadline && !seen.has(j.id)) ev.push({date: j.deadline.slice(0, 10), title: `Deadline — ${j.company} : ${j.title}`, url: j.url});
  return ev.filter(e => /^\d{4}-\d\d-\d\d$/.test(e.date));
}

/* ------------------------------------------------------------ installable app (PWA) */
if ("serviceWorker" in navigator && location.protocol === "https:") navigator.serviceWorker.register("sw.js").catch(() => {});

/* ------------------------------------------------------------ "Pour toi": score each offer against my tastes */
const TASTE_DEFAULT = {fams: [], sectors: [], countries: ["France"], kinds: []};
const taste = () => ({...TASTE_DEFAULT, ...local.get("radar-taste", {})});
const isFollowed = name => !!((Prefs.get().follow || {})[name]);
const toggleFollow = name => Prefs.update(p => { p.follow = p.follow || {}; if (p.follow[name]) delete p.follow[name]; else p.follow[name] = new Date().toISOString(); });
function matchScore(j, t = taste()) {
  const el = eligOf(j), early = (j.elig || {}).early;
  let s = el === "eligible" ? 4 : el === "check" ? (early ? -1 : 1) : -6;
  if (t.fams.length) s += t.fams.includes(j.domain) ? 3 : -1;
  if (t.sectors.length) s += t.sectors.includes(j.category) ? 2 : 0;
  if (t.countries.length) s += t.countries.includes(j.country) ? 2 : (j.country ? -1 : 0);
  if (t.kinds.length) s += t.kinds.includes(j.section) ? 1 : -1;
  if (isFav(j)) s += 2;
  if (isFollowed(j.company)) s += 2;
  const age = (Date.now() - new Date(seenAt(j) || 0)) / 864e5;
  if (age < 3) s += 1.5; else if (age < 10) s += .5;
  return s;
}
const byMatch = (a, b) => matchScore(b) - matchScore(a) || seenAt(b).localeCompare(seenAt(a));

/* ------------------------------------------------------------ ready-to-copy messages (no AI: plain templates you adjust) */
function templates(j, lang = "fr") {
  const me = ((window.DATA || {}).profile || {}).first_name || (lang === "fr" ? "[Ton prénom]" : "[Your first name]");
  const co = cleanName(j.company), po = j.title || (lang === "fr" ? "un stage" : "an internship");
  const fam = j.domain ? j.domain.split(" & ")[0].toLowerCase() : (lang === "fr" ? "business" : "business");
  const FR = [
    ["Alumni EDHEC (LinkedIn)", `Bonjour [Prénom],\n\nÉtudiant en M1 à l'EDHEC (PGE), je prépare ma césure et ${co} fait partie des entreprises qui m'attirent le plus, en particulier le poste « ${po} ». Votre parcours m'a interpellé : auriez-vous 15 minutes dans les prochaines semaines pour me parler de votre expérience chez ${co} et de l'équipe ? Je m'adapte à vos disponibilités.\n\nMerci d'avance,\n${me}`],
    ["Note de connexion LinkedIn (300 car.)", `Bonjour [Prénom], étudiant à l'EDHEC, je prépare ma césure et ${co} m'attire beaucoup (${fam}). J'aimerais beaucoup échanger 15 min sur votre expérience si vous avez un moment. Merci ! ${me}`],
    ["Relance recruteur (J+10)", `Objet : Candidature — ${po}\n\nBonjour [Prénom],\n\nJe me permets de revenir vers vous au sujet de ma candidature au poste « ${po} » envoyée le [date]. Je reste très motivé par ce stage chez ${co}, disponible à partir de mai 2027 pour 6 mois, et je serais ravi d'échanger avec vous sur ma candidature.\n\nBelle journée,\n${me}`],
    ["Remerciement après entretien", `Objet : Merci pour notre échange — ${po}\n\nBonjour [Prénom],\n\nMerci pour le temps que vous m'avez accordé aujourd'hui. Notre échange sur [sujet abordé] a renforcé mon envie de rejoindre ${co} : [une phrase sur ce qui t'a marqué]. Je reste disponible pour toute information complémentaire.\n\nBien à vous,\n${me}`],
    ["Candidature spontanée", `Objet : Candidature spontanée — stage ${fam} (césure, mai 2027)\n\nBonjour,\n\nÉtudiant en M1 à l'EDHEC Business School, je recherche un stage de 6 mois en ${fam} à partir de mai 2027 dans le cadre de ma césure. ${co} m'attire particulièrement pour [raison précise : produit, croissance, levée récente…].\n\nAu cours de [expérience], j'ai [réalisation chiffrée], ce qui me permettrait d'être rapidement utile à vos équipes.\n\nVous trouverez mon CV en pièce jointe. Je serais ravi d'en discuter avec vous.\n\nBien cordialement,\n${me}`]
  ];
  const EN = [
    ["EDHEC alumni (LinkedIn)", `Hi [First name],\n\nI'm a first-year Master's student at EDHEC Business School preparing my gap year, and ${co} is one of the companies I'm most excited about — especially the "${po}" role. Would you have 15 minutes in the coming weeks to tell me about your experience at ${co}? Happy to adapt to your schedule.\n\nThanks a lot,\n${me}`],
    ["LinkedIn connection note (300 chars)", `Hi [First name], EDHEC student preparing my gap year here — ${co} is high on my list (${fam}). Would love a quick 15-min chat about your experience if you have a moment. Thanks! ${me}`],
    ["Follow-up to recruiter (day 10)", `Subject: Application — ${po}\n\nHi [First name],\n\nI'm following up on my application for the "${po}" role sent on [date]. I'm still very enthusiastic about joining ${co} for a 6-month internship from May 2027 and would be happy to discuss my application.\n\nBest regards,\n${me}`],
    ["Thank-you after interview", `Subject: Thank you — ${po}\n\nHi [First name],\n\nThank you for your time today. Our conversation about [topic] made me even more excited about joining ${co}: [one sentence on what struck you]. Please let me know if I can share anything else.\n\nBest,\n${me}`],
    ["Spontaneous application", `Subject: Internship application — ${fam} (gap year, May 2027)\n\nHello,\n\nI'm a first-year Master's student at EDHEC Business School looking for a 6-month ${fam} internship starting May 2027. ${co} particularly appeals to me because [specific reason: product, growth, recent funding…].\n\nDuring [experience], I [quantified achievement], which would help me contribute quickly to your team.\n\nPlease find my CV attached — I'd be glad to discuss further.\n\nKind regards,\n${me}`]
  ];
  return lang === "en" ? EN : FR;
}
function templatesHTML(j) {
  const en = /[a-z]/i.test(j.title || "") && !/stage|stagiaire|alternance|h\/f|f\/h|\(f\/h|chargé|assistant\(e\)/i.test(j.title || "");
  const box = lang => templates(j, lang).map(([l, t], i) => `<div class="tpl"><div class="tpl-h"><b>${esc(l)}</b><button class="pill" data-copy="${lang}-${i}">Copier</button></div><pre id="tpl-${lang}-${i}">${esc(t)}</pre></div>`).join("");
  return `<details class="fold" style="margin-top:18px"><summary>✉ Messages prêts à copier — alumni, relance, remerciement, candidature spontanée</summary>
    <p class="sub" style="margin:14px 0 6px">Remplis les [crochets] avant d'envoyer. ${en ? "Offre en anglais : version anglaise d'abord." : ""}</p>
    <div class="seg" style="margin:6px 0 12px">${(en ? ["en", "fr"] : ["fr", "en"]).map((l, i) => `<button data-tlang="${l}" class="${i === 0 ? "on" : ""}">${l === "fr" ? "Français" : "English"}</button>`).join("")}</div>
    ${(en ? ["en", "fr"] : ["fr", "en"]).map((l, i) => `<div class="tpls" data-tl="${l}" ${i ? "hidden" : ""}>${box(l)}</div>`).join("")}</details>`;
}
document.addEventListener("click", e => {
  const c = e.target.closest("[data-copy]");
  if (c) { const pre = document.getElementById("tpl-" + c.dataset.copy); navigator.clipboard.writeText(pre.textContent).then(() => { c.textContent = "Copié ✓"; setTimeout(() => c.textContent = "Copier", 1500); }); return; }
  const l = e.target.closest("[data-tlang]");
  if (l) { const box = l.closest("details"); box.querySelectorAll("[data-tlang]").forEach(b => b.classList.toggle("on", b === l)); box.querySelectorAll("[data-tl]").forEach(d => d.hidden = d.dataset.tl !== l.dataset.tlang); }
});

/* ------------------------------------------------------------ interview prep */
const PREP = {
  "Sales & BizDev": ["Vends-moi ce stylo / notre produit en 2 minutes.", "Comment construirais-tu une liste de prospects pour [produit] ?", "Raconte un refus et comment tu as rebondi.", "Quels KPI suivrais-tu pour un SDR (taux de réponse, RDV, pipeline) ?", "Écris-moi un premier e-mail de prospection pour [persona]."],
  "Strategy & BizOps": ["Étude de cas : le chiffre d'affaires baisse de 15 % sur un segment, que fais-tu ?", "Estimation : combien de restaurants à Paris pourraient utiliser [produit] ?", "Comment prioriserais-tu 3 projets avec des ressources limitées ?", "Donne un exemple d'analyse Excel / SQL qui a mené à une décision.", "Quelle serait ta première question à poser sur nos unit economics (CAC, LTV, churn) ?"],
  "Product & Projet": ["Quel produit utilises-tu tous les jours et comment l'améliorerais-tu ?", "Comment prioriser une roadmap (RICE, impact / effort) ?", "Comment mesurerais-tu le succès de [fonctionnalité] ?", "Raconte un projet que tu as piloté de bout en bout : délais, parties prenantes, résultat.", "Un développeur et un commercial ne sont pas d'accord : comment arbitres-tu ?"],
  "Marketing & Growth": ["Comment ferais-tu passer [produit] de 1 000 à 10 000 utilisateurs ?", "Quels canaux d'acquisition testerais-tu en premier, et pourquoi ?", "Comment lirais-tu un funnel avec un fort taux d'abandon à l'inscription ?", "Une campagne que tu admires et pourquoi.", "Comment construire un A/B test propre ?"],
  "Finance": ["Explique le lien entre P&L, bilan et flux de trésorerie.", "Qu'est-ce qu'un bon burn rate pour une start-up qui vient de lever ?", "Construis un mini-budget : quelles hypothèses ?", "Différence entre ARR, MRR et chiffre d'affaires reconnu ?", "Comment analyserais-tu un écart budget / réalisé ?"],
  "Customer & Ops": ["Comment réduirais-tu le churn d'un portefeuille de clients ?", "Un client mécontent t'appelle : déroule l'échange.", "Comment améliorerais-tu un processus opérationnel lent ?", "Quels indicateurs pour piloter une équipe ops (délais, qualité, coût) ?", "Raconte un problème que tu as résolu sous pression."],
  "Data & Analytics": ["Quelle requête SQL écrirais-tu pour [question business] ?", "Comment présenterais-tu une analyse à quelqu'un de non technique ?", "Corrélation ou causalité : un exemple concret ?", "Quels dashboards construirais-tu pour le CEO ?", "Comment vérifier la qualité d'une donnée ?"]
};
const PREP_COMMON = ["Pourquoi cette boîte (produit, marché, levée, concurrents) et pourquoi maintenant ?", "Pourquoi ce métier, et pourquoi une start-up / une Big Tech ?", "Présente-toi en 2 minutes (fil rouge : EDHEC → expériences → ce poste).", "Une réussite, un échec, un conflit (méthode STAR).", "Tes questions pour eux : onboarding, objectifs à 3 mois, équipe, possibilité d'embauche."];
const PREP_CHECK = ["Lire le site, le blog et les 3 dernières actus de la boîte", "Connaître le business model, les clients types et 2-3 concurrents", "Retrouver la dernière levée de fonds (montant, investisseurs)", "Parler à un alumni ou un salarié (onglet Alumni EDHEC)", "Lire les avis et les questions d'entretien sur Glassdoor", "Préparer 3 histoires STAR chiffrées", "Préparer 3 questions intelligentes à poser"];
function prepHTML(fam, name) {
  const qs = PREP[fam] || [];
  return `<details class="fold" style="margin-top:18px"><summary>🎯 Préparer l'entretien${fam ? " — " + esc(fam) : ""}</summary>
    <div class="prep">
      ${qs.length ? `<div><div class="eyebrow">Questions du métier</div><ul class="bul">${qs.map(q => `<li>${esc(q)}</li>`).join("")}</ul></div>` : ""}
      <div><div class="eyebrow">Questions classiques</div><ul class="bul">${PREP_COMMON.map(q => `<li>${esc(q)}</li>`).join("")}</ul></div>
      <div><div class="eyebrow">Check-list avant l'entretien${name ? " chez " + esc(cleanName(name)) : ""}</div>
        <ul class="checks">${PREP_CHECK.map((c, i) => { const k = `${name}|${i}`, on = !!(local.get("radar-prepcheck", {})[k]); return `<li><label><input type="checkbox" data-prep="${esc(k)}" ${on ? "checked" : ""}> ${esc(c)}</label></li>`; }).join("")}</ul></div>
      <p class="sub">Liens utiles : <a class="link" href="${esc(glassdoorSearch(name || ""))}" target="_blank" rel="noopener">questions d'entretien sur Glassdoor ↗</a> · <a class="link" href="${esc(alumniSearch(name || ""))}" target="_blank" rel="noopener">alumni EDHEC ↗</a></p>
    </div></details>`;
}
document.addEventListener("change", e => {
  const k = e.target.dataset && e.target.dataset.prep;
  if (k) { const all = local.get("radar-prepcheck", {}); if (e.target.checked) all[k] = 1; else delete all[k]; local.set("radar-prepcheck", all); }
});
