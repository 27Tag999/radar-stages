"""Where an offer goes on the site:
- domain: business family ("Sales & BizDev", "Strategy & BizOps"...) or "" for non-business roles
- section: "bigtech" (Big Tech / international unicorn, cible = 1), "startup" (French Tech start-up / scale-up), "autre"
"""
from .classify import TARGET_FAMILIES, family


def domain(job):
    """(family, "") — the second value is kept for compatibility with the old site."""
    fam = family(job.get("title", ""))
    if not fam and job.get("level") == "A":
        fam = (job.get("details") or {}).get("team", "")
    return fam, ""


def section(job, cibles):
    fam, _ = domain(job)
    if job.get("level") != "A" or fam not in TARGET_FAMILIES:
        return "autre"
    return "bigtech" if job.get("company") in cibles else "startup"
