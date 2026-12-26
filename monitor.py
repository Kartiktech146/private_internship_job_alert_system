
import os
import json
import re
import smtplib
import ssl
import html

from email.message import EmailMessage
from urllib.request import Request, urlopen

# =========================
# CONFIGURATION V5.2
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

# =========================
# FILTER PATTERNS
# =========================

ROLE_PATTERN = re.compile(
    r"\b(software|sde|developer|engineering|"
    r"engineer|machine learning|artificial intelligence|"
    r"data science|data scientist|data engineer|"
    r"backend|frontend|full.stack|research|"
    r"deep learning|nlp|computer vision|ml|ai)\b",
    re.I
)

INTERN_PATTERN = re.compile(
    r"\b(intern|internship|internships|trainee)\b",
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

# =========================
# STATE MANAGEMENT
# =========================

def load_state():
    try:
        with open(STATE_FILE, "r") as f:
            state = json.load(f)

        if not isinstance(state, dict):
            raise ValueError("Invalid state format")

        return state

    except FileNotFoundError:
        return {}


def save_state(state):
    with open(STATE_FILE, "w") as f:
        json.dump(state, f, indent=2)


# =========================
# FETCH JSON
# =========================

def get_json(url):
    request = Request(
        url,
        headers={
            "User-Agent": "InternshipMonitor/5.2",
            "Accept": "application/json"
        }
    )

    with urlopen(request, timeout=45) as response:
        return json.load(response)


def clean_text(value):
    value = html.unescape(value or "")
    value = re.sub(r"<[^>]+>", " ", value)
    return " ".join(value.split())


# =========================
# FETCH COMPANY JOBS
# =========================

def fetch_jobs(company, platform, board):

    jobs = []

    if platform == "greenhouse":

        url = (
            "https://boards-api.greenhouse.io/"
            f"v1/boards/{board}/jobs?content=true"
        )

        data = get_json(url)

        for job in data.get("jobs", []):

            jobs.append({
                "company": company,
                "title": job.get("title") or "",
                "location": (
                    job.get("location") or {}
                ).get("name") or "",
                "description": clean_text(
                    job.get("content")
                ),
                "url": job.get("absolute_url") or ""
            })

    elif platform == "lever":

        url = (
            "https://api.lever.co/v0/postings/"
            f"{board}?mode=json"
        )

        data = get_json(url)

        for job in data:

            categories = job.get("categories") or {}

            jobs.append({
                "company": company,
                "title": job.get("text") or "",
                "location": categories.get(
                    "location"
                ) or "",
                "description": clean_text(
                    job.get("descriptionPlain")
                ),
                "url": job.get("hostedUrl") or ""
            })

    elif platform == "ashby":

        url = (
            "https://api.ashbyhq.com/"
            f"posting-api/job-board/{board}"
        )

        data = get_json(url)

        for job in data.get("jobs", []):

            if job.get("isListed") is False:
                continue

            jobs.append({
                "company": company,
                "title": job.get("title") or "",
                "location": job.get("location") or "",
                "description": clean_text(
                    job.get("descriptionPlain")
                    or job.get("descriptionHtml")
                ),
                "url": job.get("jobUrl") or ""
            })

    else:
        raise ValueError("Unknown platform")

    return jobs


# =========================
# DIAGNOSTIC FILTER
# =========================

def classify_job(job):

    title = job["title"]
    location = job["location"]
    description = job["description"]

    is_intern = bool(INTERN_PATTERN.search(title))
    is_technical = bool(ROLE_PATTERN.search(title))

    if not is_intern or not is_technical:
        return "not_technical_intern"

    if not job["url"]:
        return "missing_url"

    if INDIA_PATTERN.search(location):
        return "india"

    remote = bool(
        re.search(r"\bremote\b", location, re.I)
    )

    india_remote = bool(
        re.search(
            r"\bremote\s*[-–,:/()]?\s*india\b"
            r"|\bindia\s*[-–,:/()]?\s*remote\b"
            r"|\bremote (?:within|in|from) india\b",
            description,
            re.I
        )
    )

    if remote and india_remote:
        return "remote_india"

    if remote:
        return "remote_unconfirmed"

    return "other_location"


# =========================
# STIPEND AND PPO
# =========================

def extract_details(description):

    stipend = "Not specified"
    ppo = "Not specified"

    match = re.search(
        r"(?:₹|INR|Rs\.?)\s*[\d,]+"
        r"(?:\s*(?:-|–|to)\s*[\d,]+)?",
        description,
        re.I
    )

    if match:
        stipend = match.group(0)

    if re.search(
        r"\bPPO\b|pre.?placement offer|"
        r"return offer|full.time conversion",
        description,
        re.I
    ):
        ppo = "Mentioned - verify eligibility"

    return stipend, ppo


# =========================
# EMAIL FUNCTION
# =========================

def send_email(subject, body):

    host = os.environ["SMTP_HOST"]
    port = int(os.environ.get("SMTP_PORT", "465"))
    user = os.environ["SMTP_USER"]
    password = os.environ["SMTP_PASSWORD"]
    receiver = os.environ["ALERT_EMAIL"]

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = user
    message["To"] = receiver
    message.set_content(body)

    context = ssl.create_default_context()

    with smtplib.SMTP_SSL(
        host, port, context=context, timeout=60
    ) as server:

        server.login(user, password)
        server.send_message(message)

    print("Email sent successfully.", flush=True)


# =========================
# MAIN FUNCTION
# =========================

def main():

    print("=" * 50, flush=True)
    print("INTERNSHIP MONITOR V5.2 STARTED", flush=True)
    print("=" * 50, flush=True)

    state = load_state()

    counts = {
        "total": 0,
        "india": 0,
        "remote_india": 0,
        "remote_unconfirmed": 0,
        "other_location": 0,
        "missing_url": 0,
        "not_technical_intern": 0
    }

    errors = []
    new_leads = []
    successful = 0

    for company, platform, board in COMPANIES:

        print(f"Scanning: {company}", flush=True)

        try:
            jobs = fetch_jobs(company, platform, board)
            successful += 1

        except Exception as e:
            error = f"{company}: {e}"
            errors.append(error)
            print(f"SOURCE ERROR: {error}", flush=True)
            continue

        print(f"Jobs found: {len(jobs)}", flush=True)

        for job in jobs:

            counts["total"] += 1

            category = classify_job(job)
            counts[category] += 1

            if category not in ("india", "remote_india"):
                continue

            job_id = job["url"]

            if job_id in state:
                continue

            stipend, ppo = extract_details(
                job["description"]
            )

            job["stipend"] = stipend
            job["ppo"] = ppo
            job["category"] = category

            new_leads.append(job)

            print(
                f"NEW MATCH: {company} | "
                f"{job['title']} | {job['location']}",
                flush=True
            )

    # =========================
    # DIAGNOSTIC REPORT
    # =========================

    report = [
        "INTERNSHIP MONITOR V5.2 REPORT",
        "=" * 40,
        f"Companies configured: {len(COMPANIES)}",
        f"Companies scanned: {successful}",
        f"Total jobs scanned: {counts['total']}",
        f"India internships: {counts['india']}",
        f"Remote India: {counts['remote_india']}",
        f"Remote unconfirmed: {counts['remote_unconfirmed']}",
        f"Other locations: {counts['other_location']}",
        f"Missing URL: {counts['missing_url']}",
        f"Non-matching titles: {counts['not_technical_intern']}",
        f"New relevant leads: {len(new_leads)}",
        f"Source errors: {len(errors)}",
    ]

    if errors:
        report.append("\nSOURCE ERRORS:")
        report.extend(errors)

    if new_leads:
        report.append("\nNEW INTERNSHIPS:")

        for job in new_leads:

            report.extend([
                "",
                f"Company: {job['company']}",
                f"Role: {job['title']}",
                f"Location: {job['location']}",
                f"Stipend: {job['stipend']}",
                f"PPO: {job['ppo']}",
                f"Apply: {job['url']}"
            ])

    body = "\n".join(report)

    print("\n" + body, flush=True)

    # =========================
    # SEND NOTIFICATION
    # =========================

    if new_leads or STATUS_EMAIL:

        try:
            send_email(
                f"Internship Monitor V5.2 | "
                f"{len(new_leads)} New Leads",
                body
            )

        except Exception as e:
            print(f"EMAIL ERROR: {e}", flush=True)
            raise

    # Mark as seen only after successful notification.
    for job in new_leads:
        state[job["url"]] = {
            "company": job["company"],
            "title": job["title"]
        }

    save_state(state)

    print("State saved successfully.", flush=True)
    print("MONITOR FINISHED", flush=True)

    if successful == 0:
        raise RuntimeError("All company sources failed")


# =========================
# PROGRAM ENTRY POINT
# =========================

if __name__ == "__main__":
    main()
