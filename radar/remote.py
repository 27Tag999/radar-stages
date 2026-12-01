"""Talking back to the radar:
- Telegram commands sent to the bot (/suivre Qonto, /pause 7, /metiers sales product, /resume...), read at each scan
- the private data synced from the site through the Google Sheet (favourites, followed firms, applications),
  used for alerts on favourite offers (closed, deadline in 3 days) and for followed firms.
"""
import json
import os
import re
import unicodedata
from datetime import date, datetime, timedelta, timezone
from urllib.parse import quote

from . import notify
from .http import get_json, get_text

HELP = ("🤖 <b>Commandes du radar</b> (prises en compte au prochain scan, ≤ 15 min)\n\n"
        "/suivre <i>boîte</i> — alerte dès que cette boîte publie un stage (même hors filtres)\n"
        "/nesuivreplus <i>boîte</i> — arrêter\n"
        "/suivies — boîtes suivies\n"
        "/metiers <i>sales strategy product marketing finance ops data</i> — ne recevoir que ces métiers\n"
        "/metiers tous — tous les métiers business\n"
        "/pause <i>[jours]</i> — couper les notifications (7 jours par défaut)\n"
        "/reprendre — les remettre\n"
        "/resume — le résumé du jour, tout de suite\n"
        "/statut — tes réglages actuels")

FAM_WORDS = {"Sales & BizDev": r"sales|vente|bizdev|business|commercial|sdr|bdr|account",
             "Strategy & BizOps": r"strat|bizops|ops?\b|operations?|chief|cos\b",
             "Product & Projet": r"product|produit|pm\b|projet|project|program",
             "Marketing & Growth": r"marketing|growth|brand|crm|content|communication",
             "Finance": r"financ|fp&?a|compta|audit",
             "Customer & Ops": r"customer|client|csm|supply|logisti|ops|operations",
             "Data & Analytics": r"data|analy|bi\b"}


def _norm(s):
    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower())


def tg_state(state):
    return state.setdefault("tg", {"offset": 0, "follow": [], "fams": [], "paused_until": None})


def is_paused(state):
    p = tg_state(state).get("paused_until")
    return bool(p and p > datetime.now(timezone.utc).isoformat())


def read_commands(state, companies, on_resume=None):
    """Read the messages sent to the bot since the last scan and apply the commands."""
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat:
        return
    tg = tg_state(state)
    if tg.get("menu") != 1:  # the "/" menu in Telegram, set once
        try:
            from .http import post_json
            post_json(f"https://api.telegram.org/bot{token}/setMyCommands", {"commands": [
                {"command": "suivre", "description": "Suivre une boîte (alerte à chaque stage)"},
                {"command": "suivies", "description": "Boîtes suivies"},
                {"command": "nesuivreplus", "description": "Arrêter de suivre une boîte"},
                {"command": "metiers", "description": "Choisir les métiers notifiés"},
                {"command": "pause", "description": "Couper les notifications (jours)"},
                {"command": "reprendre", "description": "Réactiver les notifications"},
                {"command": "resume", "description": "Le résumé du jour maintenant"},
                {"command": "statut", "description": "Mes réglages"},
                {"command": "aide", "description": "Toutes les commandes"}]})
            tg["menu"] = 1
        except Exception as e:
            print(f"  Telegram (menu) : {e}")
    try:
        ups = get_json(f"https://api.telegram.org/bot{token}/getUpdates?timeout=0&offset={tg.get('offset', 0)}")["result"]
    except Exception as e:
        print(f"  Telegram (commandes) : {e}")
        return
    names = [c["name"] for c in companies]
    manual = {c["name"] for c in companies if c.get("source") == "manuel"}
    for u in ups:
        tg["offset"] = u["update_id"] + 1
        msg = u.get("message") or {}
        if str((msg.get("chat") or {}).get("id")) != str(chat):
            continue  # only you can drive your radar
        text = (msg.get("text") or "").strip()
        if not text:
            continue
        cmd, _, arg = text.partition(" ")
        cmd = cmd.split("@")[0].lower()
        arg = arg.strip()
        try:
            reply = _apply(cmd, arg, tg, names, on_resume, manual)
        except Exception as e:  # a bad command must never break the scan
            reply = f"⚠️ Commande non comprise ({type(e).__name__})."
        if reply:
            notify.send(reply)


def _match_firms(arg, names):
    a = _norm(arg)
    exact = [n for n in names if _norm(n) == a]
    return exact or [n for n in names if a and a in _norm(n)]


