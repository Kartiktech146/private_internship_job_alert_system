
import os
import json
import re
import html
import ssl
import smtplib

from email.message import EmailMessage
from urllib.request import Request, urlopen
from urllib.parse import quote_plus

# =========================
# V6 CONFIGURATION
# =========================

STATE_FILE = "state.json"
STATUS_EMAIL = True

COMPANIES = [
    ("Airbnb", "greenhouse", "airbnb"),
    ("Stripe", "greenhouse", "stripe"),
    ("Databricks", "greenhouse", "databricks"),
    ("OpenAI", "ashby", "openai"),
    ("Spotify", "lever", "spotify"),
    ("Palantir", "lever", "palantir"),
    ("Figma", "greenhouse", "figma"),
    ("Notion", "ashby", "notion"),
    ("Discord", "greenhouse", "discord"),
    ("Dropbox", "greenhouse", "dropbox"),
    ("Cloudflare", "greenhouse", "cloudflare"),
    ("Datadog", "greenhouse", "datadog"),
    ("MongoDB", "greenhouse", "mongodb"),
    ("Elastic", "greenhouse", "elastic"),
    ("GitLab", "greenhouse", "gitlab"),
    ("Reddit", "greenhouse", "reddit"),
    ("Roblox", "greenhouse", "roblox"),
    ("Duolingo", "greenhouse", "duolingo"),
    ("Coinbase", "greenhouse", "coinbase"),
    ("Brex", "greenhouse", "brex"),
    ("Robinhood", "greenhouse", "robinhood"),
    ("Asana", "greenhouse", "asana"),
    ("Samsara", "greenhouse", "samsara"),
    ("Gusto", "greenhouse", "gusto"),
    ("Scale AI", "greenhouse", "scaleai"),
    ("Cohere", "ashby", "cohere"),
    ("Perplexity", "ashby", "perplexity"),
    ("Deepgram", "ashby", "deepgram"),
    ("Linear", "ashby", "linear"),
    ("Vercel", "greenhouse", "vercel"),
    ("Razorpay", "greenhouse",
     "razorpaysoftwareprivatelimited"),
    ("Groww", "greenhouse", "groww"),
]

# Public job feeds: no API key required
PUBLIC_FEEDS = [
    ("Remotive", "https://remotive.com/api/remote-jobs"),
    ("Arbeitnow",
     "https://www.arbeitnow.com/api/job-board-api"),
]

# =========================
# PORTAL SEARCH LINKS
# Manual search, not scraping
# =========================

PORTALS = {
    "Naukri": "naukri.com",
    "Indeed": "indeed.com",
    "LinkedIn": "linkedin.com",
    "Internshala": "internshala.com",
    "Glassdoor": "glassdoor.co.in",
    "Foundit": "foundit.in",
    "Shine": "shine.com",
    "Wellfound": "wellfound.com",
    "Cutshort": "cutshort.io",
    "Instahyre": "instahyre.com",
    "Unstop": "unstop.com",
    "Hirist": "hirist.tech",
    "TimesJobs": "timesjobs.com",
    "Freshersworld": "freshersworld.com",
    "Monster": "monster.com",
    "ZipRecruiter": "ziprecruiter.com",
    "Adzuna": "adzuna.in",
    "Jooble": "jooble.org",
    "RemoteOK": "remoteok.com",
    "Remotive": "remotive.com",
    "Y Combinator": "ycombinator.com",
    "HackerRank": "hackerrank.com",
}

SEARCH_TERMS = [
    "software engineer intern",
    "machine learning intern",
    "data science intern",
    "fresher software engineer",
    "AI intern"
]

# =========================
# FILTERS
# =========================

ROLE_PATTERN = re.compile(
    r"\b(software|sde|developer|engineering|engineer|"
    r"machine learning|artificial intelligence|"
    r"data science|data scientist|data engineer|"
    r"backend|frontend|full.stack|research|"
    r"deep learning|nlp|computer vision|ml|ai)\b",
    re.I
)

ENTRY_PATTERN = re.compile(
    r"\b(intern|internship|internships|trainee|"
    r"fresher|freshers|new grad|new graduate|"
    r"graduate|entry.level|early career|"
    r"apprentice|apprenticeship)\b",
    re.I
)

INDIA_PATTERN = re.compile(
    r"\b(india|bengaluru|bangalore|hyderabad|"
    r"pune|noida|gurugram|gurgaon|mumbai|"
    r"chennai|delhi|kolkata|ahmedabad|jaipur|"
    r"lucknow|trivandrum|coimbatore|chandigarh|"
    r"indore|thiruvananthapuram)\b",
    re.I
)

SENIOR_PATTERN = re.compile(
    r"\b(senior|sr|staff|principal|lead|"
    r"manager|director|head|vp)\b",
    re.I
)

# =========================
# STATE MANAGEMENT
# =========================

def load_state():
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            state = json.load(f)

        if not isinstance(state, dict):
            raise ValueError("Invalid state format")

        return state

    except FileNotFoundError:
        return {}


def save_state(state):
    temp = STATE_FILE + ".tmp"

    with open(temp, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)

    os.replace(temp, STATE_FILE)


