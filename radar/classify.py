"""Decide whether a posting is an internship, whether it is a business role in tech
(sales, bizops, strategy, product, project, marketing, finance...), and tag cycle + region.

Levels:
  "A" = business internship in Europe -> Telegram notification + Start-ups / Big Tech tabs
  "B" = other internship (engineering, design, legal, outside Europe...) -> "Toutes les offres" only
  None = not an internship -> ignored
"""
import re

I = re.I

INTERNSHIP = re.compile(
    r"\bintern(ship)?s?\b|(?<!early )(?<!early-)(?<!late )(?<!growth )(?<!later )\bstages?\b|stagiaire"
    r"|summer (analyst|associate|intern|program|programme|placement)|off[- ]?cycle|\bseasonal\b|\bplacement\b"
    r"|working student|werkstudent|praktik|c[ée]sure|gap year|vacation scheme"
    r"|\bvie\b|v\.i\.e|volontariat international|\btrainee\b|\bstudent (program|position|job)", I)

EXCLUDED_TYPE = re.compile(
    r"alternan(ce|t)|apprenti|apprentice|work[- ]study|contrat pro|high school|lyc[ée]e|\bph\.?d\b|doctora|cifre|th[eè]se"
    r"|\bmba\b|^\s*closed\b|\bclosed:|full[- ]time|\bnew grad\b|graduate program(me)?\b", I)

# Business job families (first match wins). These names show on the site as "métier".
FAMILIES = [
    ("People & RH", r"human resources|\bhr\b|ressources humaines|recrut|recruit|talent acquisition|people (ops|operations|partner|intern|team)"
                    r"|\brh\b|people & culture|employer brand"),
    ("Strategy & BizOps", r"strat[ée]g|business operations|\bbiz ?ops\b|strategy (&|and) operations|chief of staff|bras droit|office of the ceo"
                          r"|ceo office|corporate development|corp ?dev|business analyst|revenue operations|\brev ?ops\b|sales operations"
                          r"|\bsales ops\b|pricing|expansion|launch|internal consult|transformation|operations analyst|bizdev ops|deal desk"),
    ("Product & Projet", r"product (manager|owner|operations|ops|analyst|management|lead)|\bpm intern\b|chef de produit|program manag"
                         r"|programme manag|project manag|chef(fe)? de projet|\btpm\b|\bpmo\b|product intern|assistant chef de projet"),
    ("Sales & BizDev", r"\bsales\b|business develop|biz ?dev|account (executive|manager|management)|\bsdr\b|\bbdr\b|commercial|key account"
                       r"|partnerships?|partenariat|alliances|channel|inside sales|pre-?sales|go[- ]to[- ]market|\bgtm\b|d[ée]veloppement commercial"
                       r"|charg[ée].{0,4} d.affaires|ventes?\b|lead generation|account representative|sales representative"),
    ("Marketing & Growth", r"marketing|growth|acquisition|brand|\bcrm\b|\bseo\b|\bsea\b|content|communication|community|lifecycle"
                           r"|social media|r[ée]seaux sociaux|events?\b|[ée]v[ée]nementiel|influence|\bpr\b|relations presse|e-?commerce"),
    ("Finance", r"financ|fp&a|fp ?& ?a|contr[ôo]le de gestion|controlling|investor relations|treasury|tr[ée]sorerie|m ?& ?a\b"
                r"|accounting|comptab|audit|\btax\b|fiscal|consolidation|payroll|billing|credit risk|risk analyst|business control"),
    ("Customer & Ops", r"customer (success|experience|care|operations|onboarding)|\bcsm\b|onboarding|operations|op[ée]rations|supply chain"
                       r"|logisti|category manag|vendor manag|merchandis|purchasing|procurement|achats|retail|account management|support ops"
                       r"|fraud|kyc|compliance|qualit[ée]|process improvement|continuous improvement|\blean\b|vendor"),
    ("Data & Analytics", r"data analy|business intelligence|\bbi\b|analytics|insights? analyst|data &|analyste"),
]
FAMILIES = [(n, re.compile(rx, I)) for n, rx in FAMILIES]
# People & RH is kept on the site but not notified as a target
TARGET_FAMILIES = {"Strategy & BizOps", "Product & Projet", "Sales & BizDev", "Marketing & Growth", "Finance", "Customer & Ops",
                   "Data & Analytics"}

