import os
import json
import re
import html
import hashlib
import smtplib
import urllib.request
from email.message import EmailMessage

STATE_FILE = "state.json"

# Company career boards
COMPANIES = [
    ("Airbnb", "greenhouse", "airbnb"),
    ("Stripe", "greenhouse", "stripe"),
    ("Databricks", "greenhouse", "databricks"),
]

ROLE_PATTERN = (
    r"software|sde|machine learning|"
    r"artificial intelligence|data science|"
    r"data scientist|ai|ml|developer"
)

INTERN_PATTERN = r"intern(ship)?|trainee"


def clean(text):
    text = html.unescape(str(text or ""))
    text = html.unescape(text)
    return re.sub(r"<[^>]+>", " ", text)


def fetch_json(url):
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "InternshipMonitor/4.0"}
    )

    with urllib.request.urlopen(req, timeout=40) as res:
        return json.load(res)


def get_jobs(company, platform, token):

    if platform == "greenhouse":
        url = (
            "https://boards-api.greenhouse.io/v1/"
            f"boards/{token}/jobs?content=true"
        )

        data = fetch_json(url)

        return [
            {
                "company": company,
                "title": j["title"],
                "location": j.get("location", {}).get("name", ""),
                "description": clean(j.get("content")),
                "url": j["absolute_url"]
            }
            for j in data["jobs"]
        ]

    elif platform == "lever":
        url = (
            f"https://api.lever.co/v0/postings/"
            f"{token}?mode=json"
        )

        data = fetch_json(url)

        return [
            {
                "company": company,
                "title": j["text"],
                "location": j.get("categories", {}).get("location", ""),
                "description": clean(j.get("descriptionPlain")),
                "url": j["hostedUrl"]
            }
            for j in data
        ]

    elif platform == "ashby":
        url = (
            "https://api.ashbyhq.com/posting-api/"
            f"job-board/{token}"
        )

        data = fetch_json(url)

        return [
            {
                "company": company,
                "title": j["title"],
                "location": j.get("location", ""),
                "description": clean(j.get("descriptionHtml")),
                "url": j["jobUrl"]
            }
            for j in data["jobs"]
        ]

    raise ValueError("Unsupported platform")


def relevant(job):
    title = job["title"].lower()
    location = job["location"].lower()

    internship = re.search(INTERN_PATTERN, title)
    technical = re.search(
        r"\b(" + ROLE_PATTERN + r")\b", title
    )

    india = re.search(
        r"\bindia\b|bengaluru|bangalore|hyderabad|"
        r"pune|noida|gurugram|gurgaon|mumbai|"
        r"chennai|delhi|kolkata",
        location
    )

    remote = "remote" in location

    return bool(internship and technical and (india or remote))


def job_id(job):
    return hashlib.sha256(
        job["url"].encode()
    ).hexdigest()


def load_state():
    if not os.path.exists(STATE_FILE):
        return {}

    with open(STATE_FILE, "r") as f:
        return json.load(f)


def save_state(state):
    with open(STATE_FILE, "w") as f:
        json.dump(state, f, indent=2)


def send_email(jobs):

    msg = EmailMessage()
    msg["Subject"] = (
        f"Internship Alert: {len(jobs)} New Opportunities"
    )

    msg["From"] = os.environ["SMTP_USER"]
    msg["To"] = os.environ["ALERT_EMAIL"]

    body = "New internship opportunities:\n\n"

    for j in jobs:
        body += f"""
Company: {j['company']}
Role: {j['title']}
Location: {j['location']}
Apply: {j['url']}

"""

    msg.set_content(body)

    with smtplib.SMTP(
        os.environ["SMTP_HOST"],
        int(os.environ["SMTP_PORT"])
    ) as server:
        server.starttls()
        server.login(
            os.environ["SMTP_USER"],
            os.environ["SMTP_PASSWORD"]
        )
        server.send_message(msg)


def main():

    state = load_state()
    new_jobs = []
    errors = 0

    for company, platform, token in COMPANIES:

        try:
            jobs = get_jobs(company, platform, token)

            print(f"{company}: {len(jobs)} jobs scanned")

            for job in jobs:

                key = job_id(job)

                if relevant(job) and key not in state:
                    new_jobs.append(job)
                    state[key] = True

        except Exception as e:
            errors += 1
            print(f"Source error: {company}: {e}")

    print(f"New relevant leads: {len(new_jobs)}")
    print(f"Source errors: {errors}")

    if new_jobs:
        send_email(new_jobs)
        save_state(state)
        print("Email sent successfully.")
    else:
        print("No new relevant leads.")


if __name__ == "__main__":
    main()