# =========================
# HTTP FUNCTIONS
# =========================

def get_json(url):

    req = Request(
        url,
        headers={
            "User-Agent": "InternshipMonitor/6.0",
            "Accept": "application/json"
        }
    )

    with urlopen(req, timeout=45) as response:
        return json.load(response)


def clean_text(value):
    value = html.unescape(str(value or ""))
    value = re.sub(r"<[^>]+>", " ", value)
    return " ".join(value.split())


# =========================
# NORMALIZE JOB
# =========================

def make_job(company, title, location,
             description, url, source):

    return {
        "company": clean_text(company),
        "title": clean_text(title),
        "location": clean_text(location),
        "description": clean_text(description),
        "url": str(url or "").strip(),
        "source": source
    }


# =========================
# COMPANY CAREER BOARDS
# =========================

def fetch_company(company, platform, board):

    jobs = []

    if platform == "greenhouse":

        url = (
            "https://boards-api.greenhouse.io/"
            f"v1/boards/{board}/jobs?content=true"
        )

        data = get_json(url)

        for j in data.get("jobs", []):

            jobs.append(make_job(
                company,
                j.get("title"),
                (j.get("location") or {}).get("name"),
                j.get("content"),
                j.get("absolute_url"),
                "Greenhouse"
            ))

    elif platform == "lever":

        url = (
            "https://api.lever.co/v0/postings/"
            f"{board}?mode=json"
        )

        data = get_json(url)

        for j in data:

            categories = j.get("categories") or {}

            jobs.append(make_job(
                company,
                j.get("text"),
                categories.get("location"),
                j.get("descriptionPlain"),
                j.get("hostedUrl"),
                "Lever"
            ))

    elif platform == "ashby":

        url = (
            "https://api.ashbyhq.com/"
            f"posting-api/job-board/{board}"
        )

        data = get_json(url)

        for j in data.get("jobs", []):

            if j.get("isListed") is False:
                continue

            jobs.append(make_job(
                company,
                j.get("title"),
                j.get("location"),
                j.get("descriptionPlain")
                or j.get("descriptionHtml"),
                j.get("jobUrl"),
                "Ashby"
            ))

    else:
        raise ValueError("Unknown platform")

    return jobs


# =========================
# PUBLIC JOB FEEDS
# =========================

def fetch_public_feed(name, url):

    data = get_json(url)
    jobs = []

    if name == "Remotive":

        for j in data.get("jobs", []):

            jobs.append(make_job(
                j.get("company_name"),
                j.get("title"),
                j.get("candidate_required_location"),
                j.get("description"),
                j.get("url"),
                "Remotive"
            ))

    elif name == "Arbeitnow":

        for j in data.get("data", []):

            jobs.append(make_job(
                j.get("company_name"),
                j.get("title"),
                j.get("location"),
                j.get("description"),
                j.get("url"),
                "Arbeitnow"
            ))

    return jobs


# =========================
# JOB CLASSIFICATION
# =========================

def classify_job(job):

    title = job["title"]
    location = job["location"]

    if not ROLE_PATTERN.search(title):
        return "not_technical"

    if not ENTRY_PATTERN.search(title):
        return "not_entry_level"

    if SENIOR_PATTERN.search(title):
        return "senior"

    if not job["url"].startswith("https://"):
        return "missing_url"

    if INDIA_PATTERN.search(location):
        return "india"

    # Worldwide remote jobs need manual verification
    if re.search(
        r"\b(worldwide|anywhere|global)\b",
        location, re.I
    ):
        return "remote_review"

    if re.search(r"\bremote\b", location, re.I):
        return "remote_review"

    return "other_location"


# =========================
# ELIGIBILITY CLUES
# =========================

def extract_details(job):

    text = job["description"]

    stipend = "Not specified"
    ppo = "Not specified"
    graduation = "Verify eligibility"

    match = re.search(
        r"(?:₹|INR|Rs\.?)\s*[\d,]+"
        r"(?:\s*(?:-|–|to)\s*[\d,]+)?",
        text, re.I
    )

    if match:
        stipend = (
            match.group(0)
            + " (verify salary/stipend)"
        )

    if re.search(
        r"\bPPO\b|pre.?placement offer|"
        r"return offer|full.time conversion",
        text, re.I
    ):
        ppo = "Mentioned - verify"

    if re.search(r"\b2027\b", text, re.I):
        graduation = "2027 mentioned - verify"

    return stipend, ppo, graduation


# =========================
# PORTAL SEARCH LINKS
# =========================

def portal_search_links():

    links = []

    for name, domain in PORTALS.items():

        query = (
            f"site:{domain} "
            "(\"software engineer intern\" OR "
            "\"machine learning intern\" OR "
            "\"data science intern\" OR "
            "\"fresher software engineer\") "
            "India"
        )

        url = (
            "https://www.google.com/search?q="
            + quote_plus(query)
        )

        links.append(f"{name}: {url}")

    return links


# =========================
# EMAIL FUNCTION
# =========================

