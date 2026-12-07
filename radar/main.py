"""Radar Stages Tech — scans career sites of French Tech start-ups and Big Tech, stores internships, notifies on Telegram.

Usage:
  python -m radar scan            # one scan (what GitHub runs every 15 min)
  python -m radar test [NAME...]  # test sources without saving anything
  python -m radar telegram TOKEN  # find your chat id + send a test message
"""
import concurrent.futures as cf
import csv
import hashlib
import json
import os
import re
import sys
import time
from datetime import date, datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None

from . import notify, remote
from .classify import STRONG_TARGET, classify, country
from .details import analyze, evaluate, fill_details, is_closed, store_text
from .sections import domain, section
from .sources import FETCHERS, workday_posted

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE_PATH = os.path.join(ROOT, "data", "state.json")
DASH_PATH = os.path.join(ROOT, "docs", "jobs.json")
OFFERS_DIR = os.path.join(ROOT, "docs", "offers")
MISSING_BEFORE_CLOSED = 3     # scans in a row without the posting before we call it closed
KEEP_CLOSED_DAYS = 30
SCHEMA = 1                    # bump when sources change a lot, to re-seed silently once
SITE_V = 2                    # bump when the site data format changes, to rewrite docs/*.json once
DETAILS_V = 4                # bump when details.analyze() improves, to re-read saved descriptions once


def load_config():
    with open(os.path.join(ROOT, "config.json"), encoding="utf-8") as f:
        cfg = json.load(f)
    if not cfg.get("dashboard_url") and os.environ.get("GITHUB_REPOSITORY"):
        owner, repo = os.environ["GITHUB_REPOSITORY"].split("/")
        cfg["dashboard_url"] = f"https://{owner.lower()}.github.io/{repo}/"
    return cfg


def load_companies():
    with open(os.path.join(ROOT, "companies.csv"), encoding="utf-8") as f:
        return [r for r in csv.DictReader(f) if r.get("name") and not r["name"].startswith("#")]


def load_state():
    if os.path.exists(STATE_PATH):
        with open(STATE_PATH, encoding="utf-8") as f:
            return json.load(f)
    return {"initialized": False, "jobs": {}, "sources": {}}


def skey(c):
    """One firm can have several sources."""
    return f'{c["name"]}#{c["source"]}#{c.get("source_id") or c.get("source_url")}'


def fingerprint(state):
    s = json.loads(json.dumps(state))
    for v in s["sources"].values():
        for k in ("last_ok", "raw", "suspect", "max_raw"):
            v.pop(k, None)
    return hashlib.sha1(json.dumps(s, sort_keys=True).encode()).hexdigest()


def now_iso():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def local_now(cfg):
    try:
        tz = ZoneInfo(cfg.get("timezone", "Europe/Paris"))
    except Exception:  # no tz database (bare Windows Python): Paris winter time
        tz = timezone(timedelta(hours=1))
    return datetime.now(tz)


# ------------------------------------------------------------------ fetching
def fetch_one(c):
    t0 = time.time()
    try:
        raw = FETCHERS[c["source"]](c)
        return c, True, raw, round(time.time() - t0, 1)
    except Exception as e:  # one broken site must never stop the others
        msg = f"{type(e).__name__}: {e}"[:160]
        return c, False, msg, round(time.time() - t0, 1)


def fetch_all(companies):
    active = [c for c in companies if c.get("source") in FETCHERS]
    with cf.ThreadPoolExecutor(20) as ex:
        return list(ex.map(fetch_one, active))


# ------------------------------------------------------------------ scan
def iso_to_dt(s):
    try:
        return datetime.fromisoformat(s)
    except Exception:
        return None


def minutes_since(s):
    d = iso_to_dt(s) if s else None
    return (datetime.now(timezone.utc) - d).total_seconds() / 60 if d else 1e9


def norm_url(u):
    """Same posting, different link (tracking params...): keep host + path + the job id params only."""
    p = urlparse(u or "")
    q = {k: v for k, v in parse_qs(p.query).items() if k in ("gh_jid", "id", "jobId", "job")}
    return f"{p.netloc.lower().replace('www.', '')}{p.path.rstrip('/')}?{sorted(q.items())}"


