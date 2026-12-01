"""Read each offer's description once, extract what matters (graduation year, dates, duration,
languages, documents, tests, visa), and decide whether the candidate is eligible."""
import concurrent.futures as cf
import html as htmllib
import json
import re
from datetime import date
from urllib.parse import quote

from .http import get_json, get_text

I = re.I
MONTHS = {"jan": 1, "janv": 1, "january": 1, "janvier": 1, "feb": 2, "february": 2, "fév": 2, "fev": 2, "février": 2,
          "fevrier": 2, "mar": 3, "march": 3, "mars": 3, "apr": 4, "april": 4, "avr": 4, "avril": 4, "may": 5, "mai": 5,
          "jun": 6, "june": 6, "juin": 6, "jul": 7, "july": 7, "juil": 7, "juillet": 7, "aug": 8, "august": 8, "août": 8,
          "aout": 8, "sep": 9, "sept": 9, "september": 9, "septembre": 9, "oct": 10, "october": 10, "octobre": 10,
          "nov": 11, "november": 11, "novembre": 11, "dec": 12, "december": 12, "déc": 12, "décembre": 12, "decembre": 12}
MONTH_RX = r"(janv(?:ier)?|jan(?:uary)?|f[ée]v(?:rier)?|feb(?:ruary)?|mars|mar(?:ch)?|avr(?:il)?|apr(?:il)?|mai|may|juin|june?|juil(?:let)?|july?|ao[uû]t|aug(?:ust)?|sept?(?:ember|embre)?|oct(?:ober|obre)?|nov(?:ember|embre)?|d[ée]c(?:ember|embre)?)"
QUARTERS = {"q1": 1, "q2": 4, "q3": 7, "q4": 10, "s1": 1, "s2": 7, "h1": 1, "h2": 7}
LANGS = {"german": "allemand", "allemand": "allemand", "italian": "italien", "italien": "italien", "spanish": "espagnol",
         "espagnol": "espagnol", "dutch": "néerlandais", "néerlandais": "néerlandais", "mandarin": "mandarin",
         "chinese": "chinois", "japanese": "japonais", "korean": "coréen", "arabic": "arabe", "portuguese": "portugais",
         "swedish": "suédois", "polish": "polonais", "norwegian": "norvégien", "danish": "danois", "finnish": "finnois",
         "russian": "russe", "turkish": "turc", "hebrew": "hébreu", "cantonese": "cantonais", "french": "français",
         "français": "français", "english": "anglais", "anglais": "anglais"}
TESTS = [("HireVue", r"hirevue"), ("Pymetrics", r"pymetrics"), ("SHL", r"\bshl\b"), ("Cappfinity", r"cappfinity"),
         ("Sova", r"\bsova\b"), ("Aon", r"\baon\b"), ("Arctic Shores", r"arctic shores"), ("Codility", r"codility"),
         ("Tests en ligne", r"online (test|assessment)|numerical reasoning|verbal reasoning|psychometric|tests? (en ligne|de raisonnement)"),
         ("Entretien vidéo", r"video interview|recorded interview|entretien vid[ée]o"),
         ("Case study", r"case study|étude de cas"), ("Superday", r"superday|assessment cent(er|re)")]
VISA_COUNTRIES = {"Royaume-Uni", "États-Unis", "Canada", "Singapour", "Hong Kong", "Japon", "Australie", "Inde", "Chine",
                  "Corée du Sud", "Émirats arabes unis", "Arabie saoudite", "Qatar", "Brésil", "Mexique", "Philippines",
                  "Taïwan", "Kazakhstan"}


def clean(html):
    t = htmllib.unescape(htmllib.unescape(html or ""))
    t = re.sub(r"<(br|p|/p|li|/li|div|/div|h\d|/h\d)\b[^>]*>", "\n", t, flags=I)
    t = re.sub(r"<[^>]+>", " ", t)
    return re.sub(r"[ \t\xa0]+", " ", t).strip()


