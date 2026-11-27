"""
Vendora AI - offline CV analysis engine.

parse_cv(text, filename)            -> structured candidate profile
quality_score(profile)              -> general CV quality score (0-100) with breakdown
fit_score(profile, requirement)     -> role fit score (0-100) with breakdown
assess(text, filename, requirement) -> everything above plus summary, strengths, gaps, recommendation

Pure Python standard library; deterministic and explainable (every point is itemised).
"""
import re
from datetime import date

# ════════════════════════════════════════════════════════════════════════════
# Skills dictionary: canonical name -> aliases (lower-case). Canonical names match the
# tech-tag colours used in the frontend wherever possible.
# ════════════════════════════════════════════════════════════════════════════
SKILLS = {
    # Languages
    "Python": ["python"], "Java": ["java"], "JavaScript": ["javascript", "js", "es6", "ecmascript"],
    "TypeScript": ["typescript", "ts"], "Go": ["golang", "go"], "Rust": ["rust"], "C++": ["c++", "cpp"],
    "C#": ["c#", "csharp"], "C": ["c"], "Ruby": ["ruby"], "PHP": ["php"], "Kotlin": ["kotlin"],
    "Swift": ["swift"], "Scala": ["scala"], "R": ["r"], "SQL": ["sql"], "Bash": ["bash", "shell scripting", "shell"],
    "Dart": ["dart"], "Perl": ["perl"], "MATLAB": ["matlab"], "Objective-C": ["objective-c", "objective c"],
    # Frontend
    "React": ["react", "react.js", "reactjs"], "Next.js": ["next.js", "nextjs", "next js"],
    "Redux": ["redux", "redux toolkit"], "Vue.js": ["vue", "vue.js", "vuejs"], "Nuxt": ["nuxt", "nuxt.js"],
    "Angular": ["angular", "angularjs", "angular.js"], "Svelte": ["svelte"], "HTML": ["html", "html5"],
    "CSS": ["css", "css3"], "Sass": ["sass", "scss"], "Tailwind CSS": ["tailwind", "tailwind css", "tailwindcss"],
    "Bootstrap": ["bootstrap"], "jQuery": ["jquery"], "Webpack": ["webpack"], "Vite": ["vite"],
    # Backend
    "Node.js": ["node.js", "nodejs", "node"], "Express": ["express", "express.js", "expressjs"],
    "NestJS": ["nestjs", "nest.js"], "Django": ["django"], "Flask": ["flask"], "FastAPI": ["fastapi"],
    "Spring Boot": ["spring boot", "springboot", "spring"], ".NET": [".net", "dotnet", "asp.net", ".net core"],
    "Ruby on Rails": ["ruby on rails", "rails", "ror"], "Laravel": ["laravel"], "GraphQL": ["graphql"],
    "REST APIs": ["rest api", "rest apis", "restful", "rest"], "Microservices": ["microservices", "micro-services", "microservice"],
    "gRPC": ["grpc"], "WebSockets": ["websockets", "websocket", "socket.io"],
    # Databases
    "PostgreSQL": ["postgresql", "postgres"], "MySQL": ["mysql"], "SQL Server": ["sql server", "mssql", "ms sql"],
    "Oracle": ["oracle", "oracle db", "pl/sql"], "MongoDB": ["mongodb", "mongo"], "Redis": ["redis"],
    "Elasticsearch": ["elasticsearch", "elastic search", "elk"], "DynamoDB": ["dynamodb"], "Cassandra": ["cassandra"],
    "Firebase": ["firebase", "firestore"], "SQLite": ["sqlite"],
    # Cloud / DevOps
    "AWS": ["aws", "amazon web services", "ec2", "s3", "lambda", "cloudformation"], "Azure": ["azure", "microsoft azure"],
    "GCP": ["gcp", "google cloud", "google cloud platform", "bigquery"], "Docker": ["docker", "containers"],
    "Kubernetes": ["kubernetes", "k8s", "eks", "aks", "gke"], "Terraform": ["terraform"], "Ansible": ["ansible"],
    "Jenkins": ["jenkins"], "GitHub Actions": ["github actions"], "GitLab CI": ["gitlab ci", "gitlab-ci"],
    "CI/CD": ["ci/cd", "ci cd", "continuous integration", "continuous delivery", "continuous deployment"],
    "Linux": ["linux", "unix", "ubuntu"], "Prometheus": ["prometheus"], "Grafana": ["grafana"], "Helm": ["helm"],
    "Nginx": ["nginx"], "Heroku": ["heroku"], "Serverless": ["serverless"], "Git": ["git", "github", "gitlab", "bitbucket"],
    # Data / ML
    "Spark": ["spark", "apache spark", "pyspark"], "Hadoop": ["hadoop", "hdfs", "hive"], "Kafka": ["kafka", "apache kafka"],
    "Airflow": ["airflow", "apache airflow"], "dbt": ["dbt"], "Snowflake": ["snowflake"], "Databricks": ["databricks"],
    "Redshift": ["redshift"], "Tableau": ["tableau"], "Power BI": ["power bi", "powerbi"], "Excel": ["excel", "ms excel", "advanced excel"],
    "Pandas": ["pandas"], "NumPy": ["numpy"], "Scikit-learn": ["scikit-learn", "sklearn", "scikit learn"],
    "TensorFlow": ["tensorflow", "keras"], "PyTorch": ["pytorch", "torch"], "Machine Learning": ["machine learning", "ml"],
    "Deep Learning": ["deep learning"], "NLP": ["nlp", "natural language processing"], "Computer Vision": ["computer vision", "opencv"],
    "LLMs": ["llm", "llms", "large language models", "generative ai", "genai", "langchain", "openai"],
    "Data Analysis": ["data analysis", "data analytics"], "ETL": ["etl", "elt", "data pipelines", "data pipeline"],
    "Statistics": ["statistics", "statistical analysis"],
    # Mobile
    "React Native": ["react native", "react-native"], "Flutter": ["flutter"], "Android": ["android"], "iOS": ["ios"],
    # Testing
    "Jest": ["jest"], "Cypress": ["cypress"], "Selenium": ["selenium"], "JUnit": ["junit"], "PyTest": ["pytest"],
    "Playwright": ["playwright"], "Automation Testing": ["automation testing", "test automation"], "Manual Testing": ["manual testing"],
    # Design
    "Figma": ["figma"], "Adobe XD": ["adobe xd"], "Photoshop": ["photoshop"], "Illustrator": ["illustrator"],
    "Sketch": ["sketch"], "UI Design": ["ui design", "ui/ux", "ux/ui", "user interface design"], "UX Research": ["user research", "ux research", "usability testing"],
    "Wireframing": ["wireframing", "wireframes", "prototyping"],
    # Business / delivery
    "Agile": ["agile", "scrum", "kanban"], "Jira": ["jira"], "Project Management": ["project management"],
    "Business Analysis": ["business analysis", "requirements gathering"], "Stakeholder Management": ["stakeholder management"],
    "Salesforce": ["salesforce"], "SAP": ["sap"], "SEO": ["seo"], "Digital Marketing": ["digital marketing"],
    "Communication": ["communication skills"], "Leadership": ["team leadership", "people management"],
    # Security
    "Cybersecurity": ["cybersecurity", "cyber security", "information security"], "OAuth": ["oauth", "oauth2", "jwt"],
}