# Clearly not a business role (engineering, design, research, legal...)
NON_TARGET = re.compile(
    r"developer|d[ée]veloppeu[rs]|backend|back-end|frontend|front-end|full ?stack|engineer|ing[ée]nieur|\bdevops\b|\bsre\b|software (development|engineering)|security analyst"
    r"|data scien|machine learning|\bml\b|deep learning|research (scientist|engineer|intern)|\bphd\b|scientist|\bqa\b|\btest(ing|eur)\b"
    r"|\bux\b|\bui\b|designer|design intern|\bgraphi|motion design|illustrat|\b3d\b|game (design|artist|programm)|animator|\bartist"
    r"|legal|juriste|juridique|avocat|lawyer|paralegal|mechanic|m[ée]canique|[ée]lectricien|electrical|firmware|embedded|technicien|technician"
    r"|warehouse|entrep[ôo]t|whs intern|chauffeur|driver|nurse|infirmi|m[ée]decin|pharmac|chemist|chimi|biolog|physicist", I)

STRONG_TARGET = re.compile(r"strat[ée]g|business operations|biz ?ops|chief of staff|business develop|product manag|program manag"
                           r"|project manag|corporate development|growth|partnerships?", I)

TECH = NON_TARGET  # kept for older imports

EVENT = re.compile(r"coffee chat|webinar|networking|info(rmation)? session|open (day|house)|workshop|meet (the|us)"
                   r"|happy hour|career fair|campus event|virtual event|spontaneous|candidature spontan", I)

SPRING = re.compile(r"spring (week|insights?|intern|internship|program|programme)|insight (day|days|week|program|programme)"
                    r"|discovery (day|week|program)", I)

CYCLES = [
    ("VIE", re.compile(r"\bvie\b|v\.i\.e|volontariat international", I)),
    ("Summer", re.compile(r"summer", I)),
    ("Stage 6 mois", re.compile(r"6[- ]?months?|six[- ]months?|6 mois|six mois|c[ée]sure|gap year|off[- ]?cycle|1[0-2] ?months?", I)),
]

REGIONS = [
    ("Paris / France", r"paris|france|lyon|nantes|lille|bordeaux|marseille|toulouse|nice|neuilly|courbevoie|la d[ée]fense|montrouge|montpellier"
                       r"|grenoble|rennes|strasbourg|issy|boulogne|levallois|clichy|saint-ouen|aubervilliers|orsay|caen|[îi]le-de-france|sophia|orl[ée]ans|centre-val|\bfra\b"),
    ("London / UK", r"london|londres|united kingdom|\buk\b|england|edinburgh|manchester|birmingham|glasgow|dublin|ireland|irlande|\bgbr\b|\birl\b"),
    ("Europe (autre)", r"frankfurt|francfort|munich|m[üu]nchen|berlin|germany|deutschland|madrid|barcelona|spain|espagne|milan|rome|italy"
                       r"|amsterdam|netherlands|brussels|bruxelles|belgium|luxembourg|stockholm|sweden|oslo|copenhagen|denmark|warsaw|poland"
                       r"|lisbon|lisboa|porto|portugal|vienna|austria|zurich|z[üu]rich|geneva|gen[eè]v|switzerland|suisse|prague|vilnius"
                       r"|tallinn|helsinki|athens|budapest|belgrade|bucharest|sofia|\b(deu|esp|ita|nld|lux|bel|swe|dnk|pol|prt|aut|che)\b"),
    ("New York / US", r"new york|nyc|united states|\busa\b|\bus\b|chicago|san francisco|boston|los angeles|seattle|austin|denver|miami"
                      r"|atlanta|washington|mountain view|menlo park|palo alto|san jose|sunnyvale|santa clara|redmond|bellevue|virginia|mclean|reston|texas|california|new jersey|illinois|colorado|florida|massachusetts|, (ny|ca|tx|wa|ma|il|co|va|nj|ga|fl)\b"),
    ("Asie / Autre", r"singapore|singapour|tokyo|japan|seoul|korea|hong kong|shanghai|beijing|china|bangalore|bengaluru|india|hyderabad|sydney"
                     r"|melbourne|australia|toronto|canada|vancouver|montr[ée]al|mexico|s[ãa]o paulo|brazil|dubai|tel aviv|israel|manila|jakarta"
                     r"|costa rica|bogot|buenos aires|nairobi|lagos|cairo|abidjan|hanoi|ho chi minh|kyiv|bangkok|kuala lumpur|taipei|cape town|apac\b"),
    ("Europe (autre)", r"emea|europe"),
]
REGIONS = [(name, re.compile(rx, I)) for name, rx in REGIONS]
EUROPE = {"Paris / France", "London / UK", "Europe (autre)", "Autre / NC"}


