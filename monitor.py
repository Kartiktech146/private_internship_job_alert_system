import os
import json
import re
import time
import smtplib
import ssl
import hashlib
import html
from email.message import EmailMessage
from urllib.request import Request, urlopen

# ==================================
# CONFIGURATION
# ==================================

STATE_FILE = "state.json"
STATUS_EMAIL = True

# Company name, ATS platform, board ID
# Board IDs may change over time.

COMPANIES = [
    ("Airbnb", "greenhouse", "airbnb"),
    ("Stripe", "greenhouse", "stripe"),
    ("Databricks", "greenhouse", "databricks"),
    ("OpenAI", "ashby", "openai"),
    ("Spotify", "lever", "spotify"),
    ("Palantir", "lever", "palantir"),

    ("Figma", "greenhouse", "figma"),
    ("Notion", "ashby", "notion"),
    ("Canva", "greenhouse", "canva"),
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
    ("DoorDash", "greenhouse", "doordash"),
    ("Brex", "greenhouse", "brex"),
    ("Robinhood", "greenhouse", "robinhood"),
    ("Asana", "greenhouse", "asana"),
    ("Samsara", "greenhouse", "samsara"),
    ("Gusto", "greenhouse", "gusto"),
    ("Plaid", "greenhouse", "plaid"),
    ("Rippling", "greenhouse", "rippling"),
    ("Scale AI", "greenhouse", "scaleai"),
    ("Cohere", "ashby", "cohere"),
    ("Perplexity", "ashby", "perplexity"),
    ("Hugging Face", "lever", "huggingface"),
    ("Deepgram", "ashby", "deepgram"),
    ("Cursor", "ashby", "cursor"),
    ("Linear", "ashby", "linear"),
    ("Vercel", "greenhouse", "vercel"),
    ("Postman", "greenhouse", "postman"),
    ("BrowserStack", "greenhouse", "browserstack"),
    ("Razorpay", "greenhouse", "razorpay"),
    ("Meesho", "greenhouse", "meesho"),
    ("PhonePe", "greenhouse", "phonepe"),
    ("Groww", "greenhouse", "groww"),
]

ROLE_KEYWORDS = [
    "software", "sde", "developer",
    "engineering", "engineer",
    "machine learning", "artificial intelligence",
    "data science", "data scientist",
    "data engineer", "backend", "frontend",
    "full stack", "full-stack", "research",
    "computer science", "deep learning",
    "nlp", "computer vision", "ml", "ai"
]

INDIA_LOCATIONS = [
    "india", "bengaluru", "bangalore",
    "hyderabad", "pune", "noida",
    "gurugram", "gurgaon", "mumbai",
    "chennai", "delhi", "kolkata",
    "ahmedabad", "jaipur", "lucknow",
    "trivandrum", "thiruvananthapuram",
    "coimbatore", "chandigarh", "indore"
]

# ==================================
# STATE MANAGEMENT
# ==================================

def load_state():
    try:
        with open(STATE_FILE, "r") as f:
            state = json.load(f)
        return state if isinstance(state, dict) else {}
    except FileNotFoundError:
        return {}


def save_state(state):
    with open(STATE_FILE, "w") as f:
        json.dump(state, f, indent=2)


# ==================================
# FETCH API DATA
# ==================================

def get_json(url):
    request = Request(
        url,
        headers={
            "User-Agent": "InternshipMonitor/5.0",
            "Accept": "application/json"
        }
    )

    with urlopen(request, timeout=45) as response:
        return json.load(response)


def clean_text(value):
    value = html.unescape(value or "")
    value = re.sub(r"<[^>]+>", " ", value)
    return " ".join(value.split())


# ==================================
# FETCH COMPANY JOBS
# ==================================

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
                "title": job.get("title", ""),
                "location": (
                    job.get("location") or {}
                ).get("name", ""),
                "description": clean_text(
                    job.get("content", "")
                ),
                "url": job.get("absolute_url", "")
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
                "title": job.get("text", ""),
                "location": categories.get(
                    "location", ""
                ),
                "description": clean_text(
                    job.get("descriptionPlain", "")
                ),
                "url": job.get("hostedUrl", "")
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
                "title": job.get("title", ""),
                "location": job.get("location", ""),
                "description": clean_text(
                    job.get("descriptionPlain", "")
                    or job.get("descriptionHtml", "")
                ),
                "url": job.get("jobUrl", "")
            })

    return jobs


# ==================================
# INTERNSHIP FILTER
# ==================================