def norm_title(t):
    return re.sub(r"[^a-z0-9]", "", (t or "").lower())


def all_sources(companies, state):
    rows = [dict(c) for c in companies]
    for a in state.get("auto_sources", {}).values():
        rows.append(dict(a, auto=True))
    return rows


def scan(force=None):
    t0 = time.time()
    cfg = load_config()
    companies = load_companies()
    state = load_state()
    before = fingerprint(state)
    first_run = not state["initialized"]
    now = now_iso()
    jobs = state["jobs"]
    new = []
    reseed = state.get("schema") != SCHEMA
    state["schema"] = SCHEMA
    cibles = {c["name"] for c in companies if c.get("cible")}
    synced = remote.load_synced()  # favourites / followed firms from the site (if the Google Sheet sync is set up)
    remote.read_commands(state, companies, on_resume=lambda: morning_digest(cfg, state, cibles, force=True))

    # Mode: "fast" = tier 1 only; "full" every ~15 min = everything; "deep" every hour = whole Workday boards
    full = force in ("full", "deep") or (force != "fast" and minutes_since(state.get("last_full")) >= 14)
    deep = full and (force == "deep" or minutes_since(state.get("last_deep")) >= 55)
    mode = "deep" if deep else "full" if full else "fast"
    rows = all_sources(companies, state)
    if not full:
        rows = [r for r in rows if r.get("tier") == "1"]
    names = {c["name"] for c in companies}
    for k in [k for k, a in state.get("auto_sources", {}).items() if a["name"] not in names]:
        del state["auto_sources"][k]
    active, wd_ready = [], []
    for r in rows:
        if deep and r["source"] == "oracle":
            r["deep"] = True
        if not full:
            r["fast"] = True
        s = state["sources"].get(skey(r), {})
        if s.get("cooldown_until", "") > now:  # backing off after an anti-robot check
            continue
        if r["source"] == "workday" and force not in ("full", "deep"):
            wd_ready.append(r)  # Workday: one board per scan, in turn (they rate-limit GitHub's shared servers)
            continue
        active.append(r)
    if wd_ready:
        r = min(wd_ready, key=lambda r: state["sources"].get(skey(r), {}).get("last_try", ""))
        state["sources"].setdefault(skey(r), {"fails": 0})["last_try"] = now
        active.append(r)
    print(f"Scan {mode} : {len(active)} sources")

    open_jobs = [j for j in jobs.values() if not j.get("closed")]
    title_index = {(j["company"], norm_title(j["title"])): j["id"] for j in open_jobs}
    to_check = []  # (job, counts_as_missing) to confirm closed by opening the posting

    for c, ok, payload, secs in fetch_all(active):
        name, sk = c["name"], skey(c)
        src = state["sources"].setdefault(sk, {"fails": 0})
        if not ok:
            src["fails"] = min(src.get("fails", 0) + 1, 999)
            src["error"] = payload
            src.setdefault("fail_since", now)
            pause = 45 if "anti-robot" in payload else (60 if c["source"] == "workday" else 10) if "429" in payload else 0
            if pause:
                src["cooldown_until"] = (datetime.now(timezone.utc) + timedelta(minutes=pause)).replace(microsecond=0).isoformat()
            print(f"  ✗ {name:32s} {payload}")
            continue
        prev = src.get("raw") or 0
        if prev >= 10 and len(payload) < prev * 0.5 and src.get("suspect", 0) < 6 and not c.get("deep") and c["source"] != "workday":
            src["suspect"] = src.get("suspect", 0) + 1
            print(f"  ? {name:32s} {len(payload)} offres au lieu de ~{prev}, scan ignoré")
            continue
        for k in ("suspect", "cooldown_until", "fail_since"):
            src.pop(k, None)
        seeding = first_run or reseed or (not src.get("ever_ok") and not c.get("auto"))
        src.update({"fails": 0, "error": None, "ever_ok": True, "last_ok": now, "raw": len(payload)})
        src["max_raw"] = max(src.get("max_raw", 0), len(payload))
        if payload:
            src.pop("zero_since", None)
        elif src["max_raw"] >= 3:  # used to list jobs, now empty: maybe the site changed
            src.setdefault("zero_since", now)
        seen_now = set()
        for r in payload:
            company, cat, tier, hq = name, c["category"], c["tier"], c.get("hq", "")
            level, cycle, region = classify(r["title"], cat, r.get("location", ""))
            if not level:
                continue
            jid = hashlib.sha1(f"{company}|{r['key']}".encode()).hexdigest()[:16]
            seen_now.add(jid)
            if jid in jobs:
                j = jobs[jid]
                j.update({"title": r["title"], "url": r["url"], "location": r.get("location", ""), "key": r["key"],
                          "level": level, "cycle": cycle, "region": region, "missing": 0, "skey": sk,
                          "category": cat, "tier": tier})
                if r.get("description") and "details" not in j:
                    j["details"] = analyze(clean_html(r["description"]), r["title"])
                if r.get("description") and level == "A" and not j.get("text_saved"):
                    store_text(j, clean_html(r["description"]), OFFERS_DIR)
                if r.get("posted") and not j.get("posted"):
                    j["posted"] = r["posted"]
                j.pop("closed", None)
                continue
            dup = title_index.get((company, norm_title(r["title"])))
            if r.get("posted") and r["posted"] < (date.today() - timedelta(days=3)).isoformat():
                dup = dup or "old"  # published days ago, just found now: not "new"
            jobs[jid] = {
                "id": jid, "company": company, "category": cat, "tier": tier, "hq": hq,
                "title": r["title"], "location": r.get("location", ""), "url": r["url"], "posted": r.get("posted"),
                "level": level, "cycle": cycle, "region": region, "source": c["source"],
                "first_seen": now, "seed": bool(seeding or dup), "missing": 0, "skey": sk, "key": r["key"],
            }
            if r.get("description"):
                jobs[jid]["details"] = analyze(clean_html(r["description"]), r["title"])
                if level == "A":
                    store_text(jobs[jid], clean_html(r["description"]), OFFERS_DIR)
            title_index[(company, norm_title(r["title"]))] = jid
            if not (seeding or dup):
                new.append(jobs[jid])
        partial = c["source"] in ("workday", "oracle") and not c.get("deep")
        for j in jobs.values():
            if j.get("skey") == sk and j["id"] not in seen_now and not j.get("closed"):
                to_check.append((j, not partial))
        print(f"  ✓ {name:32s} {len(payload):4d} offres lues, {len(seen_now):3d} stages ({secs}s)")

    if state.get("details_v") != DETAILS_V:  # date reading improved: re-read the descriptions already saved
        for j in jobs.values():
            path = os.path.join(OFFERS_DIR, f"{j['id']}.json")
            if j.get("text_saved") and os.path.exists(path):
                with open(path, encoding="utf-8") as f:
                    j["details"] = analyze(json.load(f).get("text", ""), j["title"])
        state["details_v"] = DETAILS_V
    confirm_closures(to_check, now)
    fill_posted_dates(jobs, budget=8)  # one Workday request per offer: keep it small
    fill_details(jobs, budget=150 if full else 40, folder=OFFERS_DIR)
    if full:
        state["last_full"] = now
        if deep:
            state["last_deep"] = now

    cutoff = (datetime.now(timezone.utc) - timedelta(days=KEEP_CLOSED_DAYS)).isoformat()
    for jid in [k for k, j in jobs.items() if j.get("closed") and j["closed"] < cutoff]:
        del jobs[jid]
    known = {skey(c) for c in all_sources(companies, state)}
    for k in [k for k in state["sources"] if k not in known]:
        del state["sources"][k]

    if first_run:
        welcome(cfg, jobs, cibles)
        state["initialized"] = True
    else:
        notify_new(cfg, new, cibles, state, synced)
        morning_digest(cfg, state, cibles)
        remote.favourite_alerts(state, synced, cfg, local_now(cfg).date())
        health_alerts(cfg, state, companies)

    if state.get("site_v") != SITE_V:
        state["site_v"] = SITE_V
    if fingerprint(state) != before or not os.path.exists(DASH_PATH):
        save(state, companies, cfg)
        print(f"État mis à jour ({len(new)} nouvelles offres) en {time.time() - t0:.0f} s.")
    else:
        print(f"Aucun changement ({time.time() - t0:.0f} s).")