# Short / ambiguous aliases only count inside a skills section or a comma-separated list
AMBIGUOUS = {"go", "r", "c", "swift", "rust", "spark", "node", "rest", "spring", "sketch", "ml", "js", "ts",
             "shell", "containers", "oracle", "express", "excel", "git", "agile", "kanban", "lambda", "s3",
             "android", "ios", "sap", "elk", "hive", "torch", "rails", "ror", "dart", "scala", "perl", "helm"}

# Related skills earn partial credit (0.5) when an exact match is missing
RELATED = [
    {"React", "Next.js", "Redux", "React Native"}, {"Vue.js", "Nuxt"}, {"Angular", "TypeScript"},
    {"JavaScript", "TypeScript"}, {"Node.js", "Express", "NestJS"}, {"AWS", "Azure", "GCP"},
    {"Docker", "Kubernetes", "Helm"}, {"Jenkins", "GitHub Actions", "GitLab CI", "CI/CD"},
    {"PostgreSQL", "MySQL", "SQL Server", "Oracle", "SQL", "SQLite"}, {"MongoDB", "DynamoDB", "Cassandra", "Firebase"},
    {"Spark", "Hadoop", "Databricks"}, {"Snowflake", "Redshift", "GCP"}, {"TensorFlow", "PyTorch", "Deep Learning"},
    {"Machine Learning", "Scikit-learn", "Deep Learning"}, {"Tableau", "Power BI"}, {"Django", "Flask", "FastAPI"},
    {"Java", "Kotlin", "Spring Boot"}, {"React Native", "Flutter", "Android", "iOS"}, {"Figma", "Adobe XD", "Sketch"},
    {"Jest", "Cypress", "Playwright", "Selenium", "Automation Testing"}, {"Kafka", "Airflow", "ETL"},
    {"Terraform", "Ansible"}, {"Prometheus", "Grafana"}, {"C#", ".NET"}, {"Agile", "Jira", "Project Management"},
]

ALIAS_TO_SKILL = {}
_GENERIC = {"Communication", "Leadership", "Statistics", "Agile"}
for _canon, _aliases in SKILLS.items():
    for _a in _aliases + ([] if _canon in _GENERIC else [_canon.lower()]):
        ALIAS_TO_SKILL.setdefault(_a, _canon)

SECTION_PATTERNS = {
    "summary": r"(professional\s+)?summary|profile|about\s+me|objective|career\s+objective|professional\s+profile|overview",
    "experience": r"(work|professional|employment|relevant|career)?\s*(experience|history)|employment|work\s+history|career\s+history",
    "education": r"education(al)?(\s+(background|qualifications?|details))?|academic(s|\s+background|\s+qualifications?)?|qualifications?",
    "skills": r"(technical\s+|key\s+|core\s+|professional\s+)?(skills|competencies|expertise)(\s*(&|and)\s*\w+)?|technologies|tech\s+stack|tools(\s*(&|and)\s*technologies)?",
    "projects": r"(key\s+|personal\s+|academic\s+|major\s+|recent\s+)?projects?(\s+(details|experience|highlights|portfolio))?|portfolio|case\s+studies|work\s+samples|client\s+projects",
    "certifications": r"certifications?|certificates?|licen[sc]es(\s*(&|and)\s*certifications)?|courses",
    "achievements": r"achievements|awards|accomplishments|honou?rs",
    "languages": r"languages",
    "interests": r"interests|hobbies",
}
SECTION_RE = {k: re.compile(r"^\s*(?:" + v + r")\s*:?\s*$", re.I) for k, v in SECTION_PATTERNS.items()}
SECTION_INLINE_RE = {k: re.compile(r"^\s*(?:" + v + r")\s*:\s*(?P<rest>.+)$", re.I) for k, v in SECTION_PATTERNS.items()}

TITLE_WORDS = r"(engineer|developer|programmer|architect|manager|analyst|designer|consultant|lead|specialist|scientist|" \
              r"administrator|admin|intern|officer|director|head|tester|qa|devops|sre|recruiter|accountant|executive|" \
              r"coordinator|associate|product owner|scrum master|strategist|marketer|writer|technician|researcher|" \
              r"cto|ceo|cfo|vp|president|founder|freelancer|trainee|support)"
TITLE_RE = re.compile(r"\b" + TITLE_WORDS + r"s?\b", re.I)

MONTHS = {m: i + 1 for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}
MONTH_RE = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?"
DATE_RE = r"(?:" + MONTH_RE + r"\s*,?\s*(?:19|20)\d{2}|" + MONTH_RE + r"\s*['’]\s*\d{2}(?!\d)|\d{1,2}\s*[/.-]\s*(?:19|20)\d{2}|(?:19|20)\d{2}\s*[/.-]\s*\d{1,2}(?!\d)|(?:19|20)\d{2})"
END_RE = r"(?:" + DATE_RE + r"|present|current(?:ly)?|now|till\s+date|to\s+date|today|ongoing|date)"
RANGE_RE = re.compile(r"(" + DATE_RE + r")\s*(?:-|–|—|to|until|till|through|~)\s*(" + END_RE + r")", re.I)

KNOWN_REGIONS = {
    # countries
    "india", "usa", "us", "united states", "uk", "united kingdom", "england", "canada", "australia", "germany", "france",
    "spain", "italy", "netherlands", "ireland", "singapore", "uae", "united arab emirates", "japan", "china", "brazil",
    "mexico", "portugal", "poland", "sweden", "switzerland", "israel", "south africa", "new zealand", "philippines",
    "pakistan", "bangladesh", "sri lanka", "nepal", "vietnam", "indonesia", "malaysia", "egypt", "nigeria", "kenya",
    "saudi arabia", "qatar", "cambodia", "jordan", "colombia", "argentina", "romania", "ukraine", "austria", "belgium",
    "denmark", "norway", "finland", "turkey", "greece", "czech republic", "hungary", "thailand", "south korea", "korea",
    # US states (codes and names)
    "al", "ak", "az", "ar", "ca", "co", "ct", "de", "fl", "ga", "hi", "id", "il", "in", "ia", "ks", "ky", "la", "me", "md",
    "ma", "mi", "mn", "ms", "mo", "mt", "ne", "nv", "nh", "nj", "nm", "ny", "nc", "nd", "oh", "ok", "or", "pa", "ri", "sc",
    "sd", "tn", "tx", "ut", "vt", "va", "wa", "wv", "wi", "wy", "dc", "california", "texas", "new york", "washington",
    "florida", "massachusetts", "illinois", "georgia", "colorado", "virginia", "new jersey", "north carolina",
    # Indian states
    "gujarat", "maharashtra", "karnataka", "tamil nadu", "telangana", "kerala", "delhi", "west bengal", "rajasthan",
    "uttar pradesh", "punjab", "haryana", "madhya pradesh", "andhra pradesh", "odisha", "goa", "bihar",
    # Canadian provinces / misc
    "ontario", "quebec", "british columbia", "alberta", "ncr",
}
KNOWN_CITIES = {
    "ahmedabad", "vadodara", "surat", "rajkot", "mumbai", "pune", "bangalore", "bengaluru", "hyderabad", "chennai",
    "delhi", "new delhi", "noida", "gurgaon", "gurugram", "kolkata", "jaipur", "indore", "kochi", "chandigarh",
    "london", "manchester", "berlin", "munich", "paris", "amsterdam", "dublin", "madrid", "barcelona", "lisbon",
    "toronto", "vancouver", "montreal", "sydney", "melbourne", "singapore", "dubai", "abu dhabi", "tokyo", "seattle",
    "san francisco", "new york", "boston", "austin", "chicago", "denver", "los angeles", "atlanta", "dallas", "miami",
    "washington", "pittsburgh", "phnom penh", "amman", "bogota", "warsaw", "zurich", "stockholm", "remote",
}

