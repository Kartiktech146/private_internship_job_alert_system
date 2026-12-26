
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

# ==========================================
# V8.0 - SMART INDIA JOB MONITOR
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
# PUBLIC CAREER BOARDS
# ==========================================

GREENHOUSE = {
    "Razorpay": "razorpaysoftwareprivatelimited",
    "Groww": "groww",
    "InMobi": "inmobi",
    "Druva": "druva",
    "Stripe": "stripe",
    "Databricks": "databricks",
    "Cloudflare": "cloudflare",
    "MongoDB": "mongodb",
    "Figma": "figma",
    "Datadog": "datadog",
    "Airbnb": "airbnb",
    "Coinbase": "coinbase",
    "Duolingo": "duolingo",
    "Reddit": "reddit",
    "Dropbox": "dropbox",
}

LEVER = {
    "Wayground": "Wayground",
    "Merkle Science": "merklescience",
    "Weekday": "weekdayworks",
    "Palantir": "palantir",
    "Spotify": "spotify",
}

# ==========================================
# KEYWORDS
# ==========================================

TECH = [
    "software engineer",
    "software engineering",
    "software developer",
    "software development",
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
    "computer vision",
    "nlp",
    "research intern",
    "engineering intern",
    "developer intern",
    "technology analyst",
    "graduate engineer",
]

ENTRY = [
    "intern",
    "internship",
    "trainee",
    "fresher",
    "fresh graduate",
    "new grad",
    "new graduate",
    "graduate",
    "entry level",
    "entry-level",
    "junior",
    "apprentice",
    "apprenticeship",
    "campus",
    "associate software",
]

SENIOR = [
    "senior",
    "sr",
    "staff",
    "principal",
    "lead",
    "manager",
    "director",
    "architect",
    "head of",
    "vice president",
]

INDIA = [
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
    "indore",
    "nagpur",
    "bhubaneswar",
    "coimbatore",
    "trivandrum",
]

PAID = [
    "paid internship",
    "paid intern",
    "stipend",
    "compensation",
    "paid position",
]

PPO = [
    "ppo",
    "pre placement offer",
    "pre-placement offer",
    "return offer",
    "full time offer",
    "full-time offer",
    "conversion opportunity",
]

BATCH = [
    "2027",
    "class of 2027",
    "2027 batch",
]

# ==========================================
# HTTP HELPERS
# ==========================================

def fetch_json(url):
    req = Request(
        url,
        headers={
            "User-Agent": "JobMonitor/8.0",
            "Accept": "application/json"
        }
    )

    with urlopen(req, timeout=45) as response:
        return json.loads(
            response.read().decode("utf-8")
        )


def clean(value):
    value = html.unescape(str(value or ""))
    value = re.sub(r"<[^>]+>", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def has(text, keywords):
    text = text.lower()

    return any(
        re.search(
            r"(?<!\w)" + re.escape(k.lower()) + r"(?!\w)",
            text
        )
        for k in keywords
    )


def make_job(company, title, location,
             url, description, source):

    return {
        "company": company,
        "title": clean(title),
        "location": clean(location),
        "url": str(url or "").strip(),
        "description": clean(description),
        "source": source
    }


# ==========================================
# GREENHOUSE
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
                "Greenhouse"
            )
        )

    return jobs


# ==========================================
# LEVER
# ==========================================

def fetch_lever(company, board):
    url = (
        f"https://api.lever.co/v0/postings/{board}"
        "?mode=json"
    )

    data = fetch_json(url)
    jobs = []

    if not isinstance(data, list):
        raise ValueError("Unexpected Lever response")

    for j in data:
        categories = j.get("categories") or {}

        location = categories.get("location") or ""

        extra_locations = (
            categories.get("allLocations") or []
        )

        location += " | " + " | ".join(extra_locations)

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
                "Lever"
            )
        )

    return jobs


# ==========================================
# PUBLIC REMOTE FEEDS
# ==========================================

def fetch_remotive():
    data = fetch_json(
        "https://remotive.com/api/remote-jobs"
    )

    return [
        make_job(
            j.get("company_name"),
            j.get("title"),
            j.get("candidate_required_location"),
            j.get("url"),
            j.get("description"),
            "Remotive"
        )
        for j in data.get("jobs", [])
    ]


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
                "Arbeitnow"
            )
        )

    return jobs


# ==========================================
# JOB CLASSIFICATION
# ==========================================

def classify(job):
    title = job["title"].lower()
    location = job["location"].lower()
    desc = job["description"].lower()

    if not job["url"]:
        return "missing_url", 0

    if not has(title, TECH):
        return "non_technical", 0

    if has(title, SENIOR):
        return "senior", 0

    if not has(title, ENTRY):
        return "not_entry_level", 0

    india = has(location, INDIA)

    remote = has(
        location,
        ["remote", "worldwide", "anywhere"]
    )

    if not india:
        if remote:
            return "remote_review", 0

        return "other_location", 0

    score = 50

    if has(title, ["intern", "internship"]):
        score += 20

    if has(desc, PAID):
        score += 10

    if has(desc, PPO):
        score += 15

    if has(desc, BATCH):
        score += 15

    if has(
        title,
        ["software engineer", "software developer", "sde"]
    ):
        score += 10

    if has(
        title,
        ["machine learning", "data science", "ai engineer"]
    ):
        score += 5

    return "india_match", score


# ==========================================
# DUPLICATE PROTECTION
# ==========================================

def job_id(job):
    value = (
        job["company"].lower()
        + "|"
        + job["url"].strip()
    )

    return hashlib.sha256(
        value.encode("utf-8")
    ).hexdigest()