def confirm_closures(items, now, budget=40):
    """Open each missing posting once: closed right away if it's gone, otherwise count the miss."""
    checks = [j for j, _ in items if not j.get("close_checked")][:budget]
    verdict = {}
    with cf.ThreadPoolExecutor(10) as ex:
        for j, v in ex.map(lambda j: (j, is_closed(j)), checks):
            verdict[j["id"]] = v
    for j, counts in items:
        v = verdict.get(j["id"])
        if v is True:
            j["closed"] = now
            j.pop("close_checked", None)
        elif counts:
            j["missing"] = j.get("missing", 0) + 1
            if v is False:
                j["close_checked"] = True  # still online: wait for the 3 misses
            if j["missing"] >= MISSING_BEFORE_CLOSED:
                j["closed"] = now


def clean_html(s):
    from .details import clean
    return clean(s)


def fill_posted_dates(jobs, budget=300):
    """Workday lists only say "Posted 30+ Days Ago": fetch the exact date once per posting."""
    todo = [j for j in jobs.values() if j["source"] == "workday" and not j.get("posted")
            and not j.get("posted_tried") and not j.get("closed")][:budget]
    if not todo:
        return

    for j in todo:  # one at a time: Workday rate-limits GitHub's servers
        try:
            time.sleep(1)
            d = workday_posted(j["url"])
        except Exception as e:
            if "429" in str(e):
                return  # try again at a later scan
            d = None
        j["posted_tried"] = True
        if d:
            j["posted"] = d