STOP = set("""a an the and or of for to in on at by with from as is are be was were this that these those our your
their its we you they i he she it will would should can could may must role position job candidate team work
working years year experience experienced strong good excellent ability skills skill knowledge understanding using
use used including include etc plus minimum least looking need needs required requirement requirements preferred
responsibilities responsible develop development build building client clients senior junior mid level lead new
help across within based other more than about into over such per who what which while also all any""".split())

DEGREES = [
    ("PhD", r"\b(ph\.?\s?d|doctorate|doctor of philosophy)(?!\w)", 10),
    ("Master's", r"\b(master'?s?|m\.?\s?s\.?c?|m\.?\s?tech|m\.?\s?e\.|mba|mca|m\.?\s?com|m\.?\s?a\.|msc|ms)(?!\w)(?!\s*(office|excel|word))", 9),
    ("Bachelor's", r"\b(bachelor'?s?|b\.?\s?tech|b\.?\s?e\.|b\.?\s?sc|b\.?\s?s\.|bca|bba|b\.?\s?com|b\.?\s?a\.|bsc|btech|be)(?!\w)", 8),
    ("Diploma", r"\b(diploma|associate degree|associate'?s degree)(?!\w)", 5),
]

CERT_HINTS = re.compile(
    r"\b(certified|certification|certificate|pmp|prince2|csm|cspo|safe|itil|cka|ckad|ccna|ccnp|cissp|ceh|comptia|"
    r"aws certified|azure (fundamentals|administrator|developer|solutions)|az-\d{3}|google cloud certified|"
    r"professional (data|cloud) engineer|ocjp|oracle certified|scrum master|six sigma|cfa|cpa|acca)\b", re.I)

IMPACT_VERBS = re.compile(
    r"\b(increas|reduc|improv|grew|grow|boost|cut|sav|decreas|accelerat|optimi[sz]|deliver|launch|scal|generat|"
    r"achiev|exceed|led|lead|managed|mentor|automat|migrat|won|award)\w*", re.I)


def yrs(y):
    y = round(y or 0, 1)
    return f"{y:g} year" + ("" if y == 1 else "s")


def _norm(s):
    return re.sub(r"\s+", " ", (s or "").strip())


def _alias_regex(alias):
    return re.compile(r"(?<![\w+#.])" + re.escape(alias) + r"(?![\w+#]|\.\w)", re.I)


_ALIAS_RES = {a: _alias_regex(a) for a in ALIAS_TO_SKILL}


# ════════════════════════════════════════════════════════════════════════════
# Parsing
# ════════════════════════════════════════════════════════════════════════════
def split_sections(lines):
    """Return {section: [lines]} plus 'header' for lines before the first section."""
    sections = {"header": []}
    current = "header"
    for ln in lines:
        s = ln.strip()
        found = None
        if s and len(s) <= 45 and not re.search(r"[@|]|\d{3,}", s):
            for name, rx in SECTION_RE.items():
                if rx.match(s.strip("•-–:*# ").strip()):
                    found = name
                    break
        if found:
            current = found
            sections.setdefault(current, [])
            continue
        inline = None
        if s and len(s) < 300:
            for name, rx in SECTION_INLINE_RE.items():
                m = rx.match(s)
                if m and name in ("skills", "languages", "certifications", "interests", "summary"):
                    inline = (name, m.group("rest"))
                    break
        if inline:
            sections.setdefault(inline[0], []).append(inline[1])
            continue
        sections.setdefault(current, []).append(ln)
    return sections


def find_skills(text, skills_text):
    found = {}
    for alias, rx in _ALIAS_RES.items():
        canon = ALIAS_TO_SKILL[alias]
        if canon in found:
            continue
        if alias in AMBIGUOUS:
            hay = skills_text
            if not hay or not rx.search(hay):
                # also accept in comma/pipe separated lists anywhere ("Go, Python, Bash")
                hit = False
                for ln in text.split("\n"):
                    if ln.count(",") + ln.count("|") + ln.count("•") >= 2 and rx.search(ln) and len(ln) < 250:
                        if not re.search(r"\b(19|20)\d{2}\b", ln):
                            hit = True
                            break
                if not hit:
                    continue
            m = rx.search(hay) if hay and rx.search(hay) else None
            found[canon] = text.lower().count(alias) or 1
        else:
            hits = len(rx.findall(text))
            if hits:
                found[canon] = hits
    # The single-letter languages are too noisy unless explicitly listed in a skills section
    for weak in ("C", "R"):
        if weak in found and not (skills_text and _ALIAS_RES[weak.lower()].search(skills_text)):
            found.pop(weak)
    # Prefer listed order: skills section first, then by frequency
    order = []
    if skills_text:
        for alias, rx in _ALIAS_RES.items():
            m = rx.search(skills_text)
            if m and ALIAS_TO_SKILL[alias] in found:
                order.append((m.start(), ALIAS_TO_SKILL[alias]))
    order.sort()
    ranked = []
    for _, c in order:
        if c not in ranked:
            ranked.append(c)
    for c in sorted(found, key=lambda k: -found[k]):
        if c not in ranked:
            ranked.append(c)
    return ranked


def _month_index(token, is_end):
    t = token.lower().strip()
    today = date.today()
    if re.match(r"(present|current|now|till|to date|today|ongoing|date)", t):
        return today.year * 12 + today.month - 1
    m = re.match(MONTH_RE + r"\s*,?\s*((?:19|20)\d{2})", t, re.I)
    if m:
        mon = MONTHS.get(t[:3], 1)
        return int(m.group(1)) * 12 + mon - 1
    m = re.match(MONTH_RE + r"\s*['’]\s*(\d{2})(?!\d)", t, re.I)  # "Jun'19" style
    if m:
        yy = int(m.group(1))
        year = 2000 + yy if yy <= (today.year % 100) + 1 else 1900 + yy
        return year * 12 + MONTHS.get(t[:3], 1) - 1
    m = re.match(r"(\d{1,2})\s*[/.-]\s*((?:19|20)\d{2})", t)
    if m and 1 <= int(m.group(1)) <= 12:
        return int(m.group(2)) * 12 + int(m.group(1)) - 1
    m = re.match(r"((?:19|20)\d{2})\s*[/.-]\s*(\d{1,2})", t)
    if m and 1 <= int(m.group(2)) <= 12:
        return int(m.group(1)) * 12 + int(m.group(2)) - 1
    m = re.match(r"((?:19|20)\d{2})", t)
    if m:
        return int(m.group(1)) * 12 + 5  # mid-year for year-only dates
    return None


