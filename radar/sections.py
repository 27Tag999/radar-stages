"""Where an offer goes on the site:
- domain: "IB" (with a sub-team), "M&A", "PE" or "" (outside the 3 target businesses)
- section: "cible" (big firm of the target list), "petite" (other firm, same businesses), "autre"
"""
import re

from .classify import NON_TARGET

I = re.I
IB_SUB = [  # sub-filters of the Investment Banking tab
    ("LevFin", re.compile(r"leveraged finance|lev ?fin|acquisition finance|financement d.acquisition|leveraged loan", I)),
    ("Restructuring", re.compile(r"restructuring|liability management|special situations|distressed", I)),
    ("Private Debt", re.compile(r"private (credit|debt)|direct lending|dette priv|credit (fund|investing|opportunit)|debt advisory", I)),
    ("ECM / DCM", re.compile(r"equity capital markets|debt capital markets|\becm\b|\bdcm\b|capital markets origination", I)),
    ("Coverage / IBD", re.compile(r"investment banking|\bibd\b|\bgib\b|coverage|corporate finance|banque d.affaires|banque de financement", I)),
]
MA = re.compile(r"m ?& ?a\b|m&amp;a|mergers|acquisitions|fusions|strategic advisory|financial advisory|global advisory|\badvisory\b"
                r"|transaction services|due diligence|deals?\b|valuation|[ée]valuation|fairness opinion|corporate development", I)
PE = re.compile(r"private equity|buyout|\blbo\b|capital[- ]investissement|growth equity|venture capital|\bvc\b|secondar|co-?invest"
                r"|infrastructure (investment|fund|equity|team|investing)|investment team|investment professional|charg[ée].{0,3} d.investissement"
                r"|private markets|fund of funds|real estate (investment|private equity)", I)
TEAM_TO_DOMAIN = {"M&A / IBD": None, "ECM": "IB", "DCM": "IB", "Leveraged Finance": "IB", "Restructuring": "IB", "Debt Advisory": "IB",
                  "Private Credit": "IB", "Private Equity": "PE", "Infrastructure": "PE", "Transaction Services": "M&A", "Valuation": "M&A"}
PE_FIRMS = {"Private Equity", "Infra / Real Assets"}
BOUTIQUES = {"Boutique M&A", "M&A Mid-Market", "Transaction Services"}


def domain(job):
    """("IB" | "M&A" | "PE" | "", sub-team for IB)"""
    t = f'{job.get("title", "")}'
    team = (job.get("details") or {}).get("team", "")
    text = f"{t} {team}"
    explicit = MA.search(t) or PE.search(t) or any(rx.search(t) for _, rx in IB_SUB)
    if not explicit and (job.get("level") != "A" or NON_TARGET.search(t)):  # e.g. "Stage Family Office" at an M&A firm
        return "", ""
    for name, rx in IB_SUB[:-1]:  # specific IB teams first (LevFin, Restructuring, Private Debt, ECM/DCM)
        if rx.search(text):
            return "IB", name
    d = TEAM_TO_DOMAIN.get(team)
    if d == "IB":
        return "IB", "Coverage / IBD"
    if d:
        return d, ""
    if PE.search(t) or (job.get("category") in PE_FIRMS and not MA.search(t)):
        return "PE", ""
    if re.search(r"m ?& ?a\b|mergers|acquisitions|fusions|transaction services|due diligence|valuation|[ée]valuation", t, I):
        return "M&A", ""
    if IB_SUB[-1][1].search(t):  # the title says "Investment Banking": trust it over the firm's category
        return "IB", "Coverage / IBD"
    if job.get("category") in BOUTIQUES:
        return "M&A", ""
    if IB_SUB[-1][1].search(text) or team == "M&A / IBD":
        return "IB", "Coverage / IBD"
    if MA.search(t):
        return "M&A", ""
    return "", ""


def section(job, cibles):
    dom, _ = domain(job)
    if job.get("company") in cibles and (dom or job.get("cycle") == "Spring / Insight"):
        return "cible"
    if dom and job.get("company") not in cibles:
        return "petite"
    return "autre"