def load_state():
    if not os.path.exists(STATE_FILE):
        return set()

    try:
        with open(STATE_FILE, "r") as f:
            data = json.load(f)

        if isinstance(data, list):
            return set(data)

        if isinstance(data, dict):
            for key in [
                "seen_ids", "seen", "sent_ids", "sent"
            ]:
                if isinstance(data.get(key), list):
                    return set(data[key])

    except Exception as e:
        print("State read error:", e)

    return set()


def save_state(seen):
    with open(STATE_FILE, "w") as f:
        json.dump(
            {"seen_ids": sorted(seen)},
            f,
            indent=2
        )


# ==========================================
# EMAIL SYSTEM
# ==========================================

def send_email(subject, body):
    if not EMAIL_ADDRESS or not EMAIL_PASSWORD:
        raise RuntimeError(
            "Missing Gmail credentials in GitHub Secrets"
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

    print("EMAIL SENT SUCCESSFULLY")


# ==========================================
# FORMAT JOB DETAILS
# ==========================================

def format_job(job, number):
    return "\n".join([
        f"\n{number}. {job['title']}",
        f"Company: {job['company']}",
        f"Location: {job['location']}",
        f"Source: {job['source']}",
        f"Priority score: {job.get('score', 0)}",
        f"Apply: {job['url']}",
        "Verify eligibility, stipend and PPO."
    ])


# ==========================================
# MAIN MONITOR
# ==========================================

def main():

    print("=" * 45)
    print("V8.0 SMART INDIA JOB MONITOR")
    print(datetime.now(timezone.utc).isoformat())
    print("=" * 45)

    # Optional email-only test
    if os.getenv("EMAIL_TEST_ONLY", "").lower() == "true":
        send_email(
            "V8.0 - Email Test Successful",
            "Your internship monitor email system is working."
        )
        return

    seen = load_state()

    sources = []

    for company, board in GREENHOUSE.items():
        sources.append(
            (company, fetch_greenhouse, board)
        )

    for company, board in LEVER.items():
        sources.append(
            (company, fetch_lever, board)
        )

    sources.append(("Remotive", fetch_remotive, None))
    sources.append(("Arbeitnow", fetch_arbeitnow, None))

    all_jobs = []
    errors = []
    source_report = []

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
        "missing_url": 0
    }

    india_jobs = []
    remote_jobs = []
    current_ids = set()

    for job in all_jobs:

        jid = job_id(job)

        if jid in current_ids:
            continue

        current_ids.add(jid)

        category, score = classify(job)

        counts[category] += 1

        job["id"] = jid
        job["score"] = score

        if category == "india_match":
            india_jobs.append(job)

        elif category == "remote_review":
            remote_jobs.append(job)

    india_jobs.sort(
        key=lambda j: j["score"],
        reverse=True
    )

    new_jobs = [
        j for j in india_jobs
        if j["id"] not in seen
    ]

    new_remote = [
        j for j in remote_jobs
        if j["id"] not in seen
    ]

    # ======================================
    # DAILY SUMMARY
    # ======================================

    report = [
        "V8.0 - DAILY JOB MONITOR REPORT",
        "=" * 40,
        f"UTC time: {datetime.now(timezone.utc).isoformat()}",
        f"Sources attempted: {len(sources)}",
        f"Sources successful: {len(sources) - len(errors)}",
        f"Source errors: {len(errors)}",
        f"Total jobs scanned: {len(all_jobs)}",
        f"Unique jobs: {len(current_ids)}",
        f"India matches: {counts['india_match']}",
        f"Remote review: {counts['remote_review']}",
        f"Other locations: {counts['other_location']}",
        f"Non-technical: {counts['non_technical']}",
        f"Not entry level: {counts['not_entry_level']}",
        f"Senior roles: {counts['senior']}",
        f"Missing URL: {counts['missing_url']}",
        f"New India alerts: {len(new_jobs)}",
        f"New remote alerts: {len(new_remote)}",
    ]

    summary = "\n".join(report)

    print(summary)

    print("\nSOURCE REPORT")
    print("\n".join(source_report))

    body = [summary]

    # ======================================
    # INDIA OPPORTUNITIES
    # ======================================

    if new_jobs:

        body.append("\nNEW INDIA OPPORTUNITIES")

        for i, job in enumerate(new_jobs, 1):
            body.append(format_job(job, i))

    # ======================================
    # REMOTE OPPORTUNITIES
    # ======================================

    if new_remote:

        body.append(
            "\nREMOTE JOBS - VERIFY INDIA ELIGIBILITY"
        )

        for i, job in enumerate(new_remote[:20], 1):
            body.append(format_job(job, i))

    if not new_jobs and not new_remote:
        body.append(
            "\nNo new matching opportunities found."
        )

    body.append("\nSOURCE REPORT")
    body.extend(source_report)

    body.append(
        "\nNote: Stipend, PPO and 2027 eligibility "
        "must be confirmed on the application page."
    )

    # ======================================
    # ALWAYS SEND EMAIL
    # ======================================

    send_email(
        f"V8.0 Job Report | {len(new_jobs)} new India jobs",
        "\n".join(body)
    )

    # Mark only successfully emailed jobs
    for job in new_jobs:
        seen.add(job["id"])

    for job in new_remote[:20]:
        seen.add(job["id"])

    save_state(seen)

    print("\nV8.0 MONITOR COMPLETED SUCCESSFULLY")


if __name__ == "__main__":
    main()