def is_relevant(job):

    title = job["title"].lower()
    location = job["location"].lower()
    description = job["description"].lower()

    internship = re.search(
        r"\b(intern|internship|internships|trainee)\b",
        title
    )

    technical = any(
        re.search(
            r"\b" + re.escape(keyword) + r"\b",
            title
        )
        for keyword in ROLE_KEYWORDS
    )

    india = any(
        keyword in location
        for keyword in INDIA_LOCATIONS
    )

    # Remote roles need explicit India eligibility.
    remote_india = (
        "remote" in location
        and (
            "india" in location
            or re.search(
                r"remote.{0,35}\bindia\b",
                description
            )
            or re.search(
                r"\bindia\b.{0,35}remote",
                description
            )
        )
    )

    return bool(
        internship
        and technical
        and (india or remote_india)
        and job["url"]
    )


# ==================================
# STIPEND AND PPO INFORMATION
# ==================================

def extract_details(description):

    stipend = "Not specified"
    ppo = "Not specified"

    stipend_match = re.search(
        r"(?:₹|INR|Rs\.?)\s*[\d,]+"
        r"(?:\s*(?:-|–|to)\s*[\d,]+)?",
        description,
        re.IGNORECASE
    )

    if stipend_match:
        stipend = stipend_match.group(0)

    if re.search(
        r"\bPPO\b|pre.?placement offer|"
        r"return offer|full.time offer",
        description,
        re.IGNORECASE
    ):
        ppo = "Mentioned in description; verify terms"

    return stipend, ppo


# ==================================
# DUPLICATE PROTECTION
# ==================================

def job_id(job):

    return hashlib.sha256(
        job["url"].encode("utf-8")
    ).hexdigest()


# ==================================
# EMAIL FUNCTION - SSL / TLS
# ==================================

def send_email(subject, body):

    host = os.environ["SMTP_HOST"]
    port = int(os.environ["SMTP_PORT"])
    user = os.environ["SMTP_USER"]
    password = os.environ["SMTP_PASSWORD"]
    receiver = os.environ["ALERT_EMAIL"]

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = user
    message["To"] = receiver
    message.set_content(body)

    context = ssl.create_default_context()

    if port == 465:

        with smtplib.SMTP_SSL(
            host, port, timeout=30,
            context=context
        ) as smtp:

            smtp.login(user, password)
            smtp.send_message(message)

    else:

        with smtplib.SMTP(
            host, port, timeout=30
        ) as smtp:

            smtp.starttls(context=context)
            smtp.login(user, password)
            smtp.send_message(message)

    print("Email sent successfully.")


# ==================================
# MAIN MONITOR
# ==================================

def main():

    state = load_state()
    new_jobs = []
    pending_ids = set()
    errors = []
    total_checked = 0
    successful_sources = 0

    print("Starting V5 Internship Monitor")

    for company, platform, board in COMPANIES:

        try:

            print(f"Checking {company}...")

            jobs = fetch_jobs(
                company, platform, board
            )

            total_checked += len(jobs)
            successful_sources += 1
            matches = 0

            for job in jobs:

                if not is_relevant(job):
                    continue

                matches += 1
                key = job_id(job)

                if key not in state and key not in pending_ids:
                    new_jobs.append(job)
                    pending_ids.add(key)

            print(
                f"{company}: {len(jobs)} jobs checked, "
                f"{matches} relevant"
            )

        except Exception as e:

            errors.append(f"{company}: {e}")
            print(f"Source error: {company}: {e}")

        time.sleep(2)

    print(f"Total jobs checked: {total_checked}")
    print(f"New relevant leads: {len(new_jobs)}")
    print(f"Source errors: {len(errors)}")

    # ==================================
    # NEW INTERNSHIP ALERT
    # ==================================

    if new_jobs:

        body = "New Internship Opportunities\n\n"

        for i, job in enumerate(new_jobs, 1):

            stipend, ppo = extract_details(
                job["description"]
            )

            body += f"{i}. {job['title']}\n"
            body += f"Company: {job['company']}\n"
            body += f"Location: {job['location']}\n"
            body += f"Stipend clue: {stipend}\n"
            body += f"PPO: {ppo}\n"
            body += f"Apply: {job['url']}\n"
            body += "-" * 40 + "\n\n"

        body += (
            "Verify eligibility, stipend and PPO "
            "on the official job page before applying."
        )

        send_email(
            f"Internship Alert - {len(new_jobs)} New Jobs",
            body
        )

        for job in new_jobs:
            state[job_id(job)] = True

        save_state(state)

    # ==================================
    # STATUS REPORT
    # ==================================

    if STATUS_EMAIL:

        status = "Internship Monitor V5 Status\n\n"
        status += f"Sources configured: {len(COMPANIES)}\n"
        status += f"Sources successful: {successful_sources}\n"
        status += f"Total jobs checked: {total_checked}\n"
        status += f"New internships: {len(new_jobs)}\n"
        status += f"Source errors: {len(errors)}\n"

        if errors:
            status += "\nSource error details:\n"
            status += "\n".join(errors)

        if not new_jobs:
            status += (
                "\nNo new matching internships "
                "found in this run."
            )

        send_email(
            "Internship Monitor V5 - Status Report",
            status
        )

    print("Monitor completed.")


if __name__ == "__main__":
    main()