def experience_years(text, sections):
    """Total professional experience in years: explicit statement, else merged date ranges."""
    explicit = None
    # "Experience: 5 yrs", "Total Experience – 5 Years", "Experience (Total): 5+ Years", "Experience of 5 years",
    # "Overall experience 6 yrs", "Exp: 4 yrs" (any punctuation or short wording between the words and the number)
    for m in re.finditer(r"\bexp(?:erience)?\b[^\d\n]{0,25}?(?:of\s+|over\s+|around\s+|about\s+|approx\.?\s*|~\s*)?"
                         r"(\d{1,2}(?:\.\d)?)\s*\+?\s*(?:years?|yrs?)\b", text, re.I):
        v = float(m.group(1))
        if 0 < v < 45:
            explicit = max(explicit or 0, v)
    # "5 years of experience", "5+ years' experience", "5 years of hands-on experience"
    for m in re.finditer(r"(\d{1,2}(?:\.\d)?)\s*\+?\s*(?:years?|yrs?)['’]?(?:\s+of)?\s+(?:[\w-]+\s+){0,3}?(?:experience|exp\b)", text, re.I):
        v = float(m.group(1))
        if 0 < v < 45:
            explicit = max(explicit or 0, v)
    exp_lines = sections.get("experience") or []
    scope = "\n".join(exp_lines) if exp_lines else "\n".join(
        ln for ln in text.split("\n") if not re.search(r"(universit|college|school|institute|b\.?tech|bachelor|master|degree|graduat)", ln, re.I))
    spans = []
    for m in RANGE_RE.finditer(scope):
        a = _month_index(m.group(1), False)
        b = _month_index(m.group(2), True)
        if a is None or b is None or b < a:
            continue
        today = date.today()
        if b > today.year * 12 + today.month - 1:
            b = today.year * 12 + today.month - 1
        if b - a > 12 * 45:
            continue
        spans.append([a, max(b, a + 1)])
    spans.sort()
    merged = []
    for s in spans:
        if merged and s[0] <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], s[1])
        else:
            merged.append(s)
    computed = round(sum(b - a for a, b in merged) / 12.0, 1) if merged else None
    if explicit is not None:
        return explicit, "stated"
    if computed is not None:
        return computed, "calculated"
    return 0.0, "unknown"


NAME_STOP = {"and", "of", "the", "for", "with", "to", "at", "by", "from", "my", "resume", "curriculum", "vitae",
             "cv", "profile", "contact", "details", "page", "email", "phone", "mobile", "address", "summary",
             "objective", "skills", "experience", "education", "personal", "information", "about", "me", "hello",
             "hi", "i'm", "im", "am", "is", "portfolio", "linkedin", "github", "website", "references"}
HONORIFICS = r"(?:mr|mrs|ms|miss|mx|dr|er|engr|ca|cs|cma|adv|prof|sir|shri|smt|kum)\.?"
CREDENTIALS = r"(?:pmp|csm|cspo|acca|cfa|cpa|mba|phd|ph\.d|msc|bsc|be|btech|mtech|bcom|mcom|llb|llm|md|mbbs|cissp|safe|itil|six sigma)"
GENERIC_FILE_WORDS = {"resume", "cv", "final", "updated", "update", "new", "latest", "my", "document", "doc", "docx",
                      "pdf", "profile", "copy", "file", "scan", "scanned", "untitled", "image", "template", "canva",
                      "draft", "version", "naukri", "linkedin", "indeed", "monster", "job", "jobs", "application",
                      "apply", "curriculum", "vitae", "biodata", "bio", "data", "word", "style", "format", "sample",
                      "test", "candidate", "fresher", "experienced", "and", "of", "the", "for", "page", "pages"}
NON_NAME_EMAIL_WORDS = {"info", "contact", "mail", "email", "jobs", "job", "hr", "admin", "career", "careers", "work",
                        "official", "office", "dev", "tech", "analytics", "design", "designs", "studio", "hello",
                        "hi", "me", "resume", "cv", "apply", "team", "sales", "support", "india", "online", "pro"}


def _clean_name(s):
    s = re.sub(r"^\s*(hi|hello|hey)\s*[,!.]?\s*(i\s*['’]?\s*a?m|this is|my name is)\s+", "", s, flags=re.I)
    s = re.sub(r"^\s*(i\s*['’]?\s*a?m|my name is)\s+", "", s, flags=re.I)
    s = re.sub(r"\b(resume|curriculum vitae|cv|biodata|profile)\b\s*(of)?", "", s, flags=re.I)
    s = re.sub(r"[_]+", " ", s)
    s = _norm(s.strip(" -–|,:"))
    # honorific prefix ("Mr.", "CA", "Dr.") and credential suffix (", PMP", "(ACCA)", "MBA")
    s = re.sub(r"^" + HONORIFICS + r"\s+", "", s, flags=re.I)
    s = re.sub(r"\s*[,(]\s*(" + CREDENTIALS + r")(\s*[,/&]\s*" + CREDENTIALS + r")*\s*\)?\s*$", "", s, flags=re.I)
    s = re.sub(r"\s+(" + CREDENTIALS + r")\s*$", "", s, flags=re.I) if len(s.split()) > 2 else s
    s = s.strip(" -–|,:")
    if s.isupper() or s.islower():
        s = " ".join(w.capitalize() if not re.match(r"^[^\W\d_]\.$", w) else w.upper() for w in s.split())
    return s


ROLE_WORDS = {"senior", "junior", "sr", "jr", "backend", "frontend", "fullstack", "full", "stack", "software", "devops",
              "qa", "ux", "ui", "technical", "principal", "associate", "assistant", "executive", "manager", "engineer",
              "developer", "analyst", "consultant", "designer", "architect", "lead", "intern", "trainee", "fresher"}

_NAME_WORD = re.compile(r"^[^\W\d_](?:[^\W\d_]|['’.\-])*$")


def _looks_like_name(s, min_words=2):
    s = (s or "").strip()
    if not s or len(s) > 50 or re.search(r"[@\d|/\\:,()•+#&]", s):
        return False
    if TITLE_RE.search(s):
        return False
    words = s.replace("-", " ").split()
    if not min_words <= len(words) <= 5:
        return False
    if any(not _NAME_WORD.match(w) for w in words):
        return False
    low = s.lower()
    if low in ALIAS_TO_SKILL or low in KNOWN_CITIES or low in KNOWN_REGIONS:
        return False
    if any(rx.match(s) for rx in SECTION_RE.values()):
        return False
    if any(w.lower() in NAME_STOP for w in words):
        return False
    if any(w.lower() in {"street", "road", "avenue", "lane", "nagar", "society", "sector", "floor", "near"} for w in words):
        return False
    if any(w.lower().strip(".") in {"pvt", "ltd", "limited", "inc", "llc", "llp", "corp", "corporation", "technologies",
                                    "technology", "solutions", "services", "university", "college", "school",
                                    "institute", "consultancy", "consulting", "group", "labs", "systems", "bank",
                                    "company", "industries", "infotech", "software", "academy", "hospital",
                                    "foundation", "private", "public", "global", "international"} for w in words):
        return False
    lw = [w.lower().strip(".") for w in words]
    if all(w in KNOWN_CITIES or w in KNOWN_REGIONS for w in lw):
        return False
    if any(w in ROLE_WORDS for w in lw):
        return False
    alias_words = sum(1 for w in lw if w in ALIAS_TO_SKILL and len(w) > 2)
    if alias_words >= 2:
        return False
    # every word should start with a capital (or the whole thing was all-caps / all-lower and got title-cased)
    if not all(w[0].isupper() or not w[0].isalpha() or w[0].lower() == w[0].upper() for w in words):
        return False
    return True


