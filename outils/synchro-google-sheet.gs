/**
 * Radar Stages Tech — synchronisation (téléphone <-> ordi) via ton Google Sheet.
 *
 * Installation (5 min, une seule fois) :
 *  1. Ouvre ton Google Sheet de suivi -> Extensions -> Apps Script.
 *  2. Efface tout, colle ce fichier, puis remplace CHANGE-MOI ci-dessous par un mot de passe à toi
 *     (au moins 20 caractères, sans espace). Enregistre (icône disquette).
 *  3. Déployer -> Nouveau déploiement -> type « Application Web »
 *       Exécuter en tant que : Moi      Qui a accès : Tout le monde
 *     -> Déployer -> Autoriser l'accès (choisis ton compte, « Paramètres avancés » -> « Accéder à ... »).
 *  4. Copie l'URL de l'application Web (elle finit par /exec).
 *  5. Sur le site du radar : onglet Candidatures -> « ☁ Synchro » -> colle l'URL et le même mot de passe.
 *
 * Le mot de passe protège tes données : sans lui, l'URL ne renvoie rien.
 * Ne mets jamais ce mot de passe dans ton dépôt GitHub (public).
 */
const TOKEN = "CHANGE-MOI";

const STORE = "_sync";
const CHUNK = 45000; // une cellule Google Sheets accepte 50 000 caractères max
const HEAD = ["ID", "Boîte", "Poste", "Statut", "Postulé le", "Prochaine étape", "Contact", "Notes", "Secteur", "Métier",
              "Lieu", "Deadline", "Lien", "ID radar", "Mis à jour"];
const FIELDS = ["id", "company", "title", "status", "applied", "next", "contact", "notes", "sector", "family",
                "location", "deadline", "url", "jobId", "updated"];

function json_(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON);
}

function store_() {
  const ss = SpreadsheetApp.getActive();
  let sh = ss.getSheetByName(STORE);
  if (!sh) {
    sh = ss.insertSheet(STORE);
    sh.appendRow(["clé", "mis à jour", "données"]);
    sh.hideSheet();
  }
  return sh;
}

function readAll_() {
  const values = store_().getDataRange().getValues();
  const out = {};
  for (let i = 1; i < values.length; i++) {
    const row = values[i];
    if (!row[0]) continue;
    const text = row.slice(2).join("");
    try { out[row[0]] = {updated: String(row[1]), data: text ? JSON.parse(text) : null}; } catch (e) {}
  }
  return out;
}

function write_(key, updated, data) {
  const sh = store_();
  const text = JSON.stringify(data);
  const parts = [];
  for (let i = 0; i < text.length; i += CHUNK) parts.push(text.slice(i, i + CHUNK));
  if (!parts.length) parts.push("");
  const row = [key, "'" + updated].concat(parts.map(s => "'" + s));  // apostrophe = stored as plain text (no date, no formula)
  const values = sh.getDataRange().getValues();
  let r = values.findIndex((v, i) => i > 0 && v[0] === key) + 1;
  if (r <= 0) r = sh.getLastRow() + 1;
  sh.getRange(r, 1, 1, Math.max(sh.getLastColumn(), row.length)).clearContent();
  sh.getRange(r, 1, 1, row.length).setValues([row]);
}

/** Lisible par toi : l'onglet « Candidatures » est réécrit à chaque changement fait sur le site. */
function mirrorApps_(apps) {
  const ss = SpreadsheetApp.getActive();
  let sh = ss.getSheetByName("Candidatures");
  if (!sh) {
    sh = ss.getSheets().find(s => s.getName() !== STORE && s.getLastRow() <= 1) || ss.insertSheet("Candidatures");
    sh.setName("Candidatures");
  }
  sh.clearContents();
  const rows = (apps || []).slice().sort((a, b) => String(b.updated || "").localeCompare(String(a.updated || "")))
    .map(a => FIELDS.map(f => { const v = a[f] == null ? "" : String(a[f]); return /^[=+\-@]/.test(v) ? "'" + v : v; }));
  sh.getRange(1, 1, 1, HEAD.length).setValues([HEAD]).setFontWeight("bold").setBackground("#1f2a44").setFontColor("#ffffff");
  if (rows.length) sh.getRange(2, 1, rows.length, HEAD.length).setValues(rows);
  sh.setFrozenRows(1);
}

function doGet(e) {
  const p = (e && e.parameter) || {};
  if (p.token !== TOKEN || TOKEN === "CHANGE-MOI") return json_({ok: false, error: "mot de passe incorrect"});
  return json_({ok: true, items: readAll_()});
}

function doPost(e) {
  let body = {};
  try { body = JSON.parse((e && e.postData && e.postData.contents) || "{}"); } catch (err) {}
  if (body.token !== TOKEN || TOKEN === "CHANGE-MOI") return json_({ok: false, error: "mot de passe incorrect"});
  const lock = LockService.getScriptLock();
  lock.waitLock(20000);
  try {
    const current = readAll_();
    const saved = [];
    (body.items || []).forEach(it => {
      if (!it || !it.key) return;
      const have = current[it.key];
      if (have && String(have.updated) > String(it.updated) && !body.force) return; // plus récent ici : on garde
      write_(it.key, it.updated, it.data);
      saved.push(it.key);
      if (it.key === "radar-apps") mirrorApps_(it.data);
    });
    return json_({ok: true, saved: saved, items: readAll_()});
  } finally {
    lock.releaseLock();
  }
}