# ------------------------------------------------------------------ messages
def dash_link(cfg):
    return f'\n\n📊 <a href="{cfg["dashboard_url"]}">Tableau de bord</a>' if cfg.get("dashboard_url") else ""


PREFERRED_REGIONS = {"Paris / France": 3, "London / UK": 1, "Europe (autre)": 1}


def relevance(j):
    """Higher = more interesting. Used to order messages and lists."""
    s = {"1": 2, "2": 1}.get(j["tier"], 0) + PREFERRED_REGIONS.get(j.get("region"), 0)
    if STRONG_TARGET.search(j["title"]):
        s += 3
    if j.get("cycle") == "Stage 6 mois":
        s += 1
    return s


def sort_key(j):
    return (-relevance(j), j["company"], j["title"])


def diverse(jobs, n, per_company=2):
    out, seen = [], {}
    for j in sorted(jobs, key=sort_key):
        if seen.get(j["company"], 0) < per_company:
            out.append(j)
            seen[j["company"]] = seen.get(j["company"], 0) + 1
        if len(out) == n:
            break
    return out


def welcome(cfg, jobs, cibles):
    prof = cfg.get("profile", {})
    good = [j for j in jobs.values() if not j.get("closed") and section(j, cibles) != "autre"
            and evaluate(dict(j, country=country(j.get("location", ""), j["title"])), prof)["status"] != "no"]
    n_b = sum(1 for j in jobs.values() if not j.get("closed")) - len(good)
    msg = (f"📡 <b>Radar Stages Tech activé !</b>\n{len(good)} stages business (sales, bizops, product, marketing, finance…) "
           f"sont déjà ouverts en Europe (+{n_b} autres stages). À partir de maintenant, tu reçois chaque nouvelle offre dès sa publication.")
    if good:
        msg += "\n\n<b>Déjà ouvertes (extrait) :</b>\n\n" + "\n\n".join(notify.job_line(j) for j in diverse(good, 20))
    notify.send(msg + dash_link(cfg))