TITLE_START = {"senior", "sr", "junior", "jr", "lead", "principal", "staff", "chief", "head", "associate", "assistant",
               "business", "software", "data", "project", "product", "program", "ux", "ui", "full", "fullstack",
               "frontend", "front", "backend", "back", "devops", "qa", "test", "marketing", "sales", "hr", "finance",
               "financial", "civil", "mechanical", "electrical", "web", "mobile", "cloud", "machine", "digital",
               "graphic", "account", "accounts", "operations", "technical", "it", "managing", "general", "executive",
               "vp", "director", "manager", "engineer", "developer", "analyst", "consultant", "designer", "architect",
               "scrum", "talent", "customer", "network", "security", "system", "systems", "research", "content"}


def _email_tokens(email):
    local = (email or "").split("@")[0].lower()
    return [t for t in re.split(r"[._\-+\d]+", local) if len(t) >= 3 and t not in NON_NAME_EMAIL_WORDS]


def _name_candidates(line):
    """Yield name candidates from one line: segments, and 'Name Title' prefixes."""
    for seg in re.split(r"\s*[|•·]\s*|\t|\s{3,}|\s+[–—-]\s+", line):
        seg = seg.strip()
        if not seg:
            continue
        m = re.match(r"^\s*(?:full\s+|candidate\s+)?name\s*[:\-]\s*(.+)$", seg, re.I)
        if m:
            yield _clean_name(m.group(1)), 12  # explicit "Name: ..." label
            continue
        cleaned = _clean_name(seg)
        yield cleaned, 0
        # "Ananya Desai Senior Business Analyst" -> "Ananya Desai"
        words = cleaned.split()
        if TITLE_RE.search(cleaned) and len(words) >= 3:
            # the job title starts at the first seniority / domain / title word
            for k in range(2, min(5, len(words) - 1) + 1):
                if words[k].lower().strip(".") in TITLE_START or TITLE_RE.match(words[k]):
                    head, rest = " ".join(words[:k]), " ".join(words[k:])
                    if TITLE_RE.search(rest) and not TITLE_RE.search(head):
                        yield head, -2
                    break


def find_name(lines, email, filename, hints=None):
    tokens = _email_tokens(email)
    big = [h for h in (hints or {}).get("large_lines", []) if h.get("text")]
    big_rank = {}
    for rank, h in enumerate(big):
        big_rank.setdefault(_clean_name(h["text"]).lower(), rank)

    # Lines inside experience / project / education sections are job titles, project and company names: never the person
    body_lines, current = set(), None
    for ln in lines:
        st = ln.strip().strip("•-–:*# ")
        hit = next((k for k, rx in SECTION_RE.items() if len(st) <= 45 and rx.match(st)), None)
        if hit:
            current = hit
            continue
        if current in ("experience", "projects", "education", "certifications", "achievements"):
            body_lines.add(_clean_name(ln).lower())
    first_big = min(big, key=lambda h: h.get("order", 1e9)) if big else None

    scored = []

    first_big_key = _clean_name(first_big["text"]).lower() if first_big else None

    def in_body(text):
        key = _clean_name(text).lower()
        if key not in body_lines or key == first_big_key:
            return False
        return not (tokens and any(t in key.replace(" ", "") for t in tokens))

    def consider(cand, base, idx, min_words=2, source=None):
        if not _looks_like_name(cand, min_words=min_words):
            return
        if in_body(source if source is not None else cand):
            return
        low = cand.lower()
        score = base + 10 - idx * 0.25
        if idx < 3:
            score += 3
        if tokens and any(t in low.replace(" ", "") for t in tokens):
            score += 8
        if low in big_rank:
            score += 9 - big_rank[low]  # biggest text on the page is usually the name
        scored.append((score, cand))

    window = lines[:40]
    for idx, ln in enumerate(window):
        for cand, bonus in _name_candidates(ln):
            consider(cand, bonus, idx, source=ln)
    # Name split over two lines ("NEHA" / "KAPOOR"), common in designed templates
    for idx in range(len(window) - 1):
        a, b = _clean_name(window[idx]), _clean_name(window[idx + 1])
        if len(a.split()) == 1 and 1 <= len(b.split()) <= 2 and _looks_like_name(a + " " + b):
            if all(x.lower() not in ALIAS_TO_SKILL for x in (a + " " + b).split()):
                consider(a + " " + b, 1, idx)
    # Large-font lines anywhere in the document (two-column layouts put the name late in the text)
    for h in big[:4]:
        for cand, bonus in _name_candidates(h["text"]):
            consider(cand, bonus + 2, min(h.get("order", 10), 10), source=h["text"])
    if len(big) >= 2:
        a, b = _clean_name(big[0]["text"]), _clean_name(big[1]["text"])
        if abs(big[0].get("order", 0) - big[1].get("order", 0)) == 1 and len(a.split()) == 1:
            first, second = (a, b) if big[0]["order"] < big[1]["order"] else (b, a)
            consider(first + " " + second, 6, 0)

    # The first large-font line at the very top of the document is very often the name, even a single word
    # ("Mohit" set in the Title style of a company profile CV)
    if first_big is not None and first_big.get("order", 99) <= 2:
        c = _clean_name(first_big["text"])
        if len(c) >= 3 and c.lower() not in ALIAS_TO_SKILL:
            # a single word only wins when nothing better was found
            consider(c, -6 if len(c.split()) == 1 else 0, 0, min_words=1)

    if scored:
        scored.sort(key=lambda x: -x[0])
        return scored[0][1]

    # Single-word name that matches the email ("Pruthviraj" + pruthviraj.j@...)
    for idx, ln in enumerate(lines[:15]):
        c = _clean_name(ln)
        if _looks_like_name(c, min_words=1) and len(c) >= 3 and tokens and any(t in c.lower() for t in tokens):
            return c
    if big:
        c = _clean_name(big[0]["text"])
        if _looks_like_name(c, min_words=1) and len(c) >= 3 and c.lower() not in ALIAS_TO_SKILL:
            return c

    # File name, but only if those words also appear in the CV or the email (filters "Resume_final_v2")
    stem = re.sub(r"\.[a-z0-9]+$", "", filename or "", flags=re.I)
    words = [w for w in re.split(r"[\s_\-.()\[\]]+", stem) if w and not w.isdigit()]
    words = [w for w in words if w.lower() not in GENERIC_FILE_WORDS and not re.match(r"^v\d+$|^\d{4}$", w, re.I)
             and w.lower() not in ROLE_WORDS and w.lower() not in TITLE_START and not TITLE_RE.fullmatch(w)
             and w.lower() not in ALIAS_TO_SKILL]
    joined_text = " ".join(lines).lower()
    if words and len(words) <= 4:
        cand = _clean_name(" ".join(words))
        verified = any(w.lower() in joined_text or any(w.lower() in t or t in w.lower() for t in tokens) for w in words if len(w) >= 3)
        if verified and _looks_like_name(cand, min_words=1):
            return cand

    # Email made of two name-like parts ("meera.iyer@...")
    if len(tokens) >= 2 and all(t.isalpha() for t in tokens[:2]):
        return " ".join(t.capitalize() for t in tokens[:2])
    return ""


def _title_from_experience(exp_lines):
    for ln in exp_lines[:12]:
        if not TITLE_RE.search(ln):
            continue
        for seg in re.split(r"\s*[|,()–—]\s*|\s+-\s+|\s+at\s+", ln):
            seg = _norm(seg.strip("•-* "))
            if seg and TITLE_RE.search(seg) and len(seg.split()) <= 6 and not re.search(r"\d", seg) \
                    and not re.search(r"\b(pvt|ltd|inc|llc|gmbh|limited|technolog|solutions|labs)\b", seg, re.I):
                return seg
    return ""


