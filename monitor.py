
import os
import json
import re
import ssl
import smtplib
import hashlib
import html
import time
from datetime import datetime, timezone
from email.message import EmailMessage
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

# ==========================================
# V7.0 - INDIA JOB & INTERNSHIP MONITOR
# ==========================================

STATE_FILE = "state.json"

EMAIL_ADDRESS = (
    os.getenv("EMAIL_ADDRESS")
    or os.getenv("GMAIL_USER")
    or os.getenv("EMAIL_USER")
    or os.getenv("SENDER_EMAIL")
)

EMAIL_PASSWORD = (
    os.getenv("EMAIL_PASSWORD")
    or os.getenv("GMAIL_APP_PASSWORD")
    or os.getenv("APP_PASSWORD")
    or os.getenv("EMAIL_PASS")
)

RECEIVER_EMAIL = (
    os.getenv("RECEIVER_EMAIL")
    or os.getenv("TO_EMAIL")
    or EMAIL_ADDRESS
)

# ==========================================
# COMPANY CAREER BOARDS
# Public Greenhouse API
# ==========================================

GREENHOUSE_BOARDS = {
    "Razorpay": "razorpay",
    "Groww": "groww",
    "Stripe": "stripe",
    "Databricks": "databricks",
    "Cloudflare": "cloudflare",
    "MongoDB": "mongodb",
    "Figma": "figma",
    "Notion": "notion",
    "Atlassian": "atlassian",
    "Datadog": "datadog",
    "Airbnb": "airbnb",
    "OpenAI": "openai",
    "Coinbase": "coinbase",
    "Duolingo": "duolingo",
    "Reddit": "reddit",
    "Dropbox": "dropbox",
    "Freshworks": "freshworks",
    "Postman": "postman",
    "BrowserStack": "browserstack",
    "Swiggy": "swiggy",
    "Zomato": "zomato",
    "PhonePe": "phonepe",
    "Meesho": "meesho",
    "CRED": "cred",
    "Dream11": "dream11",
    "InMobi": "inmobi",
    "Chargebee": "chargebee",
    "Zeta": "zeta",
    "Whatfix": "whatfix",
    "Druva": "druva",
    "Icertis": "icertis",
    "Darwinbox": "darwinbox",
}

# ==========================================
# LEVER PUBLIC CAREER BOARDS
# ==========================================

LEVER_BOARDS = {
    "Spotify": "spotify",
    "Palantir": "palantir",
    "Roblox": "roblox",
    "Brex": "brex",
    "Gusto": "gusto",
    "Scale AI": "scaleai",
    "Cohere": "cohere",
    "Perplexity": "perplexity",
    "Deepgram": "deepgram",
    "Linear": "linear",
    "Vercel": "vercel",
    "Unacademy": "unacademy",
    "upGrad": "upgrad",
    "Ola": "ola",
    "OYO": "oyo",
    "Juspay": "juspay",
    "Slice": "slice",
    "Razorpay": "razorpay",
}

# Board identifiers are candidates.
# Invalid boards are reported, not silently ignored.

# ==========================================
# SEARCH KEYWORDS
# ==========================================

TECH_KEYWORDS = [
    "software engineer",
    "software developer",
    "software development",
    "software engineering",
    "sde",
    "swe",
    "backend",
    "back end",
    "frontend",
    "front end",
    "full stack",
    "fullstack",
    "machine learning",
    "deep learning",
    "artificial intelligence",
    "data science",
    "data scientist",
    "data engineer",
    "data analyst",
    "python developer",
    "java developer",
    "ai engineer",
    "ml engineer",
    "ai intern",
    "ml intern",
    "nlp",
    "computer vision",
    "research engineer",
    "research intern",
    "graduate engineer",
    "graduate trainee",
    "technology analyst",
    "technical intern",
    "engineering intern",
    "developer intern",
]

ENTRY_KEYWORDS = [
    "intern",
    "internship",
    "trainee",
    "fresher",
    "fresh graduate",
    "new grad",
    "new graduate",
    "graduate",
    "early career",
    "entry level",
    "entry-level",
    "associate software",
    "junior",
    "apprentice",
    "apprenticeship",
    "university graduate",
    "campus hiring",
    "campus recruitment",
]

