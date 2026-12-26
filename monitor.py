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

# =========================
# CONFIGURATION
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

ROLE_PATTERN = re.compile(
    r"\b(software|sde|developer|engineering|"
    r"engineer|machine learning|artificial intelligence|"
    r"data science|data scientist|data engineer|"
    r"backend|frontend|full.stack|research|"
    r"deep learning|nlp|computer vision|ml|ai)\b",
    re.IGNORECASE
)

INTERN_PATTERN = re.compile(
    r"\b(intern|internship|internships|trainee)\b",
    re.IGNORECASE
)

INDIA_PATTERN = re.compile(
    r"\b(india|bengaluru|bangalore|hyderabad|"
    r"pune|noida|gurugram|gurgaon|mumbai|"
    r"chennai|delhi|kolkata|ahmedabad|jaipur|"
    r"lucknow|trivandrum|coimbatore|chandigarh|"
    r"indore|thiruvananthapuram)\b",
    re.IGNORECASE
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
            "User-Agent": "InternshipMonitor/5.1",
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

    # Explicit India location
    if INDIA_PATTERN.search(location):
        return "india"

    # Remote roles with explicit India eligibility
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

    # Do not automatically assume global remote
    # means eligible for India.
    if remote:
        return "remote_unconfirmed"

    return "other_location"


# =========================
# STIPEND AND PPO CLUES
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