def notify_new(cfg, new, cibles, state=None, synced=None):
    """One message per scan with the new business offers: start-ups first, then Big Tech. Other internships stay on the site."""
    prof = cfg.get("profile", {})
    base = cfg.get("dashboard_url", "")
    mark = {"eligible": "✓ éligible", "check": "? à vérifier"}
    state = state if state is not None else {}
    if state and remote.is_paused(state):
        return
    follow = {remote._norm(f) for f in remote.followed(state, synced or {})} if state else set()
    fams = set(remote.tg_state(state).get("fams") or []) if state else set()
    groups = {"follow": [], "startup": [], "bigtech": []}
    for j in sorted(new, key=sort_key):
        jj = dict(j, country=country(j.get("location", ""), j["title"]) or (j.get("details") or {}).get("country", ""))
        sec = section(jj, cibles)
        if any(f and f in remote._norm(j["company"]) for f in follow):
            link = f"{base}offre.html?id={j['id']}" if base else j["url"]
            groups["follow"].append(f'• <b>{notify.esc(j["company"])}</b> — <a href="{notify.esc(link)}">{notify.esc(j["title"])}</a>'
                                   + (f' · {notify.esc(j.get("location") or "")}' if j.get("location") else ""))
            continue  # followed firm: always sent, whatever the filters
        if sec == "autre" or j.get("region") not in cfg.get("notify_regions", ["Paris / France", "London / UK", "Autre / NC"]):
            continue  # rest of Europe: on the site, but no ping (e.g. Amazon ops internships in every EU warehouse)
        ev = evaluate(jj, prof)
        e = ev["status"]
        if e == "no" or ev.get("early"):
            continue  # wrong dates, language, graduation year...: on the site ("Non éligibles"), never on Telegram
        fam, _ = domain(jj)
        if fams and fam not in fams:
            continue  # /metiers filter set from Telegram
        link = f"{base}offre.html?id={j['id']}" if base and j.get("text_saved") else j["url"]
        line = (f'• <b>{notify.esc(j["company"])}</b> — <a href="{notify.esc(link)}">{notify.esc(j["title"])}</a>\n'
                f'   {mark[e]} · {notify.esc(fam)}' + (f' · {notify.esc(j.get("location") or "")}' if j.get("location") else ""))
        groups[sec].append(line)
    total = sum(len(g) for g in groups.values())
    if not total:
        return
    blocks = []
    for key, title, cap in (("follow", "👀 Boîtes que tu suis", 40), ("startup", "🚀 Start-ups / scale-ups", 40), ("bigtech", "🏢 Big Tech", 30)):
        g = groups[key]
        if g:
            more = f"\n… et {len(g) - cap} autres sur le site" if len(g) > cap else ""
            blocks.append(f"<b>{title}</b> ({len(g)})\n" + "\n".join(g[:cap]) + more)
    notify.send(f"🆕 <b>{total} nouvelle{'s' if total > 1 else ''} offre{'s' if total > 1 else ''}</b>\n\n"
                + "\n\n".join(blocks) + dash_link(cfg))


def health_alerts(cfg, state, companies):
    """⚠️ a source broken (or suddenly empty) for 24 h · ✅ when it's back · 🔑 cron-job.org token about to expire."""
    names = {c["name"] for c in companies}
    now = datetime.now(timezone.utc)
    broken, back = [], []
    for k, s in state["sources"].items():
        firm = k.split("#")[0]
        if firm not in names:
            continue
        since = s.get("fail_since") if s.get("fails") else s.get("zero_since")
        why = (s.get("error") or "")[:70] if s.get("fails") else "ne renvoie plus aucune offre (site changé, ou plus aucun poste ouvert)"
        limit = 72 if "429" in (s.get("error") or "") and s.get("fails") else 24  # rate limits often clear by themselves
        if since and (now - iso_to_dt(since)).total_seconds() > limit * 3600:
            if not s.get("alerted"):
                broken.append((firm, why))
                s["alerted"] = now.replace(microsecond=0).isoformat()
        elif s.get("alerted") and not s.get("fails") and not s.get("zero_since"):
            back.append(firm)
            s.pop("alerted", None)
    if broken:
        notify.send("⚠️ <b>Source en panne depuis plus de 24 h</b>\n" + "\n".join(f"• <b>{notify.esc(f)}</b> — {notify.esc(w)}" for f, w in broken)
                    + "\n\nLe site de la boîte a sans doute changé : demande à Claude de réparer sa ligne dans companies.csv.")
    if back:
        notify.send("✅ De nouveau lue(s) par le radar : " + ", ".join(notify.esc(f) for f in back))
    exp = cfg.get("cron_token_expires")
    if exp:
        try:
            left = (date.fromisoformat(exp) - local_now(cfg).date()).days
        except ValueError:
            return
        key = "J-7" if 0 < left <= 7 else "J0" if left <= 0 else None
        if key and state.get("token_reminder") != f"{exp}:{key}":
            state["token_reminder"] = f"{exp}:{key}"
            notify.send(f"🔑 <b>Ton token cron-job.org {'expire dans ' + str(left) + ' jour' + ('s' if left > 1 else '') if left > 0 else 'a expiré'}</b> ({exp}).\n"
                        "Sans lui, les scans ne tournent plus toutes les 15 min. GitHub → Settings → Developer settings → Fine-grained tokens → "
                        "Regenerate, puis colle le nouveau token dans cron-job.org (en-tête Authorization: Bearer …), "
                        "et mets la nouvelle date dans config.json → cron_token_expires.")