SENIOR_KEYWORDS = [
    "senior",
    "sr.",
    "sr ",
    "staff",
    "principal",
    "lead",
    "manager",
    "director",
    "head of",
    "architect",
    "vice president",
    "vp ",
    "distinguished",
]

INDIA_LOCATIONS = [
    "india",
    "bengaluru",
    "bangalore",
    "hyderabad",
    "pune",
    "mumbai",
    "delhi",
    "noida",
    "gurugram",
    "gurgaon",
    "chennai",
    "kolkata",
    "lucknow",
    "ahmedabad",
    "jaipur",
    "chandigarh",
    "kochi",
    "coimbatore",
    "thiruvananthapuram",
    "trivandrum",
    "bhubaneswar",
    "indore",
    "nagpur",
]

PAID_KEYWORDS = [
    "paid internship",
    "paid intern",
    "stipend",
    "monthly stipend",
    "paid position",
    "compensation",
]

PPO_KEYWORDS = [
    "ppo",
    "pre placement offer",
    "pre-placement offer",
    "full time offer",
    "full-time offer",
    "return offer",
    "conversion opportunity",
]

BATCH_KEYWORDS = [
    "2027",
    "2026-2027",
    "2026–2027",
    "2027 batch",
    "class of 2027",
]

# ==========================================
# HTTP AND TEXT HELPERS
# ==========================================

def fetch_json(url):
    req = Request(
        url,
        headers={
            "User-Agent": "JobMonitor/7.0",
            "Accept": "application/json",
        }
    )

    with urlopen(req, timeout=40) as response:
        return json.loads(
            response.read().decode("utf-8")
        )


def clean_text(value):
    value = html.unescape(str(value or ""))
    value = re.sub(r"<[^>]+>", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def contains_any(text, keywords):
    text = text.lower()
    return any(
        re.search(
            r"(?<!\w)" + re.escape(k.lower()) + r"(?!\w)",
            text
        )
        for k in keywords
    )


def make_job(company, title, location, url,
             description="", source=""):

    return {
        "company": company,
        "title": clean_text(title),
        "location": clean_text(location),
        "url": str(url or "").strip(),
        "description": clean_text(description),
        "source": source,
    }


# ==========================================
# GREENHOUSE FETCHER
# ==========================================

def fetch_greenhouse(company, board):
    url = (
        "https://boards-api.greenhouse.io/v1/"
        f"boards/{board}/jobs?content=true"
    )

    data = fetch_json(url)
    jobs = []

    for j in data.get("jobs", []):
        jobs.append(
            make_job(
                company,
                j.get("title"),
                (j.get("location") or {}).get("name"),
                j.get("absolute_url"),
                j.get("content"),
                "Greenhouse",
            )
        )

    return jobs


# ==========================================
# LEVER FETCHER
# ==========================================

def fetch_lever(company, board):
    url = (
        f"https://api.lever.co/v0/postings/{board}"
        "?mode=json"
    )

    data = fetch_json(url)
    jobs = []

    if not isinstance(data, list):
        return jobs

    for j in data:
        categories = j.get("categories") or {}

        locations = categories.get("allLocations") or []
        location = categories.get("location") or ""

        if locations:
            location += " | " + " | ".join(locations)

        description = j.get("descriptionPlain") or ""

        for item in j.get("lists") or []:
            description += " " + str(
                item.get("content") or ""
            )

        jobs.append(
            make_job(
                company,
                j.get("text"),
                location,
                j.get("hostedUrl"),
                description,
                "Lever",
            )
        )

    return jobs


# ==========================================
# REMOTIVE PUBLIC FEED
# ==========================================

def fetch_remotive():
    data = fetch_json(
        "https://remotive.com/api/remote-jobs"
    )

    jobs = []

    for j in data.get("jobs", []):
        jobs.append(
            make_job(
                j.get("company_name"),
                j.get("title"),
                j.get("candidate_required_location"),
                j.get("url"),
                j.get("description"),
                "Remotive",
            )
        )

    return jobs


# ==========================================
# ARBEITNOW PUBLIC FEED
# ==========================================

def fetch_arbeitnow():
    data = fetch_json(
        "https://www.arbeitnow.com/api/job-board-api"
    )

    jobs = []

    for j in data.get("data", []):
        location = j.get("location") or ""

        if j.get("remote"):
            location += " | Remote"

        jobs.append(
            make_job(
                j.get("company_name"),
                j.get("title"),
                location,
                j.get("url"),
                j.get("description"),
                "Arbeitnow",
            )
        )

    return jobs


# ==========================================
# JOB FILTER
# ==========================================

def classify_job(job):
    title = job["title"].lower()
    location = job["location"].lower()
    description = job["description"].lower()

    if not job["url"]:
        return "missing_url", 0

    # Technical role check
    if not contains_any(title, TECH_KEYWORDS):
        return "non_technical", 0

    # Reject senior roles
    if contains_any(title, SENIOR_KEYWORDS):
        return "senior", 0

    # Internship / fresher check
    if not contains_any(title, ENTRY_KEYWORDS):
        return "not_entry_level", 0

    # Explicit experienced requirements
    if re.search(
        r"\b[3-9]\+?\s*(?:years|yrs)"
        r"\s*(?:of\s*)?(?:professional\s*)?"
        r"experience\b",
        description
    ):
        return "experience_required", 0

    # India location check
    india = contains_any(location, INDIA_LOCATIONS)

    remote = contains_any(location, ["remote", "worldwide"])

    worldwide = contains_any(
        location,
        ["worldwide", "anywhere", "global"]
    )

    # Remote does not automatically mean India eligible.
    if not india:
        if remote or worldwide:
            return "remote_review", 0

        return "other_location", 0

    # Priority score
    score = 50

    if contains_any(title, ["intern", "internship"]):
        score += 20

    if contains_any(description, PAID_KEYWORDS):
        score += 10

    if contains_any(description, PPO_KEYWORDS):
        score += 15

    if contains_any(description, BATCH_KEYWORDS):
        score += 15

    if contains_any(
        title,
        ["software engineer", "software developer", "sde"]
    ):
        score += 10

    if contains_any(
        title,
        ["machine learning", "data science", "ai engineer"]
    ):
        score += 5

    return "india_match", score


# ==========================================
# DUPLICATE PROTECTION
# ==========================================

def job_id(job):
    key = (
        job["company"].lower().strip()
        + "|"
        + job["url"].strip()
    )

    return hashlib.sha256(
        key.encode("utf-8")
    ).hexdigest()


def load_state():
    if not os.path.exists(STATE_FILE):
        return set()

    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)

        if isinstance(data, list):
            return set(str(x) for x in data)

        if isinstance(data, dict):
            for key in ["seen", "seen_ids", "sent_ids", "sent"]:
                if isinstance(data.get(key), list):
                    return set(str(x) for x in data[key])

    except Exception as e:
        print("State read error:", e)

    return set()


