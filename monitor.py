import os
import json
import re
import time
import smtplib
import hashlib
import html
from email.message import EmailMessage
from urllib.request import Request, urlopen

# =========================
# CONFIGURATION
# =========================

STATE_FILE = "state.json"

STATUS_EMAIL = True

COMPANIES = [
    ("Airbnb", "greenhouse", "airbnb"),
    ("Stripe", "greenhouse", "stripe"),
    ("Databricks", "greenhouse", "databricks"),
    ("Atlassian", "greenhouse", "atlassian"),
    ("Spotify", "lever", "spotify"),
    ("Palantir", "lever", "palantir"),
    ("OpenAI", "ashby", "openai"),
]

ROLE_KEYWORDS = [
    "software",
    "sde",
    "developer",
    "engineering",
    "machine learning",
    "artificial intelligence",
    "data science",
    "data scientist",
    "data engineer",
    "backend",
    "frontend",
    "full stack",
    "research"
]

LOCATION_KEYWORDS = [
    "india",
    "bengaluru",
    "bangalore",
    "hyderabad",
    "pune",
    "noida",
    "gurugram",
    "gurgaon",
    "mumbai",
    "chennai",
    "delhi"
]

# =========================
# LOAD AND SAVE STATE
# =========================

def load_state():
    try:
        with open(STATE_FILE, "r") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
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
            "User-Agent": "InternshipMonitor/4.0",
            "Accept": "application/json"
        }
    )

    with urlopen(request, timeout=45) as response:
        return json.load(response)


def clean_text(text):
    text = html.unescape(text or "")
    text = re.sub(r"<[^>]+>", " ", text)
    return " ".join(text.split())


# =========================
# COMPANY JOB SOURCES
# =========================

def fetch_jobs(company, platform, board):

    jobs = []

    if platform == "greenhouse":

        url = (
            f"https://boards-api.greenhouse.io/"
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
            f"https://api.lever.co/v0/postings/"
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
            f"https://api.ashbyhq.com/"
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


# =========================
# FILTER INTERNSHIPS
# =========================

def is_relevant(job):

    title = job["title"].lower()
    location = job["location"].lower()

    internship = re.search(
        r"\bintern(ship)?\b",
        title
    )

    technical = any(
        keyword in title
        for keyword in ROLE_KEYWORDS
    )

    india = any(
        keyword in location
        for keyword in LOCATION_KEYWORDS
    )

    return bool(
        internship
        and technical
        and india
        and job["url"]
    )


# =========================
# DUPLICATE PROTECTION
# =========================

def job_id(job):

    return hashlib.sha256(
        job["url"].encode("utf-8")
    ).hexdigest()


# =========================
# EMAIL FUNCTION
# =========================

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

    if port == 465:
        with smtplib.SMTP_SSL(host, port, timeout=30) as smtp:
            smtp.login(user, password)
            smtp.send_message(message)
    else:
        with smtplib.SMTP(host, port, timeout=30) as smtp:
            smtp.starttls()
            smtp.login(user, password)
            smtp.send_message(message)

    print("Email sent successfully.")


# =========================
# MAIN MONITOR
# =========================

def main():

    state = load_state()

    new_jobs = []
    errors = []
    total_checked = 0

    print("Starting V4 Internship Monitor")

    for company, platform, board in COMPANIES:

        try:

            print(f"Checking {company}...")

            jobs = fetch_jobs(
                company, platform, board
            )

            total_checked += len(jobs)

            matches = 0

            for job in jobs:

                if not is_relevant(job):
                    continue

                matches += 1

                key = job_id(job)

                if key not in state:

                    new_jobs.append(job)

            print(
                f"{company}: "
                f"{len(jobs)} jobs checked, "
                f"{matches} relevant"
            )

        except Exception as e:

            errors.append(
                f"{company}: {str(e)}"
            )

            print(f"Source error: {company}: {e}")

        time.sleep(2)

    print(f"Total jobs checked: {total_checked}")
    print(f"New relevant leads: {len(new_jobs)}")
    print(f"Source errors: {len(errors)}")

    # =========================
    # SEND NEW JOB ALERT
    # =========================

    if new_jobs:

        body = "New Internship Opportunities\n"
        body += "=" * 35 + "\n\n"

        for i, job in enumerate(new_jobs, 1):

            body += f"{i}. {job['title']}\n"
            body += f"Company: {job['company']}\n"
            body += f"Location: {job['location']}\n"
            body += f"Apply: {job['url']}\n"
            body += "-" * 35 + "\n\n"

        send_email(
            f"Internship Alert - {len(new_jobs)} New Jobs",
            body
        )

        # Save only after email succeeds

        for job in new_jobs:

            state[job_id(job)] = True

        save_state(state)

    # =========================
    # STATUS EMAIL
    # =========================

    if STATUS_EMAIL:

        status = (
            "Internship Monitor V4 Status\n\n"
            f"Companies checked: {len(COMPANIES)}\n"
            f"Total jobs checked: {total_checked}\n"
            f"New internships: {len(new_jobs)}\n"
            f"Source errors: {len(errors)}\n"
        )

        if errors:

            status += "\nSource error details:\n"
            status += "\n".join(errors)

        if not new_jobs:

            status += (
                "\nNo new matching internships "
                "found in this run."
            )

        send_email(
            "Internship Monitor - Status Report",
            status
        )

    print("Monitor completed.")


if __name__ == "__main__":
    main()