def morning_digest(cfg, state, cibles, force=False):
    """Once a day after `digest_hour` (Paris time): yesterday's eligible business offers + this week's deadlines."""
    now = local_now(cfg)
    today = now.date().isoformat()
    if not force and (now.hour < int(cfg.get("digest_hour", 8)) or state.get("last_digest") == today or remote.is_paused(state)):
        return
    if not force:
        state["last_digest"] = today
    prof, base = cfg.get("profile", {}), cfg.get("dashboard_url", "")
    since = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()
    fresh, soon, eligible = [], [], []
    for j in state["jobs"].values():
        if j.get("closed"):
            continue
        jj = dict(j, country=country(j.get("location", ""), j["title"]))
        if section(jj, cibles) == "autre":
            continue
        ev = evaluate(jj, prof)
        dl = j.get("deadline") or (j.get("details") or {}).get("deadline")
        if ev["status"] == "eligible":
            eligible.append(j)
            if not j.get("seed") and j.get("first_seen", "") >= since:
                fresh.append(j)
        if dl and ev["status"] != "no" and 0 <= (date.fromisoformat(dl[:10]) - now.date()).days <= 7:
            soon.append((dl, j))
    link = lambda j: f"{base}offre.html?id={j['id']}" if base else j["url"]
    line = lambda j: f'• <b>{notify.esc(j["company"])}</b> — <a href="{notify.esc(link(j))}">{notify.esc(j["title"])}</a>'
    mois = ['janv.', 'févr.', 'mars', 'avr.', 'mai', 'juin', 'juil.', 'août', 'sept.', 'oct.', 'nov.', 'déc.'][now.month - 1]
    in_fr = [j for j in eligible if j.get("region") == "Paris / France"]
    msg = (f"☀️ <b>Ton résumé du {now.day} {mois}</b>\n"
           f"{len(eligible)} stages business où tu es éligible en ce moment, dont {len(in_fr)} en France.")
    if fresh:
        msg += f"\n\n<b>✓ {len(fresh)} nouvelle{'s' if len(fresh) > 1 else ''} offre{'s' if len(fresh) > 1 else ''} éligible{'s' if len(fresh) > 1 else ''} (24 h)</b>\n" + "\n".join(
            line(j) for j in sorted(fresh, key=sort_key)[:25])
    else:
        msg += "\n\nRien de nouveau d'éligible ces dernières 24 h."
        best = sorted(in_fr or eligible, key=lambda j: (-relevance(j), j.get("first_seen", "")))[:5]
        if best:  # keep the message useful: a few good ones still open
            msg += "\n\n<b>🎯 Toujours ouvertes, à ne pas rater</b>\n" + "\n".join(line(j) for j in best)
    if soon:
        msg += "\n\n<b>⏰ Deadlines dans les 7 jours</b>\n" + "\n".join(
            f'• {dl[8:10]}/{dl[5:7]} — <b>{notify.esc(j["company"])}</b> — <a href="{notify.esc(link(j))}">{notify.esc(j["title"])}</a>'
            for dl, j in sorted(soon, key=lambda x: x[0])[:15])
    notify.send(msg + dash_link(cfg))