def save_state(seen):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(
            {"seen_ids": sorted(seen)},
            f,
            indent=2
        )


# ==========================================
# EMAIL ALERT
# ==========================================

def send_email(subject, body):
    if not EMAIL_ADDRESS or not EMAIL_PASSWORD:
        raise RuntimeError(
            "Email credentials missing in GitHub Secrets"
        )

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = EMAIL_ADDRESS
    msg["To"] = RECEIVER_EMAIL

    msg.set_content(body)

    context = ssl.create_default_context()

    with smtplib.SMTP_SSL(
        "smtp.gmail.com",
        465,
        context=context,
        timeout=40
    ) as smtp:
        smtp.login(EMAIL_ADDRESS, EMAIL_PASSWORD)
        smtp.send_message(msg)

    print("Email sent successfully.")


# ==========================================
# PORTAL SEARCH LINKS
# Manual searches, not automatic scraping
# ==========================================

def portal_links():
    from urllib.parse import quote_plus

    domains = [
        "naukri.com",
        "linkedin.com/jobs",
        "indeed.com",
        "internshala.com",
        "unstop.com",
        "wellfound.com",
        "cutshort.io",
        "instahyre.com",
        "freshersworld.com",
        "hirist.tech",
    ]

    links = []

    for domain in domains:
        query = (
            f"site:{domain} "
            '("software engineer intern" OR '
            '"machine learning intern" OR '
            '"data science intern" OR '
            '"SDE intern") India 2027'
        )

        links.append(
            "https://www.google.com/search?q="
            + quote_plus(query)
        )

    return links


# ==========================================
# MAIN MONITOR
# ==========================================