ACRONYMS = {"ux", "ui", "qa", "hr", "it", "ai", "ml", "bi", "vp", "cto", "ceo", "cfo", "coo", "sre", "sde", "sdet",
            "seo", "erp", "sap", "crm", "aws", "gcp", "ios", "pmo", "bdm", "avp", "dba", "nlp", "etl", "api"}


def _tidy_title(t):
    """'PROJECT MANAGER' -> 'Project Manager', 'UX DESIGNER' -> 'UX Designer'."""
    if not t or not t.isupper():
        return t
    out = []
    for w in t.split():
        core = re.sub(r"[^A-Za-z]", "", w).lower()
        out.append(w if core in ACRONYMS else w.capitalize() if "/" not in w else "/".join(
            x if x.lower() in ACRONYMS else x.capitalize() for x in w.split("/")))
    return " ".join(out)


def find_title(lines, name):
    start = 0
    if name:
        for i, ln in enumerate(lines[:30]):
            if _clean_name(ln).lower() == name.lower():
                start = i + 1
                break
    for ln in lines[start:start + 4] + lines[:15]:
        s = _norm(ln.strip("•-–|* "))
        if not s or len(s) > 70 or "@" in s or re.search(r"\b(19|20)\d{2}\b", s):
            continue
        if any(rx.match(s) for rx in SECTION_RE.values()):
            continue
        if name and _clean_name(s).lower().startswith(name.lower() + " "):
            s = s[len(name):].strip()
        if TITLE_RE.search(s) and len(s.split()) <= 7:
            s = re.split(r"\s+[|•]\s+|\s+(?:at|@)\s+", s)[0]
            return s.strip(" ,-–")
    return ""


def find_location(lines):
    text = "\n".join(lines[:25])
    m = re.search(r"(?:location|address|based in|city)\s*[:\-]\s*([^\n|•]+)", text, re.I)
    if m:
        loc = re.split(r"\s{2,}|\s+(?:phone|email|mobile|tel)\b", m.group(1), flags=re.I)[0]
        parts = [x.strip() for x in loc.split(",") if x.strip() and not re.search(r"\d", x)]
        if len(parts) >= 3:
            parts = parts[-2:]
        return _norm(", ".join(parts) or loc.strip(" ,."))[:60]
    for ln in lines[:25]:
        for seg in re.split(r"\s*[|•·]\s*|\s{2,}|\t", ln):
            seg = seg.strip(" ,.")
            if not seg or "@" in seg or re.search(r"\d{3,}|https?:|www\.|\.com", seg, re.I):
                continue
            parts = [p.strip() for p in seg.split(",")]
            if 2 <= len(parts) <= 3 and all(1 <= len(p.split()) <= 3 for p in parts):
                low = [p.lower() for p in parts]
                if (low[-1] in KNOWN_REGIONS or low[0] in KNOWN_CITIES) and not TITLE_RE.search(seg) \
                        and not any(p in ALIAS_TO_SKILL for p in low[:1]):
                    return seg
            if seg.lower() in KNOWN_CITIES and len(seg) > 3:
                return seg.title() if seg.islower() else seg
    if re.search(r"\bremote\b", text, re.I):
        return "Remote"
    return ""


def find_phone(text):
    for m in re.finditer(r"(?<![\w/])(\+?\(?\d[\d\s().\-]{7,18}\d)(?![\w/])", text):
        raw = m.group(1)
        digits = re.sub(r"\D", "", raw)
        if not 10 <= len(digits) <= 15:
            continue
        if re.fullmatch(r"(19|20)\d{2}\s*[-–]\s*(19|20)\d{2}", raw.strip()):
            continue
        return _norm(raw)
    return ""


def find_salary(text):
    pats = [
        r"(?:expected|current|desired)?\s*(?:salary|rate|ctc|compensation|pay)\s*(?:expectation)?s?\s*[:\-]?\s*((?:[$₹€£]|usd|inr|eur|gbp|rs\.?)\s*[\d,.]+\s*(?:k|l|lpa|lakhs?|/\s*hr|/\s*hour|per hour|/\s*yr|per annum|p\.a\.|/\s*month)?)",
        r"((?:[$₹€£])\s*[\d,.]+\s*(?:/\s*hr|/\s*hour|per hour))",
    ]
    for p in pats:
        m = re.search(p, text, re.I)
        if m:
            return _norm(m.group(1)).replace(" /", "/").replace("/ ", "/")
    return ""


def find_education(text, sections):
    scope = "\n".join(sections.get("education") or []) or text
    best = None
    for label, rx, pts in DEGREES:
        m = re.search(rx, scope, re.I)
        if m:
            line = next((ln for ln in scope.split("\n") if re.search(rx, ln, re.I)), "")
            best = (label, _norm(line)[:140], pts)
            break
    return best


def find_certifications(text, sections):
    certs = []
    for ln in sections.get("certifications") or []:
        s = _norm(ln.strip("•-–* "))
        if re.search(r"\b(salary|rate|ctc|compensation|notice period|phone|email|references?)\b", s, re.I):
            continue
        if 3 <= len(s) <= 120:
            certs.append(s)
    for ln in text.split("\n"):
        s = _norm(ln.strip("•-–* "))
        if CERT_HINTS.search(s) and len(s) <= 120 and s not in certs and not re.search(r"^(certifications?|certificates?)$", s, re.I):
            certs.append(s)
    return certs[:8]


def _sentences(text):
    """Re-join lines wrapped by the PDF layout, then split into sentences."""
    merged = []
    for ln in text.split("\n"):
        s = _norm(ln)
        if not s:
            merged.append("")
            continue
        prev = merged[-1] if merged else ""
        starts_new = re.match(r"^[•\-–*]", s) or re.search(r"\b(19|20)\d{2}\b", s) or \
            (TITLE_RE.search(s) and len(s.split()) <= 8) or any(rx.match(s) for rx in SECTION_RE.values())
        prev_is_header = re.search(r"\b(19|20)\d{2}\b", prev) or (TITLE_RE.search(prev) and len(prev.split()) <= 8)
        if prev and len(prev) > 40 and not re.search(r"[.;:!?)%]$", prev) and not starts_new and not prev_is_header:
            merged[-1] = prev + " " + s
        else:
            merged.append(s)
    out = []
    for block in merged:
        out += [x for x in re.split(r"(?<=[.;!?])\s+(?=[A-Z•])", block) if x]
    return out


def find_achievements(text):
    out = []
    for ln in _sentences(text):
        s = _norm(ln.strip("•-–* "))
        if len(s) < 20 or len(s) > 300:
            continue
        has_number = re.search(r"\d+(\.\d+)?\s*(%|x\b|k\b|m\b|million|\+|users|customers|clients|hours|minutes|days|tb|gb)|[$₹€£]\s?\d", s, re.I)
        if has_number and IMPACT_VERBS.search(s):
            out.append(s)
    # Put the clearest results (percentages / money / multipliers) first
    out.sort(key=lambda a: 0 if re.search(r"%|[$₹€£]\s?\d|\d+x\b", a) and not re.search(r"years? of experience", a, re.I) else 1)
    return out