# ------------------------------------------------------------------ files
def save(state, companies, cfg):
    os.makedirs(os.path.dirname(STATE_PATH), exist_ok=True)
    os.makedirs(os.path.dirname(DASH_PATH), exist_ok=True)
    with open(STATE_PATH, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=0, sort_keys=True)
    recent = (datetime.now(timezone.utc) - timedelta(days=14)).isoformat()
    jobs = [j for j in state["jobs"].values() if not j.get("closed") or j["closed"] >= recent]
    cibles = {c["name"] for c in companies if c.get("cible")}
    labels = {c["name"]: c.get("label", "") for c in companies}
    stages = {c["name"]: c.get("stage", "") for c in companies}
    out, groups = [], {}
    for j in sorted(jobs, key=lambda x: x["first_seen"]):
        g = (j["company"], norm_title(j["title"]), norm_title(j.get("location", "")))
        if g in groups and not j.get("closed"):
            continue  # same offer listed twice: keep the first one
        groups[g] = True
        det = j.get("details") or {}
        j = {k: v for k, v in j.items() if k not in ("missing", "posted_tried", "details_tried", "text_tried", "skey", "key",
                                                    "close_checked", "region", "hq", "upgraded", "seed_reason")}
        j["score"] = relevance(j)
        j["country"] = country(j.get("location", ""), j["title"]) or det.get("country", "")
        if not j.get("deadline") and det.get("deadline"):
            j["deadline"] = det["deadline"]
        j["domain"], j["sub"] = domain(j)
        j["label"] = labels.get(j["company"], "")
        j["stage"] = stages.get(j["company"], "")
        j["section"] = section(j, cibles)
        j["elig"] = evaluate(j, cfg.get("profile", {}))
        j["published"] = j.get("posted") or (None if j.get("seed") else j["first_seen"][:10])
        j["details"] = {k: v for k, v in det.items() if k in ("duration", "start", "documents", "tests", "rolling", "grad_years", "pay", "remote")}
        out.append(j)
    out.sort(key=lambda j: (j.get("first_seen") if not j.get("seed") else (j["published"] or ""), j["score"]), reverse=True)
    firms = sorted(({"name": c["name"], "sector": c["category"], "label": c.get("label", ""), "url": c.get("careers_url", ""), "hq": c.get("hq", ""), "stage": c.get("stage", ""),
                     "auto": c.get("source") in FETCHERS, "bigtech": bool(c.get("cible")),
                     "open": sum(1 for j in out if j["company"] == c["name"] and not j.get("closed") and j["section"] != "autre")}
                    for c in companies), key=lambda x: x["name"].lower())
    # Split for a light site: business offers + the last 3 days of everything load first, the rest on demand.
    recent3 = (datetime.now(timezone.utc) - timedelta(days=3)).isoformat()
    main_jobs = [j for j in out if j["section"] != "autre" or (not j.get("seed") and j.get("first_seen", "") >= recent3)]
    with open(os.path.join(os.path.dirname(DASH_PATH), "autres.json"), "w", encoding="utf-8") as f:
        json.dump({"jobs": [j for j in out if j["section"] == "autre"]}, f, ensure_ascii=False, separators=(",", ":"))
    with open(DASH_PATH, "w", encoding="utf-8") as f:
        json.dump({"updated": now_iso(), "jobs": main_jobs, "cibles": sorted(cibles), "firms": firms,
                   "stats": stats(state, companies, out),
                   "profile": {"first_name": cfg.get("first_name", ""), "tracker_sheet_url": cfg.get("tracker_sheet_url", ""),
                               **{k: v for k, v in (cfg.get("profile") or {}).items() if k in ("available_from", "available_to")}}},
                  f, ensure_ascii=False, separators=(",", ":"))