def main():
    print("=" * 45)
    print("V7.0 INDIA JOB MONITOR")
    print(datetime.now(timezone.utc).isoformat())
    print("=" * 45)

    seen = load_state()

    all_jobs = []
    errors = []
    source_report = []

    sources = []

    for company, board in GREENHOUSE_BOARDS.items():
        sources.append(
            (company, fetch_greenhouse, board)
        )

    for company, board in LEVER_BOARDS.items():
        sources.append(
            (company, fetch_lever, board)
        )

    sources.append(("Remotive", fetch_remotive, None))
    sources.append(("Arbeitnow", fetch_arbeitnow, None))

    for company, fetcher, board in sources:
        try:
            if board is None:
                jobs = fetcher()
            else:
                jobs = fetcher(company, board)

            all_jobs.extend(jobs)

            source_report.append(
                f"{company}: {len(jobs)} jobs"
            )

        except Exception as e:
            errors.append(f"{company}: {e}")
            source_report.append(
                f"{company}: ERROR - {e}"
            )

        time.sleep(0.3)

    counts = {
        "india_match": 0,
        "remote_review": 0,
        "other_location": 0,
        "non_technical": 0,
        "not_entry_level": 0,
        "senior": 0,
        "experience_required": 0,
        "missing_url": 0,
    }

    matches = []
    remote_jobs = []
    current_ids = set()

    for job in all_jobs:
        jid = job_id(job)

        if jid in current_ids:
            continue

        current_ids.add(jid)

        category, score = classify_job(job)
        counts[category] += 1

        job["score"] = score
        job["id"] = jid

        if category == "india_match":
            matches.append(job)

        elif category == "remote_review":
            remote_jobs.append(job)

    matches.sort(
        key=lambda j: j["score"],
        reverse=True
    )

    new_jobs = [
        j for j in matches
        if j["id"] not in seen
    ]

    new_remote = [
        j for j in remote_jobs
        if j["id"] not in seen
    ]

    # ======================================
    # REPORT
    # ======================================

    report = [
        "V7.0 JOB MONITOR REPORT",
        "=" * 40,
        f"Sources attempted: {len(sources)}",
        f"Sources successful: {len(sources) - len(errors)}",
        f"Total jobs scanned: {len(all_jobs)}",
        f"Unique jobs: {len(current_ids)}",
        f"India matches: {counts['india_match']}",
        f"Remote - review eligibility: {counts['remote_review']}",
        f"Other locations: {counts['other_location']}",
        f"Non-technical: {counts['non_technical']}",
        f"Not entry level: {counts['not_entry_level']}",
        f"Senior roles: {counts['senior']}",
        f"Experience required: {counts['experience_required']}",
        f"Missing URL: {counts['missing_url']}",
        f"New India alerts: {len(new_jobs)}",
        f"New remote review alerts: {len(new_remote)}",
        f"Source errors: {len(errors)}",
    ]

    report_text = "\n".join(report)

    print(report_text)

    print("\nSOURCE REPORT")
    print("\n".join(source_report))

    # ======================================
    # EMAIL CONTENT
    # ======================================

    body = [report_text]

    if new_jobs:
        body.append("\nNEW INDIA OPPORTUNITIES")

        for i, job in enumerate(new_jobs, 1):
            body.extend([
                f"\n{i}. {job['title']}",
                f"Company: {job['company']}",
                f"Location: {job['location']}",
                f"Priority score: {job['score']}",
                f"Source: {job['source']}",
                f"Apply: {job['url']}",
                "Check graduation year, stipend and PPO.",
            ])

    if new_remote:
        body.append(
            "\nREMOTE OPPORTUNITIES - VERIFY INDIA ELIGIBILITY"
        )

        for i, job in enumerate(new_remote[:20], 1):
            body.extend([
                f"\n{i}. {job['title']}",
                f"Company: {job['company']}",
                f"Location: {job['location']}",
                f"Apply: {job['url']}",
            ])

    if new_jobs or new_remote:
        body.append(
            "\nRemote eligibility and stipend are not guaranteed."
        )

        send_email(
            "V7.0: New Internship & Fresher Opportunities",
            "\n".join(body)
        )

        # Mark only after successful email delivery.
        for job in new_jobs:
            seen.add(job["id"])

        for job in new_remote[:20]:
            seen.add(job["id"])

    else:
        print("\nNo new matching jobs found.")

    save_state(seen)

    print("\nMonitor completed successfully.")


if __name__ == "__main__":
    main()