def parse_cv(text, filename="", hints=None):
    lines = [ln for ln in text.split("\n")]
    nonblank = [ln for ln in lines if ln.strip()]
    sections = split_sections(nonblank)
    skills_text = "\n".join(sections.get("skills") or [])
    email_m = re.search(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}", text)
    email = email_m.group(0).strip(".") if email_m else ""
    linkedin = re.search(r"(?:https?://)?(?:[a-z]{2,3}\.)?linkedin\.com/in/[A-Za-z0-9_\-%]+/?", text, re.I)
    github = re.search(r"(?:https?://)?github\.com/[A-Za-z0-9_\-]+/?", text, re.I)
    name = find_name(nonblank, email, filename, hints)
    years, years_basis = experience_years(text, sections)
    edu = find_education(text, sections)
    summary_lines = sections.get("summary") or []
    return {
        "name": name,
        "email": email,
        "phone": find_phone("\n".join(nonblank[:40])) or find_phone(text),
        "linkedin": linkedin.group(0) if linkedin else "",
        "github": github.group(0) if github else "",
        "title": _tidy_title(find_title(nonblank, name) or _title_from_experience(sections.get("experience") or [])),
        "location": find_location(nonblank),
        "skills": find_skills(text, skills_text),
        "experience_years": years,
        "experience_basis": years_basis,
        "education": {"level": edu[0], "detail": edu[1]} if edu else None,
        "education_points": edu[2] if edu else 0,
        "certifications": find_certifications(text, sections),
        "achievements": find_achievements(text),
        "salary": find_salary(text),
        "summary_text": _norm(" ".join(summary_lines))[:600],
        "sections": sorted(k for k, v in sections.items() if k != "header" and v),
        "word_count": len(re.findall(r"\w+", text)),
        "leadership": bool(re.search(r"\b(led|lead(ing)?|managed|mentored|supervised|head(ed)?)\b[^.\n]{0,40}\b(team|engineers|developers|people|members|staff)\b", text, re.I)),
    }


# ════════════════════════════════════════════════════════════════════════════
# Scoring
# ════════════════════════════════════════════════════════════════════════════
def quality_score(p):
    items = []

    def add(label, got, out_of, note):
        items.append({"label": label, "score": round(got, 1), "max": out_of, "note": note})

    contact = (4 if p["email"] else 0) + (4 if p["phone"] else 0) + (2 if (p["linkedin"] or p["github"]) else 0)
    missing = [n for n, ok in (("email", p["email"]), ("phone", p["phone"]), ("LinkedIn/GitHub", p["linkedin"] or p["github"])) if not ok]
    add("Contact details", contact, 10, "Complete" if not missing else "Missing " + ", ".join(missing))

    secs = set(p["sections"])
    struct = (3 if "summary" in secs else 0) + (5 if "experience" in secs else 0) + \
             (4 if "education" in secs else 0) + (3 if "skills" in secs else 0)
    add("Structure", struct, 15, f"{len(secs)} sections found" + ("" if struct == 15 else
        " (missing " + ", ".join(s for s in ("summary", "experience", "education", "skills") if s not in secs) + ")"))

    n = len(p["skills"])
    add("Skills depth", min(n, 12) / 12 * 20, 20, f"{n} recognised skills")

    y = p["experience_years"] or 0
    exp_pts = min(y, 10) / 10 * 20
    if exp_pts < 2 and "experience" in secs:
        exp_pts = 2
    add("Experience", exp_pts, 20, f"About {yrs(y)}" + (" (stated)" if p["experience_basis"] == "stated" else ""))

    edu_pts = p["education_points"] or 2
    add("Education", edu_pts, 10, p["education"]["level"] if p["education"] else "Not found")

    a = len(p["achievements"])
    add("Measurable impact", min(a, 4) / 4 * 15, 15, f"{a} quantified achievement{'s' if a != 1 else ''}")

    c = len(p["certifications"])
    add("Certifications", min(c, 2) / 2 * 5, 5, f"{c} found")

    w = p["word_count"]
    length_pts = 5 if 250 <= w <= 1200 else 3 if (120 <= w < 250 or 1200 < w <= 2000) else 1
    add("Length and readability", length_pts, 5, f"{w} words")

    total = round(sum(i["score"] for i in items))
    return max(0, min(100, total)), items


def requirement_skills(req):
    skills = []
    for s in req.get("stack") or []:
        canon = ALIAS_TO_SKILL.get(str(s).strip().lower(), str(s).strip())
        if canon and canon not in skills:
            skills.append(canon)
    if not skills:
        text = f"{req.get('title', '')}\n{req.get('description', '')}"
        skills = find_skills(text, text)[:8]
    return skills


def target_years(req):
    text = f"{req.get('title', '')} {req.get('description', '')}"
    m = re.search(r"(\d{1,2})\s*\+?\s*(?:-\s*\d{1,2}\s*)?(?:years?|yrs?)", text, re.I)
    if m:
        return float(m.group(1))
    t = (req.get("title") or "").lower()
    if re.search(r"\b(intern|trainee|graduate|fresher|junior|jr\.?)\b", t):
        return 0.0
    if re.search(r"\b(principal|staff|architect|head|director|vp)\b", t):
        return 8.0
    if re.search(r"\b(lead|manager)\b", t):
        return 6.0
    if re.search(r"\b(senior|sr\.?)\b", t):
        return 5.0
    if re.search(r"\b(mid|intermediate)\b", t):
        return 3.0
    return 3.0


ROLE_SYNONYMS = {
    "frontend": {"frontend", "front-end", "front", "ui", "react", "angular", "vue", "web"},
    "backend": {"backend", "back-end", "back", "server", "api", "node", "java", "python", ".net"},
    "fullstack": {"fullstack", "full-stack", "full", "stack", "frontend", "backend"},
    "devops": {"devops", "sre", "site", "reliability", "platform", "infrastructure", "cloud"},
    "data": {"data", "analytics", "etl", "bi", "pipeline"},
    "ml": {"ml", "machine", "learning", "ai", "deep", "nlp", "scientist"},
    "mobile": {"mobile", "android", "ios", "flutter", "native"},
    "qa": {"qa", "test", "tester", "quality", "automation", "sdet"},
    "design": {"design", "designer", "ui", "ux", "product"},
}


def _role_tokens(s):
    toks = set(re.findall(r"[a-z.+#]+", (s or "").lower().replace("front end", "frontend").replace("back end", "backend")
                          .replace("full stack", "fullstack").replace("machine learning", "ml")))
    return {t for t in toks if t not in STOP and t not in {"sr", "jr", "i", "ii", "iii"}}


