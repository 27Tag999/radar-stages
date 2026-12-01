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
const DOMAIN_LABEL = {"IB": "Investment Banking", "M&A": "M&A", "PE": "Private Equity"};

function initials(name) {  // "Crédit Agricole CIB" → "CA", "Lazard" → "LA"
  const w = String(name || "?").replace(/\(.*?\)/g, "").replace(/[^\p{L}\p{N} ]/gu, " ").split(/\s+/)
    .filter(x => x && !/^(the|de|du|des|la|le|and|et|group|groupe|partners|capital|&)$/i.test(x));
  if (!w.length) return "?";
  return (w.length > 1 ? w[0][0] + w[1][0] : w[0].slice(0, 2)).toUpperCase();
}
const logo = name => `<span class="logo" aria-hidden="true">${esc(initials(name))}</span>`;

function offerRow(j, opts = {}) {
  const dl = j.deadline ? daysFrom(j.deadline) : null;
  const meta = [j.location || j.country, j.domain ? (j.sub ? `${DOMAIN_LABEL[j.domain]} · ${j.sub}` : DOMAIN_LABEL[j.domain]) : j.team, j.cycle]
    .filter(Boolean).join(" · ");
  return `<a class="row" href="offre.html?id=${encodeURIComponent(j.id)}">
    ${logo(j.company)}
    <span><span class="firm">${esc(j.company)}</span>${isNew(j) ? '<span class="new">nouveau</span>' : ""}
      <span class="t">${esc(j.title)}</span>${opts.meta === false ? "" : `<span class="meta">${esc(meta)}</span>`}</span>
    <span class="right"><span class="el ${eligOf(j)}">${ELIG[eligOf(j)]}</span>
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