def stats(state, companies, out):
    """The few figures shown in Stats."""
    rows = all_sources(companies, state)
    readable = [c for c in rows if c.get("source") in FETCHERS]
    ok = [c for c in readable if state["sources"].get(skey(c), {}).get("ever_ok") and not state["sources"].get(skey(c), {}).get("fails")]
    def broken(s):
        if not s.get("fails"):
            return False
        limited = "429" in (s.get("error") or "") and minutes_since(s.get("fail_since")) < 72 * 60
        return not limited  # rate limited (works from a PC, blocked from GitHub for a while): not a breakdown
    down = sorted({c["name"] for c in readable if broken(state["sources"].get(skey(c), {}))})
    slowed = sorted({c["name"] for c in readable if state["sources"].get(skey(c), {}).get("fails") and not broken(state["sources"].get(skey(c), {}))})
    week = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
    fresh = [j for j in out if not j.get("seed") and j.get("first_seen", "") >= week]
    lat = [(date.fromisoformat(j["first_seen"][:10]) - date.fromisoformat(j["posted"][:10])).days
           for j in state["jobs"].values() if not j.get("seed") and j.get("posted") and j.get("first_seen")]
    spotted = {j["company"] for j in out if not j.get("closed")}
    return {"last_full": state.get("last_full"), "week_total": len(fresh),
            "week_cibles": sum(1 for j in fresh if j["section"] != "autre"),
            "sources_ok": len({c["name"] for c in ok}), "sources_total": len({c["name"] for c in readable}), "down": down, "slowed": slowed,
            "same_day": [sum(1 for x in lat if x <= 0), len(lat)],
            "firms_spotted": len(spotted), "firms_checked": len({c["name"] for c in ok})}


# ------------------------------------------------------------------ CLI helpers
def test(names):
    companies = [c for c in load_companies() if not names or any(n.lower() in c["name"].lower() for n in names)]
    cibles = {c["name"] for c in companies if c.get("cible")}
    results = fetch_all(companies)
    ok = 0
    for c, good, payload, secs in sorted(results, key=lambda r: r[0]["name"]):
        if not good:
            print(f"✗ {c['name']:30s} [{c['source']}] {payload}")
            continue
        ok += 1
        a, b = [], []
        for r in payload:
            lv, _, _ = classify(r["title"], c["category"], r.get("location", ""))
            if lv:
                (a if section({"title": r["title"], "level": lv, "company": c["name"]}, cibles) != "autre" else b).append(r)
        print(f"✓ {c['name']:30s} [{c['source']}] {len(payload):4d} lues · {len(a)} stages business · {len(b)} autres stages ({secs}s)")
        for r in a[:4]:
            print(f"      🎯 {r['title'][:80]}  ({r.get('location', '')[:30]})")
    print(f"\n{ok}/{len(results)} sources OK")


def telegram_setup(token):
    from .http import get_json
    me = get_json(f"https://api.telegram.org/bot{token}/getMe")["result"]
    print(f"Bot trouvé : @{me['username']}")
    ups = get_json(f"https://api.telegram.org/bot{token}/getUpdates")["result"]
    chats = {u["message"]["chat"]["id"]: u["message"]["chat"].get("first_name", "") for u in ups if "message" in u}
    if not chats:
        print("Aucun message reçu : ouvre ton bot dans Telegram, appuie sur « Démarrer » (ou envoie-lui « salut »), puis relance cette commande.")
        return
    for cid, who in chats.items():
        print(f"\n➡️  TELEGRAM_CHAT_ID = {cid}   ({who})")
        os.environ["TELEGRAM_BOT_TOKEN"], os.environ["TELEGRAM_CHAT_ID"] = token, str(cid)
        notify.send("✅ Radar Stages Tech est bien connecté à ton Telegram !")
    print("\nMessage de test envoyé. Copie ce numéro, il servira pour GitHub.")


def main(argv):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # emojis in the Windows console
    cmd = argv[1] if len(argv) > 1 else "scan"
    if cmd == "scan":
        scan(argv[2].lstrip("-") if len(argv) > 2 else None)
    elif cmd == "test":
        test(argv[2:])
    elif cmd == "telegram" and len(argv) > 2:
        telegram_setup(argv[2])
    else:
        print(__doc__)