def send_email(subject, body):

    host = os.environ["SMTP_HOST"]
    port = int(os.environ.get("SMTP_PORT", "465"))
    user = os.environ["SMTP_USER"]
    password = os.environ["SMTP_PASSWORD"]
    receiver = os.environ["ALERT_EMAIL"]

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = user
    msg["To"] = receiver
    msg.set_content(body)

    context = ssl.create_default_context()

    with smtplib.SMTP_SSL(
        host, port,
        context=context,
        timeout=60
    ) as server:

        server.login(user, password)
        server.send_message(msg)

    print("EMAIL SENT SUCCESSFULLY", flush=True)


# =========================
# MAIN SCANNER
# =========================

def main():

    print("=" * 50, flush=True)
    print("INTERNSHIP MONITOR V6.0 STARTED",
          flush=True)
    print("=" * 50, flush=True)

    state = load_state()

    all_jobs = []
    errors = []
    source_report = []
    new_jobs = []

    successful = 0

    counts = {
        "india": 0,
        "remote_review": 0,
        "other_location": 0,
        "not_technical": 0,
        "not_entry_level": 0,
        "senior": 0,
        "missing_url": 0
    }

    # =========================
    # COMPANY SCAN
    # =========================

    for company, platform, board in COMPANIES:

        print(f"Scanning: {company}", flush=True)

        try:
            jobs = fetch_company(
                company, platform, board
            )

            all_jobs.extend(jobs)
            successful += 1

            source_report.append(
                f"{company}: {len(jobs)} jobs"
            )

        except Exception as e:

            error = f"{company}: {type(e).__name__}"
            errors.append(error)
            print(error, flush=True)

    # =========================
    # PUBLIC FEED SCAN
    # =========================

    for name, url in PUBLIC_FEEDS:

        print(f"Scanning feed: {name}", flush=True)

        try:
            jobs = fetch_public_feed(name, url)

            all_jobs.extend(jobs)
            successful += 1

            source_report.append(
                f"{name}: {len(jobs)} jobs"
            )

        except Exception as e:

            error = f"{name}: {type(e).__name__}"
            errors.append(error)
            print(error, flush=True)

    # =========================
    # FILTER AND DEDUPLICATE
    # =========================

    current_urls = set()

    for job in all_jobs:

        category = classify_job(job)
        counts[category] += 1

        if category not in ("india", "remote_review"):
            continue

        url = job["url"]

        if url in state or url in current_urls:
            continue

        current_urls.add(url)

        stipend, ppo, graduation = extract_details(job)

        job["stipend"] = stipend
        job["ppo"] = ppo
        job["graduation"] = graduation
        job["category"] = category

        new_jobs.append(job)

        print(
            f"NEW: {job['company']} | "
            f"{job['title']} | {job['location']}",
            flush=True
        )

    # =========================
    # REPORT
    # =========================

    report = [
        "INTERNSHIP MONITOR V6.0 REPORT",
        "=" * 45,
        f"Company boards: {len(COMPANIES)}",
        f"Public feeds: {len(PUBLIC_FEEDS)}",
        f"Sources successful: {successful}",
        f"Total jobs scanned: {len(all_jobs)}",
        f"India matches: {counts['india']}",
        f"Remote - review eligibility: "
        f"{counts['remote_review']}",
        f"Other locations: {counts['other_location']}",
        f"Non-technical: {counts['not_technical']}",
        f"Not entry level: {counts['not_entry_level']}",
        f"Senior roles: {counts['senior']}",
        f"New alerts: {len(new_jobs)}",
        f"Source errors: {len(errors)}"
    ]

    report.append("\nNEW OPPORTUNITIES")
    report.append("=" * 40)

    if not new_jobs:
        report.append("No new matching jobs found.")

    for job in new_jobs:

        report.extend([
            "",
            f"Company: {job['company']}",
            f"Role: {job['title']}",
            f"Location: {job['location']}",
            f"Source: {job['source']}",
            f"Category: {job['category']}",
            f"Stipend: {job['stipend']}",
            f"PPO: {job['ppo']}",
            f"2027: {job['graduation']}",
            f"Apply: {job['url']}"
        ])

    report.append("\nSOURCE REPORT")
    report.extend(source_report)

    if errors:
        report.append("\nSOURCE ERRORS")
        report.extend(errors)

    # Portal links are manual searches, not collected jobs
    report.append("\n20+ PORTAL SEARCH LINKS")
    report.append(
        "Manual search links - not verified vacancies."
    )
    report.extend(portal_search_links())

    body = "\n".join(report)

    print(body, flush=True)

    # =========================
    # EMAIL AND SAVE STATE
    # =========================

    if successful == 0:
        raise RuntimeError("All sources failed")

    if new_jobs or STATUS_EMAIL:

        send_email(
            f"V6 Internship Monitor | "
            f"{len(new_jobs)} New Jobs",
            body
        )

    for job in new_jobs:

        state[job["url"]] = {
            "company": job["company"],
            "title": job["title"]
        }

    save_state(state)

    print("STATE SAVED", flush=True)
    print("V6.0 FINISHED", flush=True)


if __name__ == "__main__":
    main()