def _apply(cmd, arg, tg, names, on_resume, manual=()):
    if cmd in ("/start", "/aide", "/help"):
        return HELP
    if cmd == "/suivre":
        if not arg:
            return "Écris par exemple : /suivre Qonto"
        hits = _match_firms(arg, names)
        if len(hits) > 1:
            return "Plusieurs boîtes correspondent : " + ", ".join(hits[:10]) + ". Précise le nom."
        firm = hits[0] if hits else arg
        if firm not in tg["follow"]:
            tg["follow"].append(firm)
        extra = ("\n(Le radar ne lit pas encore cette boîte : demande à Claude de l'ajouter à companies.csv.)" if not hits else
                 "\n(Son site n'est pas lisible automatiquement : le radar ne verra pas ses offres, garde un œil sur sa page carrières.)" if firm in manual else "")
        return f"👀 Tu suis <b>{notify.esc(firm)}</b> : je te préviens dès qu'elle publie un stage.{extra}"
    if cmd in ("/nesuivreplus", "/stop"):
        hits = [f for f in tg["follow"] if _norm(arg) and _norm(arg) in _norm(f)]
        tg["follow"] = [f for f in tg["follow"] if f not in hits]
        return f"OK, tu ne suis plus : {', '.join(hits)}." if hits else "Cette boîte n'était pas suivie. /suivies pour la liste."
    if cmd == "/suivies":
        return ("👀 Boîtes suivies : " + ", ".join(tg["follow"])) if tg["follow"] else "Tu ne suis aucune boîte. Exemple : /suivre Alan"
    if cmd == "/metiers":
        if not arg or _norm(arg) in ("tous", "all", "tout"):
            tg["fams"] = []
            return "✓ Tu reçois de nouveau tous les métiers business."
        fams = [f for f, rx in FAM_WORDS.items() if re.search(rx, arg, re.I)]
        if not fams:
            return "Métiers possibles : sales, strategy, product, marketing, finance, ops, data. Exemple : /metiers strategy product"
        tg["fams"] = fams
        return "✓ Tu ne recevras plus que : " + ", ".join(fams) + ".\n(/metiers tous pour revenir en arrière)"
    if cmd == "/pause":
        days = int(re.sub(r"\D", "", arg) or 7)
        until = datetime.now(timezone.utc) + timedelta(days=min(days, 90))
        tg["paused_until"] = until.replace(microsecond=0).isoformat()
        return f"⏸ Notifications coupées pendant {days} jour{'s' if days > 1 else ''} (jusqu'au {until:%d/%m}). /reprendre pour les remettre. Le site continue de se mettre à jour."
    if cmd == "/reprendre":
        tg["paused_until"] = None
        return "▶️ Notifications réactivées."
    if cmd in ("/resume", "/résumé", "/recap"):
        if on_resume:
            on_resume()
        return None
    if cmd == "/statut":
        p = tg.get("paused_until")
        return ("⚙️ <b>Réglages</b>\n"
                f"Notifications : {'en pause jusqu’au ' + p[8:10] + '/' + p[5:7] if p and p > datetime.now(timezone.utc).isoformat() else 'actives'}\n"
                f"Métiers : {', '.join(tg['fams']) if tg['fams'] else 'tous les métiers business'}\n"
                f"Boîtes suivies : {', '.join(tg['follow']) if tg['follow'] else 'aucune'}")
    return "Je n'ai pas compris. " + HELP


# ------------------------------------------------------------------ data synced from the site
def load_synced():
    """{"radar-prefs": {...}, "radar-apps": [...]} from the Google Sheet, or {} if the sync isn't set up."""
    url, token = os.environ.get("SYNC_URL"), os.environ.get("SYNC_TOKEN")
    if not url or not token:
        return {}
    try:
        r = json.loads(get_text(f"{url}?token={quote(token)}"))
        if not r.get("ok"):
            print(f"  Synchro : {r.get('error')}")
            return {}
        return {k: v.get("data") for k, v in (r.get("items") or {}).items()}
    except Exception as e:
        print(f"  Synchro : {e}")
        return {}


def followed(state, synced):
    site = list(((synced.get("radar-prefs") or {}).get("follow") or {}).keys())
    return list(dict.fromkeys(tg_state(state)["follow"] + site))


def watched_jobs(synced):
    """Offer ids I care about: favourites + applications still running."""
    ids = set(((synced.get("radar-prefs") or {}).get("fav") or {}).keys())
    for a in synced.get("radar-apps") or []:
        if a.get("jobId") and a.get("status") not in ("Refus", "Abandonné", "Offre"):
            ids.add(a["jobId"])
    return ids


def favourite_alerts(state, synced, cfg, today):
    """❌ a favourite / followed offer just closed · ⏰ its deadline is in 3 days or less. Each alert is sent once."""
    ids = watched_jobs(synced)
    if not ids:
        return
    sent = state.setdefault("fav_alerts", {})
    base = cfg.get("dashboard_url", "")
    closed, soon = [], []
    for jid in ids:
        j = state["jobs"].get(jid)
        if not j:
            continue
        done = sent.setdefault(jid, [])
        if j.get("closed") and "closed" not in done:
            closed.append(j)
            done.append("closed")
        dl = j.get("deadline") or (j.get("details") or {}).get("deadline")
        if dl and not j.get("closed") and "dl" not in done:
            try:
                left = (date.fromisoformat(dl[:10]) - today).days
            except ValueError:
                continue
            if 0 <= left <= 3:
                soon.append((left, j))
                done.append("dl")
    for k in [k for k in sent if k not in state["jobs"]]:
        del sent[k]
    if not closed and not soon:
        return
    link = lambda j: f"{base}offre.html?id={j['id']}" if base else j["url"]
    lines = []
    if soon:
        lines.append("<b>⏰ Deadline proche sur tes favoris</b>")
        lines += [f'• J-{left} — <b>{notify.esc(j["company"])}</b> — <a href="{notify.esc(link(j))}">{notify.esc(j["title"])}</a>'
                  for left, j in sorted(soon, key=lambda x: x[0])]
    if closed:
        lines.append(("\n" if soon else "") + "<b>❌ Offre fermée</b> (favori ou candidature en cours)")
        lines += [f'• <b>{notify.esc(j["company"])}</b> — {notify.esc(j["title"])}' for j in closed]
    notify.send("\n".join(lines))