def family(title, extra=""):
    """Business family of a title ("Sales & BizDev"...) or "" for non-business roles."""
    t = title or ""
    if NON_TARGET.search(t) and not re.search(r"sales engineer|solutions? engineer|business engineer|ing[ée]nieur (commercial|d.affaires)", t, I):
        return ""
    for name, rx in FAMILIES:
        if rx.search(t):
            return name
    for name, rx in FAMILIES:
        if extra and rx.search(extra):
            return name
    return ""


def classify(title, category, location=""):
    """Return (level, cycle, region)."""
    t = title or ""
    if not INTERNSHIP.search(t) or EXCLUDED_TYPE.search(t):
        return None, None, None
    years = set(re.findall(r"20[2-3]\d", t))
    if years and max(years) < "2027":
        return None, None, None
    region = next((name for name, rx in REGIONS if rx.search(location or "")), None) \
        or next((name for name, rx in REGIONS if rx.search(t)), "Autre / NC")
    fam = family(t)
    level = "A" if fam in TARGET_FAMILIES else "B"
    if EVENT.search(t) and not SPRING.search(t):
        level = "B"
    if region not in EUROPE:  # US / Asia internships: visible in "Toutes les offres" only
        level = "B"
    cycle = next((name for name, rx in CYCLES if rx.search(t)), "Stage")
    return level, cycle, region


COUNTRIES = [
    ("France", r"paris|france|lyon|nantes|lille|bordeaux|marseille|toulouse|\bnice\b|neuilly|courbevoie|la d[ée]fense|puteaux|levallois|montrouge"
               r"|rennes|strasbourg|[îi]le-de-france|montpellier|grenoble|issy|boulogne|clichy|saint-ouen|aubervilliers|orsay|caen|sophia"),
    ("Royaume-Uni", r"london|londres|united kingdom|\buk\b|\bgb\b|england|scotland|edinburgh|manchester|birmingham|glasgow|leeds|bristol"),
    ("Irlande", r"dublin|ireland|irlande"),
    ("États-Unis", r"new york|\bnyc\b|united states|\busa\b|\bus\b|chicago|san francisco|boston|los angeles|houston|dallas|miami|atlanta"
                   r"|washington|palo alto|seattle|austin|denver|mountain view|menlo park|san jose|sunnyvale|santa clara|redmond|bellevue"
                   r"|, (ny|ca|tx|il|ma|nc|ga|fl|co|ct|nj|pa|de|va|wa|mn|mo|tn|oh|wi|az|ut)\b"),
    ("Suisse", r"gen[eè]v|geneva|zurich|z[üu]rich|lausanne|switzerland|suisse|\bzug\b|basel"),
    ("Allemagne", r"frankfurt|francfort|munich|m[üu]nchen|berlin|germany|deutschland|hamburg|d[üu]sseldorf|cologne|k[öo]ln|stuttgart|walldorf"),
    ("Luxembourg", r"luxembourg"),
    ("Belgique", r"brussels|bruxelles|belgium|belgique|antwerp"),
    ("Pays-Bas", r"amsterdam|netherlands|rotterdam|the hague|\bnl\b"),
    ("Espagne", r"madrid|barcelona|spain|espagne|valencia"),
    ("Italie", r"milan|milano|rome|roma|italy|italie"),
    ("Portugal", r"lisbon|lisboa|porto|portugal"),
    ("Suède", r"stockholm|sweden|su[èe]de"),
    ("Danemark", r"copenhagen|denmark"),
    ("Pologne", r"warsaw|krak[óo]w|poland|pologne"),
    ("Lituanie", r"vilnius|lithuania"),
    ("Autriche", r"vienna|wien|austria"),
    ("Singapour", r"singapore|singapour"),
    ("Japon", r"tokyo|japan|japon"),
    ("Inde", r"mumbai|bengaluru|bangalore|india|inde|hyderabad|pune|delhi|gurgaon|chennai"),
    ("Australie", r"sydney|melbourne|australia|australie"),
    ("Canada", r"toronto|montr[ée]al|vancouver|canada"),
    ("Émirats arabes unis", r"dubai|abu dhabi|\buae\b"),
    ("Brésil", r"s[ãa]o paulo|brazil|br[ée]sil"),
    ("Mexique", r"mexico|mexique"),
]
COUNTRIES = [(name, re.compile(rx, I)) for name, rx in COUNTRIES]


def country(location, title=""):
    """First country mentioned in the location (else in the title)."""
    for text in (location or "", title or ""):
        best = None
        for name, rx in COUNTRIES:
            m = rx.search(text)
            if m and (best is None or m.start() < best[1]):
                best = (name, m.start())
        if best:
            return best[0]
        if re.search(r"\d+ locations|multiple locations|various", text, I):
            return "Plusieurs pays"
        if re.search(r"remote|t[ée]l[ée]travail", text, I):
            return "Remote"
    return ""