# ----------------------------------------------------------------- fetching descriptions
def fetch_description(j):
    """Return (description text, extra fields) for one job, using the cheapest endpoint of its platform."""
    src, url, key = j.get("source"), j.get("url", ""), str(j.get("key", ""))
    if "myworkdayjobs.com" in url:
        src = "workday"
    elif re.search(r"greenhouse\.io/[^/]+/jobs/\d+", url):
        m = re.search(r"greenhouse\.io/([^/]+)/jobs/(\d+)", url)
        src, key = "greenhouse", f"{m.group(1)}-{m.group(2)}"
    elif "lever.co/" in url:
        src = "lever"
    elif "smartrecruiters.com/" in url:
        src = "smartrecruiters"
    elif "oraclecloud.com/hcmUI" in url:
        src = "oracle"
    if src == "workday":
        m = re.match(r"https://(([^.]+)\.wd\d+\.myworkdayjobs\.com)/en-US/([^/]+)(/.+)", url)
        if m:
            host, tenant, site, path = m.groups()
            info = get_json(f"https://{host}/wday/cxs/{tenant}/{site}{path}").get("jobPostingInfo") or {}
            return clean(info.get("jobDescription")), {"posted": (info.get("startDate") or "")[:10] or None}
    if src == "greenhouse" and "-" in key:
        slug, jid = key.rsplit("-", 1)
        return clean(get_json(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs/{jid}").get("content")), {}
    if src == "lever":
        m = re.search(r"jobs\.(?:eu\.)?lever\.co/([^/]+)/([0-9a-f-]+)", url)
        if m:
            d = get_json(f"https://api.lever.co/v0/postings/{m.group(1)}/{m.group(2)}")
            parts = [d.get("descriptionPlain", ""), d.get("additionalPlain", "")] + [clean(x.get("content")) for x in d.get("lists", [])]
            return "\n".join(parts), {}
    if src == "smartrecruiters":
        m = re.search(r"smartrecruiters\.com/([^/]+)/(\d+)", url)
        if m:
            d = get_json(f"https://api.smartrecruiters.com/v1/companies/{m.group(1)}/postings/{m.group(2)}")
            secs = (d.get("jobAd") or {}).get("sections") or {}
            return "\n".join(clean(v.get("text")) for v in secs.values() if isinstance(v, dict)), {}
    if src == "oracle":
        m = re.match(r"https://([^/]+)/hcmUI/CandidateExperience/[a-z]+/sites/([^/]+)/job/(\d+)", url)
        if m:
            host, site, jid = m.groups()
            d = get_json(f"https://{host}/hcmRestApi/resources/latest/recruitingCEJobRequisitionDetails"
                         f"?expand=all&onlyData=true&finder=ById;Id=%22{jid}%22,siteNumber={site}")["items"][0]
            return "\n".join(clean(d.get(k)) for k in ("ExternalDescriptionStr", "ExternalResponsibilitiesStr",
                                                       "ExternalQualificationsStr", "ShortDescriptionStr")), {}
    if src == "goldman":
        return "", {}  # descriptions already come with the list (see sources.goldman)
    # Generic: the job page itself (Oleeo, Teamtailor, Recruitee, Pinpoint, iCIMS, Talentsoft...)
    page = get_text(url)
    page = re.sub(r"<(script|style|noscript|svg|head|nav|footer|header)\b.*?</\1>", " ", page, flags=re.S | I)
    text = clean(page)
    return (text if len(text) > 400 else ""), {}


# ----------------------------------------------------------------- extraction
def _mon(word):
    w = re.sub(r"[^a-zéûô]", "", word.lower())
    return MONTHS.get(w[:9]) or MONTHS.get(w[:4]) or MONTHS.get(w[:3])


def _month_year(text):
    """All (year, month) mentioned like 'January 2027', 'janv. 2027', 'Q1 2027', 'Jan-June 2027'."""
    out = []
    for m in re.finditer(MONTH_RX + r"\.?\s*(?:-|–|to|à|au|until)\s*" + MONTH_RX + r"\.?\s*(20\d\d)", text, I):
        a = _mon(m.group(1))
        if a:
            out.append((int(m.group(3)), a))
    for m in re.finditer(MONTH_RX + r"\.?\s*(?:\d{1,2}(?:st|nd|rd|th)?,?\s*)?(20\d\d)", text, I):
        mon = MONTHS.get(re.sub(r"[^a-zéûô]", "", m.group(1).lower())[:9]) or MONTHS.get(m.group(1).lower()[:3])
        if mon:
            out.append((int(m.group(2)), mon))
    for m in re.finditer(r"\b(q[1-4]|s[12]|h[12])[\s-]*(20\d\d|\d\d)\b", text, I):
        y = int(m.group(2)) if len(m.group(2)) == 4 else 2000 + int(m.group(2))
        out.append((y, QUARTERS[m.group(1).lower()]))
    return out


def analyze(text, title=""):
    """Compact facts used for the summary and the eligibility check."""
    t = f"{title}\n{text}"
    low = t.lower()
    d = {}

    # Graduation years required ("graduating in 2028", "class of 2029", "between December 2027 and July 2028")
    grad = set()
    for m in re.finditer(r"(graduat\w*|class of|dipl[ôo]m\w*|fin d.[ée]tudes|expected to complete)[^.\n]{0,90}", t, I):
        span = m.group(0)
        years = [int(y) for y in re.findall(r"20(2[5-9]|3[0-2])", span)]
        years = [2000 + y for y in years]
        if len(years) >= 2 and re.search(r"between|from|to|and|-|–|et|entre", span, I):
            grad.update(range(min(years), max(years) + 1))
        else:
            grad.update(years)
    if grad:
        d["grad_years"] = sorted(grad)

    # Year of study
    years_of_study = []
    for label, rx in (("1re année", r"first[- ]year|1st[- ]year|premi[eè]re ann[ée]e"),
                      ("année pénultième", r"penultimate|pre-?final"),
                      ("dernière année", r"final[- ]year|last year of (your )?stud|derni[eè]re ann[ée]e"),
                      ("césure / gap year", r"gap year|c[ée]sure|year out|leave of absence|ann[ée]e de rupture")):
        if re.search(rx, low):
            years_of_study.append(label)
    if years_of_study:
        d["study"] = years_of_study
    if re.search(r"convention de stage|internship agreement", low):
        d["convention"] = True

    # Dates: start and duration
    starts, spans = [], []
    for m in re.finditer(r"(start\w*|begin\w*|beginn\w*|commenc\w*|d[ée]but\w*|d[ée]marr\w*|from|à partir d[eu']|à compter d[eu']|dès|\bab\b|prise de (poste|fonction))"
                         r"[^.\n]{0,70}", t, I):
        spans.append(m.group(0))
        starts += _month_year(m.group(0))
    starts += _month_year(title)
    for m in re.finditer(r"(internship|stage|praktikum|pr[áa]cticas)\s+(for|pour|en|in|f[üu]r|para)\s+[^.\n]{0,25}", t, I):
        starts += _month_year(m.group(0))  # "end-of-study internship for January 2027"
    if not starts and re.search(r"summer intern|summer program|summer 2027|stage d.[ée]t[ée]", t, I):
        ys = sorted(set(re.findall(r"\b(202[7-9])\b", f"{title} {t[:3000]}")))
        if ys:
            starts.append((int(ys[0]), 6))  # "2027 Intern" + "join us for a summer internship"
    if not starts:  # "à partir de Mars", "Starte ab Februar": no year -> the next such month to come
        today = date.today()
        for sp in spans:
            for mm in re.finditer(MONTH_RX, sp, I):
                w = mm.group(0)
                if w.lower() == "may" or not _mon(w):  # "may" is usually the English verb
                    continue
                mon = _mon(w)
                starts.append((today.year if mon >= today.month else today.year + 1, mon))
                break
    # A start window: "between January and September 2027", "from January through September", "Jan - March 2027"
    for m in re.finditer(r"(?:between|from|entre|de|du|zwischen)?\s*" + MONTH_RX + r"\.?\s*(?:-|–|to|and|through|until|et|à|au|und|bis)\s*"
                         + MONTH_RX + r"\.?\s*(20\d\d)?", t, I):
        a, b = _mon(m.group(1)), _mon(m.group(2))
        if not (a and b) or a == b or m.group(1).lower() == "may" or m.group(2).lower() == "may" and not m.group(3):
            continue
        near = t[max(0, m.start() - 80):m.start()].lower()
        if not re.search(r"start|commenc|d[ée]but|d[ée]marr|beginn|dates?|available|disponib", near):
            continue
        y = int(m.group(3)) if m.group(3) else date.today().year + (1 if b < date.today().month else 0)
        ya = y if a <= b else y - 1
        d["start_window"] = [f"{ya}-{a:02d}", f"{y}-{b:02d}"]
        break
    if re.search(r"(throughout|all (year|through the year)|across) the year|tout au long de l.ann[ée]e|start date:? flexible|flexible start"
                 r"|d[ée]but flexible|date de d[ée]but flexible|rolling start|dates from january through", low):
        d["start_flexible"] = True
    # "Date prévue de prise de fonction : 05/01/2027", "Start date 2027-01-05" (the value is often on the next line)
    for m in re.finditer(r"(prise de fonction|start(ing)? date|date de d[ée]but|date d.entr[ée]e|date de d[ée]marrage|date de prise de poste)"
                         r"\W{0,12}(?:(\d{1,2})[/.](\d{1,2})[/.](20\d\d)|(20\d\d)-(\d\d)-\d\d)", t, I):
        if m.group(6):
            y, mth = int(m.group(6)), int(m.group(7))
        else:
            a, b, y = int(m.group(3)), int(m.group(4)), int(m.group(5))
            mth = a if b > 12 else b  # day/month (French order) unless impossible
        if 1 <= mth <= 12:
            starts.append((y, mth))
    if not starts:  # "2027 4-Month Off-Cycle Internship (February, Munich)"
        ys, ms = set(re.findall(r"\b(20\d\d)\b", title)), re.findall(MONTH_RX, title, I)
        if len(ys) == 1 and ms and _mon(ms[0]):
            starts.append((int(ys.pop()), _mon(ms[0])))
    if starts:
        y, mth = min(starts)
        d["start"] = f"{y}-{mth:02d}"
    if re.search(r"starting (now|asap|immediately)|d[èe]s que possible|asap|as soon as possible|ab sofort|zum n[äa]chstm[öo]glichen"
                 r"|incorporaci[óo]n inmediata|inmediata|immediate start|start immediately|d[ée]marrage imm[ée]diat", low):
        d["start_asap"] = True
    durs = [m for m in re.finditer(r"(\d{1,2})(?:\s*(?:to|à|-|–)\s*(\d{1,2}))?[\s-]*(month|mois|week|semaine)s?", low)
            if int(m.group(2) or m.group(1)) >= (2 if m.group(3) in ("month", "mois") else 3)]  # "1 mois" is rarely the duration
    title_dur = re.search(r"(\d{1,2})[\s-]*(month|mois)", (title or "").lower())
    dur = title_dur and re.search(r"(\d{1,2})(?:\s*(?:to|à|-|–)\s*(\d{1,2}))?[\s-]*(month|mois)s?", (title or "").lower()) or (durs[0] if durs else None)
    if dur:
        n = int(dur.group(2) or dur.group(1))
        unit = "mois" if dur.group(3) in ("month", "mois") else "sem."
        if (unit == "mois" and n <= 24) or (unit == "sem." and n <= 52):
            d["duration"] = f"{dur.group(1)}{'–' + dur.group(2) if dur.group(2) else ''} {unit}"

    # Languages required (only when the text says it's required / fluent)
    req = set()
    bonus = re.compile(r"plus\b|advantage|bonus|desirable|preferred|nice to have|appr[ée]ci|atout|souhait|helpful|beneficial|optional")
    for m in re.finditer(r"(fluen\w*|native|proficien\w*|business[- ]level|courant|ma[iî]trise|bilingu\w*|excellent|strong)[^.\n]{0,40}", low):
        for k, v in LANGS.items():
            lm = re.search(r"\b" + k + r"\b", m.group(0))
            if lm and not bonus.search(low[m.start() + lm.end(): m.start() + lm.end() + 35]):
                req.add(v)
    for k, v in LANGS.items():
        if re.search(r"\b" + k + r"\b[^.\n]{0,25}(required|mandatory|essential|is a must|obligatoire|exig)", low):
            req.add(v)
    req -= {"anglais", "français"}
    if req:
        d["languages"] = sorted(req)

    # Documents & tests
    docs = []
    if re.search(r"\bcv\b|r[ée]sum[ée]", low):
        docs.append("CV")
    if re.search(r"cover letter|lettre de motivation|motivation letter|covering letter", low):
        docs.append("Lettre de motivation")
    if re.search(r"transcript|relev[ée]s? de notes|academic record|grades", low):
        docs.append("Relevés de notes")
    if re.search(r"motivation(al)? questions?|application questions|questions de motivation|short answer", low):
        docs.append("Questions")
    if docs:
        d["documents"] = docs
    tests = [name for name, rx in TESTS if re.search(rx, low)]
    if tests:
        d["tests"] = tests[:4]

    # Work authorisation
    if re.search(r"(not|unable to|cannot|won.t|will not|do not|does not)\s+(be able to\s+)?(provide|offer|sponsor)\w*\s+(visa|sponsorship|work)|no (visa )?sponsorship"
                 r"|without (the need for )?(visa )?sponsorship|must (already )?(have|hold) (the )?(right|authori[sz]ation) to work", low):
        d["no_sponsorship"] = True
    elif re.search(r"right to work|work authori[sz]ation|eligible to work|work permit|permis de travail", low):
        d["work_auth_mentioned"] = True

    # Pay ("Gratification : 1 400 € brut / mois", "£2,000 per month", "$45/hour")
    num = r"\d{1,2}(?:[\s  .,]?\d{3})|\d{3,4}"
    cur = r"(?:€|euros?\b|eur\b|£|gbp\b|chf\b|\$)"
    per = r"\s*(?:bruts?|gross|net)?\s*(?:/|par|per|a|an?|each)\s*(mois|month|hour|heure|h\b)"
    pm = (re.search(rf"({num})(?:\s*(?:-|–|à|to)\s*({num}))?\s*{cur}{per}", t, I)
          or re.search(rf"{cur}\s?({num})(?:\s*(?:-|–|to)\s*{cur}?\s?({num}))?{per}", t, I))
    if pm:
        d["pay"] = re.sub(r"\s+", " ", pm.group(0)).strip()[:60]
    elif re.search(r"gratification (l[ée]gale|minimale|selon (la )?(l[ée]gislation|grille l[ée]gale))", low):
        d["pay"] = "Gratification légale minimale"

    # Remote work
    rm = re.search(r"(\d)\s*(?:(?:à|-|to|ou|or)\s*(\d)\s*)?jours?\s*(?:de\s*|par semaine de\s*)?(?:t[ée]l[ée]travail|remote|à distance)", low) \
        or re.search(r"(\d)\s*(?:(?:-|to|or)\s*(\d)\s*)?days?\s*(?:per week\s*|a week\s*)?(?:of\s*)?(?:remote|from home|wfh|work from home)", low)
    om = re.search(r"(\d)\s*(?:(?:-|to|à)\s*(\d)\s*)?(?:days?|jours?)\s*(?:per week\s*|par semaine\s*|a week\s*)?(?:in|at|au|sur)\s*(?:the\s*)?(?:office|bureau|site)", low)
    if re.search(r"full[- ]?remote|fully remote|100\s?% (remote|t[ée]l[ée]travail)|t[ée]l[ée]travail (complet|total|int[ée]gral)", low):
        d["remote"] = "Full remote"
    elif rm:
        d["remote"] = f"{rm.group(1)}{'–' + rm.group(2) if rm.group(2) else ''} jour{'s' if (rm.group(2) or rm.group(1)) != '1' else ''} de télétravail / semaine"
    elif om:
        d["remote"] = f"Hybride : {om.group(1)}{'–' + om.group(2) if om.group(2) else ''} jours au bureau / semaine"
    elif re.search(r"\bhybrid|\bhybride|flexible (remote|work)|t[ée]l[ée]travail (partiel|possible|flexible|occasionnel)|remote[- ]friendly", low):
        d["remote"] = "Hybride (rythme non précisé)"
    elif re.search(r"on[- ]?site|sur site|en pr[ée]sentiel|100\s?% pr[ée]sentiel|in[- ]office five days", low):
        d["remote"] = "Sur site"

    # Rolling basis
    if re.search(r"rolling basis|au fil de l.eau|first come", low):
        d["rolling"] = True

    # Team (title first, then description)
    team = team_of(title) or team_of(text[:3000])
    if team:
        d["team"] = team

    # Deadline written in the text ("apply by 15 November 2026", "closing date: 30/11/2026")
    dl = deadline_of(t)
    if dl:
        d["deadline"] = dl

    # Country from a "Location:" line or the first cities mentioned
    loc = re.search(r"(?:location|lieu|localisation|based in|bas[ée] [àa])\s*:?\s*([^\n.;]{3,60})", t, I)
    if loc:
        from .classify import country
        c = country(loc.group(1))
        if c and c != "Plusieurs pays":
            d["country"] = c
    return d


from .classify import FAMILIES as TEAMS  # noqa: E402  (business families: Sales & BizDev, Strategy & BizOps...)
TARGET_TEAMS = set()  # no "upgrade" from the description: the title decides whether an offer is a business role


def team_of(text):
    for name, rx in TEAMS:
        if rx.search(text or ""):
            return name
    return ""


def deadline_of(text):
    for m in re.finditer(r"(apply by|applications? (close|deadline)|closing date|deadline( for applications)?|date limite|cl[ôo]ture des candidatures"
                         r"|candidatures? jusqu.au|submit (your application )?by|no later than)[^.\n]{0,60}", text, I):
        span = m.group(0)
        ds = _month_year_day(span)
        if ds:
            return ds
    return None


def _month_year_day(text):
    m = re.search(r"(\d{1,2})(?:st|nd|rd|th|er)?\s+" + MONTH_RX + r"\.?,?\s+(20\d\d)", text, I)
    if m:
        mon = _mon(m.group(2))
        if mon:
            return f"{m.group(3)}-{mon:02d}-{int(m.group(1)):02d}"
    m = re.search(MONTH_RX + r"\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(20\d\d)", text, I)
    if m:
        mon = _mon(m.group(1))
        if mon:
            return f"{m.group(3)}-{mon:02d}-{int(m.group(2)):02d}"
    m = re.search(r"\b(\d{1,2})[/.](\d{1,2})[/.](20\d\d)\b", text)
    if m and 1 <= int(m.group(2)) <= 12:
        return f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}"
    return None


CLOSED_RX = re.compile(r"no longer (accepting|available|open)|this (job|position|role|posting) (has been|is) (closed|filled|expired)"
                       r"|job (is )?(not found|no longer)|position (has been )?filled|n.est plus (disponible|en ligne)|offre (expir|clôtur|pourvue)"
                       r"|applications? (are |is )?(now )?closed|page not found|cette offre n.existe plus", I)


def is_closed(job):
    """Open the posting itself: True if gone (404/410) or the page says it's closed, False if still open, None if unsure."""
    from urllib.error import HTTPError
    url = job.get("url", "")
    try:
        if job.get("source") == "workday":
            m = re.match(r"https://(([^.]+)\.wd\d+\.myworkdayjobs\.com)/en-US/([^/]+)(/.+)", url)
            if m:
                host, tenant, site, path = m.groups()
                get_json(f"https://{host}/wday/cxs/{tenant}/{site}{path}")
                return False
        page = get_text(url)
        return bool(CLOSED_RX.search(clean(page)[:20000]))
    except HTTPError as e:
        return True if e.code in (404, 410) else None
    except Exception:
        return None


# ----------------------------------------------------------------- eligibility
def evaluate(job, profile):
    """{"status": "eligible" | "check" | "no", "reasons": [...], "flags": [...], "checks": [{label, status, detail}]}
    checks = one line per criterion, shown on the offer page (ok / no / ? )."""
    d = job.get("details") or analyze("", job.get("title", ""))
    grad = profile.get("graduation_year", 2029)
    is_spring = job.get("cycle") == "Spring / Insight"
    checks, early = [], False

    def add(label, status, detail):
        checks.append({"label": label, "status": status, "detail": detail})

    # 1. Graduation year
    y = re.search(r"\b(202[6-9])\b", job.get("title", ""))
    if d.get("grad_years"):
        ys = d["grad_years"]
        rng = f"{ys[0]}" + (f"–{ys[-1]}" if len(ys) > 1 else "")
        add("Année de diplôme", "ok" if grad in ys else "no",
            f"L'offre vise les diplômés {rng} ; tu es diplômé en {grad}.")
    elif y and job.get("cycle") == "Summer":
        yy = int(y.group(1))
        add("Année de diplôme", "ok" if yy + 1 == grad else "check",
            f"Les summers {yy} visent en général les diplômés {yy + 1} (non précisé dans l'offre).")
    elif y and is_spring:
        yy = int(y.group(1))
        add("Année de diplôme", "ok" if yy + 2 == grad else "check",
            f"Les springs {yy} visent en général les diplômés {yy + 2} (non précisé dans l'offre).")
    else:
        add("Année de diplôme", "check", "Non précisée dans l'offre.")

    # 2. Dates vs gap year
    avail_from, avail_to = profile.get("available_from", "2027-06"), profile.get("available_to", "2028-08")
    window = f"{_fmt_month(avail_from)} – {_fmt_month(avail_to)}"
    if is_spring:
        add("Dates", "ok", "Programme court (spring / insight) : compatible avec ton M1.")
    elif y and job.get("cycle") == "Summer":
        summer = f"{y.group(1)}-06"
        add("Dates", "ok" if avail_from <= summer <= avail_to else "no",
            f"Summer {y.group(1)} (juin – août) : " + ("pendant ta césure." if avail_from <= summer <= avail_to else f"hors de ta césure ({window})."))
    elif d.get("start_window"):
        a, b = d["start_window"]
        ok = b >= avail_from and a <= avail_to
        add("Dates", "ok" if ok else "no", f"Début possible entre {_fmt_month(a)} et {_fmt_month(b)} : "
            + ("compatible avec ta césure." if ok else f"hors de ta césure ({window})."))
    elif d.get("start_flexible"):
        add("Dates", "ok", "Dates de début flexibles tout au long de l'année : propose ta date (" + _fmt_month(avail_from) + ").")
    elif d.get("start_asap"):
        add("Dates", "no", f"Démarrage immédiat : avant ta césure ({_fmt_month(avail_from)}).")
    elif d.get("start"):
        st = d["start"]
        if st < avail_from:
            add("Dates", "no", f"Commence en {_fmt_month(st)}, avant ta césure ({window}).")
        elif st > avail_to:
            add("Dates", "no", f"Commence en {_fmt_month(st)}, après ta césure.")
        else:
            add("Dates", "ok", f"Début {_fmt_month(st)}{' · ' + d['duration'] if d.get('duration') else ''} : pendant ta césure.")
    else:
        dur = f" Durée : {d['duration']}." if d.get("duration") else ""
        pub = (job.get("posted") or job.get("published") or (job.get("first_seen") or "")[:10] or "")[:7]
        gap = (int(avail_from[:4]) * 12 + int(avail_from[5:7])) - (int(pub[:4]) * 12 + int(pub[5:7])) if len(pub) == 7 else 0
        named_year = re.search(r"\b20(2[7-9])\b", job.get("title", ""))  # "Intern (2027)": a programme recruited well ahead
        if gap > 4 and not named_year:  # no date written; such internships usually start 1-3 months after being posted
            early = True
            add("Dates", "check", f"Aucune date écrite. Publiée en {_fmt_month(pub)} : ces stages démarrent en général 1 à 3 mois après, "
                                  f"donc probablement avant ta césure. Demande si un début en {_fmt_month(avail_from)} est possible.{dur}")
        else:
            add("Dates", "check", "Date de début non précisée." + dur)

    # 3. Languages
    spoken = {k for k, v in profile.get("languages", {}).items() if v in ("native", "fluent")}
    missing = [l for l in d.get("languages", []) if l not in spoken]
    if missing:
        add("Langues", "no", f"{', '.join(missing).capitalize()} exigé.")
    else:
        add("Langues", "ok", "Aucune langue exigée en dehors du français, de l'anglais ou de l'espagnol."
            if not d.get("languages") else f"{', '.join(d['languages']).capitalize()} : tu le parles.")

    # 4. Level of study
    study = d.get("study", [])
    if "1re année" in study and not d.get("grad_years") and not is_spring:
        add("Niveau d'études", "check", "Vise plutôt les étudiants de 1re année.")
    elif "dernière année" in study and "césure / gap year" not in study:
        add("Niveau d'études", "check", "Mentionne les étudiants en dernière année : ta césure peut convenir, à vérifier.")
    elif "césure / gap year" in study:
        add("Niveau d'études", "ok", "Ouvert aux étudiants en césure.")
    else:
        add("Niveau d'études", "ok", "Master / grande école : pas de restriction repérée.")

    # 5. Work authorisation
    flags = []
    if job.get("country", "") in VISA_COUNTRIES:
        flags.append("Visa à prévoir")
        add("Visa", "check" if d.get("no_sponsorship") else "ok",
            "L'offre précise qu'il n'y a pas de sponsoring de visa." if d.get("no_sponsorship")
            else f"{job['country']} : visa à prévoir (n'empêche pas de postuler).")
    else:
        add("Visa", "ok", "Pas de visa nécessaire.")

    by = {c["label"]: c["status"] for c in checks}
    if "no" in by.values():
        status = "no"
    elif by["Dates"] == "ok" and (by["Année de diplôme"] == "ok" or (by["Année de diplôme"] == "check" and not is_spring)):
        status = "eligible"  # internship during the gap year: in tech, the dates are what matter
    else:
        status = "check"
    want = {"no": "no", "check": "check", "eligible": "ok"}[status]
    reasons = [c["detail"] for c in checks if c["status"] == want][:2]
    out = {"status": status, "reasons": reasons, "flags": flags, "checks": checks}
    if early and status == "check":
        out["early"] = True  # "probablement trop tôt": folded on the site, not sent on Telegram
    return out


def _fmt_month(ym):
    y, m = ym.split("-")
    return ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."][int(m) - 1] + " " + y


SECTIONS = [
    ("missions", r"responsibilit|what you.ll do|your role|the role|key tasks|missions?|vos missions|day.to.day|you will\b"),
    ("profil", r"requirements|qualifications|profile|what we.re looking for|about you|who you are|profil|comp[ée]tences|skills|you have|ideal candidate|eligibility"),
    ("process", r"recruitment process|application process|how to apply|selection process|processus|interview|assessment|next steps|déroulement"),
]


def sections_of(text):
    """Extractive summary: bullet lines found under 'missions', 'profil' and 'process' headings."""
    lines = [re.sub(r"\s+", " ", l).strip(" -•·*–\t") for l in text.split("\n")]
    lines = [l for l in lines if 3 <= len(l) <= 400]
    out, cur = {k: [] for k, _ in SECTIONS}, None
    for l in lines:
        head = next((k for k, rx in SECTIONS if len(l) < 70 and re.search(rx, l, I)), None)
        if head:
            cur = head
            continue
        if re.search(r"^(postuler|apply( now)?|sauvegarder|save|share|partager|r[ée]f[ée]rence\b|plus d.offres|similar jobs|offres similaires"
                     r"|about us|à propos|qui sommes-nous|our commitment|equal opportunit|date de publication)", l, I):
            cur = None  # end of the useful part of the page
            continue
        noise = (l.endswith(":") or l.endswith("?") or re.search(r"if blank|not specified|^(yes|no|n/a)$|posting end date|clearance required"
                 r"|sponsorship\?|^\W*$", l, I) or (len(l.split()) < 4 and not re.search(r"\d", l)))
        if cur and not noise and 8 <= len(l) <= 300 and len(out[cur]) < 7:
            out[cur].append(l)
    return {k: v for k, v in out.items() if v}


def store_text(job, text, folder):
    """docs/offers/<id>.json: cleaned description + extractive summary, read by the offer page."""
    import os
    os.makedirs(folder, exist_ok=True)
    body = re.sub(r"\n{3,}", "\n\n", text).strip()[:15000]
    with open(os.path.join(folder, f"{job['id']}.json"), "w", encoding="utf-8") as f:
        json.dump({"id": job["id"], "text": body, "sections": sections_of(body)}, f, ensure_ascii=False)
    job["text_saved"] = True


def fill_details(jobs, budget=150, folder=None):
    """Fetch descriptions for target offers that don't have details yet (once per offer)."""
    from .classify import NON_TARGET
    todo = [j for j in jobs.values() if not j.get("closed") and (
                ("details" not in j and not j.get("details_tried")
                 and (j["level"] == "A" or (j["level"] == "B" and not NON_TARGET.search(j["title"]) and not team_of(j["title"]))))
                or (folder and j["level"] == "A" and "details" in j and not j.get("text_saved") and not j.get("text_tried")))]
    todo.sort(key=lambda j: (j.get("seed", False), j["level"], j.get("first_seen", "")), reverse=False)
    todo.sort(key=lambda j: (bool(j.get("seed")), j["level"]))  # new offers first, then target ones
    todo = todo[:budget]
    if not todo:
        return 0

    def one(j):
        try:
            return j, fetch_description(j)
        except Exception:
            return j, ("", {})

    done = 0
    with cf.ThreadPoolExecutor(10) as ex:
        for j, (text, extra) in ex.map(one, todo):
            j["details_tried"] = True
            if "details" in j:
                j["text_tried"] = True
            if extra.get("posted") and not j.get("posted"):
                j["posted"] = extra["posted"]
            if text:
                j["details"] = analyze(text, j["title"])
                if folder:
                    store_text(j, text, folder)
                done += 1
    print(f"  Descriptions lues : {done}/{len(todo)} offres ciblées.")
    return done