def fit_score(p, req, cv_text):
    items = []
    low_text = cv_text.lower()
    req_skills = requirement_skills(req)
    have = set(p["skills"])
    matched, partial, missing = [], [], []
    credit = 0.0
    for s in req_skills:
        if s in have or (s not in SKILLS and re.search(r"(?<!\w)" + re.escape(s.lower()) + r"(?!\w)", low_text)):
            matched.append(s)
            credit += 1
        else:
            rel = next((h for grp in RELATED if s in grp for h in grp if h in have and h != s), None)
            if rel:
                partial.append(f"{s} (has {rel})")
                credit += 0.5
            else:
                missing.append(s)
    skill_pts = (credit / len(req_skills) * 50) if req_skills else 25
    items.append({"label": "Required skills", "score": round(skill_pts, 1), "max": 50,
                  "note": f"{len(matched)} of {len(req_skills)} matched" + (f", {len(partial)} related" if partial else "")
                  if req_skills else "Requirement lists no skills"})

    tgt = target_years(req)
    y = p["experience_years"] or 0
    if tgt <= 0:
        exp_pts = 20.0
        note = f"{yrs(y)} (entry-level role)"
    else:
        exp_pts = min(1.0, y / tgt) * 20
        note = f"{yrs(y)} vs {tgt:g}+ expected"
    items.append({"label": "Experience level", "score": round(exp_pts, 1), "max": 20, "note": note})

    rt = _role_tokens(req.get("title"))
    ct = _role_tokens(p["title"]) | _role_tokens(p["summary_text"][:200])
    def expand(ts):
        out = set(ts)
        for fam, syn in ROLE_SYNONYMS.items():
            if ts & syn:
                out.add("§" + fam)
        return out
    rte, cte = expand(rt), expand(ct)
    if rt:
        overlap = len(rte & cte) / max(len(rte), 1)
        if overlap == 0:  # fall back to anywhere in the CV
            overlap = 0.5 * sum(1 for t in rt if re.search(r"(?<!\w)" + re.escape(t) + r"(?!\w)", low_text)) / len(rt)
        role_pts = min(1.0, overlap * 1.25) * 15
    else:
        role_pts = 7.5
    items.append({"label": "Role alignment", "score": round(role_pts, 1), "max": 15,
                  "note": f"CV title: {p['title'] or 'not stated'}"})

    desc = (req.get("description") or "")
    kws = []
    for w in re.findall(r"[A-Za-z][A-Za-z.+#\-]{3,}", desc):
        lw = w.lower().strip(".-")
        if lw not in STOP and lw not in kws and len(lw) >= 4:
            kws.append(lw)
    if kws:
        hit = sum(1 for k in kws if k in low_text)
        kw_pts = min(1.0, hit / len(kws) * 1.6) * 10
        kw_note = f"{hit} of {len(kws)} description keywords found"
    else:
        kw_pts, kw_note = 5.0, "No description to compare"
    items.append({"label": "Job description keywords", "score": round(kw_pts, 1), "max": 10, "note": kw_note})

    rloc = (req.get("location") or "").strip().lower()
    cloc = (p["location"] or "").lower()
    if not rloc or "remote" in rloc:
        loc_pts, loc_note = 5, "Remote role"
    elif cloc and any(t for t in re.split(r"[,\s]+", rloc) if len(t) > 2 and t in cloc):
        loc_pts, loc_note = 5, "Same location"
    elif re.search(r"\b(remote|relocat|willing to travel)\w*", low_text):
        loc_pts, loc_note = 3, "Open to remote or relocation"
    else:
        loc_pts, loc_note = 1, f"Based in {p['location'] or 'unknown'}; role in {req.get('location')}"
    items.append({"label": "Location", "score": loc_pts, "max": 5, "note": loc_note})

    total = round(sum(i["score"] for i in items))
    detail = {"matched_skills": matched, "related_skills": partial, "missing_skills": missing,
              "target_years": tgt}
    return max(0, min(100, total)), items, detail


def recommendation(score, has_req):
    if has_req:
        if score >= 80:
            return "Strong match", "Shortlist for interview."
        if score >= 65:
            return "Good match", "Worth reviewing and submitting to the client."
        if score >= 50:
            return "Partial match", "Review the gaps before submitting."
        return "Weak match", "Not recommended for this requirement."
    if score >= 80:
        return "Excellent CV", "Well-structured profile with strong evidence."
    if score >= 65:
        return "Good CV", "Solid profile; link a requirement to check role fit."
    if score >= 50:
        return "Average CV", "Some key information is missing."
    return "Weak CV", "Limited information; request an updated CV."


def assess(text, filename="", requirement=None, hints=None):
    p = parse_cv(text, filename, hints)
    q, q_items = quality_score(p)
    result = {"profile": p, "quality_score": q, "quality_breakdown": q_items,
              "fit_score": None, "fit_breakdown": [], "fit_detail": {}, "requirement_id": None,
              "requirement_title": None}
    if requirement:
        f, f_items, detail = fit_score(p, requirement, text)
        result.update(fit_score=f, fit_breakdown=f_items, fit_detail=detail,
                      requirement_id=requirement.get("id"), requirement_title=requirement.get("title"))
        overall = round(0.65 * f + 0.35 * q)
    else:
        overall = q
    result["overall_score"] = overall
    verdict, action = recommendation(overall, bool(requirement))
    result["verdict"], result["action"] = verdict, action

    strengths, gaps = [], []
    y = p["experience_years"]
    if requirement:
        d = result["fit_detail"]
        if d["matched_skills"]:
            strengths.append("Matches required skills: " + ", ".join(d["matched_skills"]))
        if d["related_skills"]:
            strengths.append("Related experience: " + ", ".join(d["related_skills"]))
        if d["missing_skills"]:
            gaps.append("Missing required skills: " + ", ".join(d["missing_skills"]))
        tgt = d["target_years"]
        if tgt and y >= tgt:
            strengths.append(f"{yrs(y)} of experience meets the {tgt:g}+ year expectation")
        elif tgt:
            gaps.append(f"{yrs(y)} of experience is below the {tgt:g}+ years expected")
    elif p["skills"]:
        strengths.append("Key skills: " + ", ".join(p["skills"][:8]))
    if p["achievements"]:
        strengths.append(f"{len(p['achievements'])} quantified achievement{'s' if len(p['achievements']) != 1 else ''} "
                         f"(e.g. \"{p['achievements'][0][:90]}\")")
    else:
        gaps.append("No measurable achievements (numbers, percentages) in the CV")
    if p["leadership"]:
        strengths.append("Evidence of team leadership or mentoring")
    if p["certifications"]:
        strengths.append("Certifications: " + "; ".join(p["certifications"][:3]))
    if p["education"]:
        strengths.append(f"Education: {p['education']['level']}")
    else:
        gaps.append("Education details not found")
    if not p["name"]:
        gaps.insert(0, "Candidate name could not be read from the CV (it may be an image or logo); please edit the name")
    if not p["phone"]:
        gaps.append("No phone number")
    if not p["email"]:
        gaps.append("No email address")
    if requirement:
        loc_item = next((i for i in result["fit_breakdown"] if i["label"] == "Location"), None)
        if loc_item and loc_item["score"] <= 1:
            gaps.append(loc_item["note"])

    parts = []
    who = p["title"] or "Candidate"
    parts.append(f"{who} with about {yrs(y)} of experience" if y else f"{who}; total experience not stated")
    if p["location"]:
        parts[-1] += f", based in {p['location']}"
    parts[-1] += "."
    if p["skills"]:
        parts.append("Top skills: " + ", ".join(p["skills"][:6]) + ".")
    if requirement:
        parts.append(f"Fit for \"{requirement.get('title')}\": {result['fit_score']}/100. CV quality: {q}/100.")
    parts.append(f"{verdict}. {action}")
    result["summary"] = " ".join(parts)
    result["strengths"], result["gaps"] = strengths[:6], gaps[:6]
    return result


def best_requirement(text, filename, requirements):
    """Score the CV against each requirement and return (best_req, fit_score) or (None, None)."""
    if not requirements:
        return None, None
    p = parse_cv(text, filename)
    best, best_fit = None, -1
    for r in requirements:
        f, _, _ = fit_score(p, r, text)
        if f > best_fit:
            best, best_fit = r, f
    return best, best_fit
