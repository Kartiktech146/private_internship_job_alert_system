import os
import json
import re
import time
import smtplib
import hashlib
import html
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import quote
from xml.etree import ElementTree as ET
from email.message import EmailMessage

ROOT = Path(__file__).resolve().parent
STATE = ROOT / "state.json"

# =========================
# COMPANY DATABASE
# =========================

COMPANIES = {
    "Amazon": "amazon.jobs",
    "Microsoft": "careers.microsoft.com",
    "Google": "google.com",
    "Adobe": "adobe.com",
    "Atlassian": "atlassian.com",
    "NVIDIA": "nvidia.com",
    "Infosys": "infosys.com",
    "TCS": "tcs.com",
    "Wipro": "wipro.com",
    "Accenture": "accenture.com",
    "Flipkart": "flipkart.com",
    "Zoho": "zoho.com",
    "Freshworks": "freshworks.com",
    "Razorpay": "razorpay.com",
    "PhonePe": "phonepe.com",
    "Paytm": "paytm.com",
    "Swiggy": "swiggy.com",
    "Zomato": "zomato.com",
    "Meesho": "meesho.com",
    "Myntra": "myntra.com",
    "IBM": "ibm.com",
    "Oracle": "oracle.com",
    "SAP": "sap.com",
    "Salesforce": "salesforce.com",
    "JPMorgan": "jpmorganchase.com",
    "Goldman Sachs": "goldmansachs.com",
    "Uber": "uber.com",
    "Databricks": "databricks.com",
    "Intuit": "intuit.com",
    "Walmart": "walmart.com",
    "ServiceNow": "servicenow.com",
    "BrowserStack": "browserstack.com",
    "Postman": "postman.com",
    "Groww": "groww.in",
    "PayPal": "paypal.com"
}

# =========================
# FILTERS
# =========================

ROLE = re.compile(
    r"\b(intern|internship|internships|"
    r"interns|winternship)\b", re.I
)

TECH = re.compile(
    r"\b(software|sde|developer|"
    r"machine learning|artificial intelligence|"
    r"ai|ml|data science|data scientist|"
    r"data engineering|python|"
    r"computer science|cloud|"
    r"cybersecurity|engineering)\b", re.I
)

INDIA = re.compile(
    r"\b(india|indian|bengaluru|bangalore|"
    r"hyderabad|pune|noida|gurugram|gurgaon|"
    r"mumbai|chennai|delhi|remote)\b", re.I
)

REJECT = re.compile(
    r"\b(guide|how to|tips|interview questions|"
    r"roadmap|previous year|last date passed|"
    r"success story|recalls|"
    r"course|certification|"
    r"applications closed|hiring closed|"
    r"got internship offers|"
    r"got offers|placement report)\b", re.I
)

PAID = re.compile(
    r"\b(paid|stipend|stipendiary)\b", re.I
)

PPO = re.compile(
    r"\b(ppo|pre[- ]placement offer|"
    r"full[- ]time offer)\b", re.I
)

HEADERS = {
    "User-Agent": "PersonalInternshipMonitor/3.0"
}

# =========================
# HELPER FUNCTIONS
# =========================

def clean(text):
    text = re.sub(r"<[^>]+>", " ", text)
    return " ".join(html.unescape(text).split())


def fetch(url):
    req = Request(url, headers=HEADERS)
    with urlopen(req, timeout=30) as response:
        return response.read(4_000_000)


def company_pattern(company):
    return re.compile(
        r"\b" + re.escape(company) + r"\b", re.I
    )


def relevant(title, description, company):
    text = title + " " + description

    if REJECT.search(title):
        return False

    # Company must actually appear in the title
    if not company_pattern(company).search(title):
        return False

    return bool(
        ROLE.search(title)
        and TECH.search(title)
        and INDIA.search(text)
    )


def priority(text):
    score = 0

    if PAID.search(text):
        score += 3

    if PPO.search(text):
        score += 3

    if re.search(
        r"\b(sde|software engineer|"
        r"software engineering|developer)\b",
        text, re.I
    ):
        score += 4

    if re.search(
        r"\b(machine learning|data science|"
        r"artificial intelligence)\b",
        text, re.I
    ):
        score += 2

    return score


def make_key(title, company):
    # Normalize titles to reduce duplicate alerts
    title = title.lower()
    title = re.sub(r"\s+-\s+[^-]+$", "", title)
    title = re.sub(r"[^a-z0-9 ]", "", title)
    title = " ".join(title.split())

    raw = company.lower() + ":" + title

    return hashlib.sha256(
        raw.encode()
    ).hexdigest()


def priority_label(score):
    if score >= 7:
        return "HIGH"
    if score >= 4:
        return "MEDIUM"
    return "NORMAL"


# =========================
# SEARCH INTERNSHIPS
# =========================

def search_company(company):
    query = (
        f'"{company}" '
        '(intern OR internship) '
        '(India OR remote) '
        '(software OR AI OR ML OR "data science") '
        'when:7d'
    )

    url = (
        "https://news.google.com/rss/search?q="
        + quote(query)
        + "&hl=en-IN&gl=IN&ceid=IN:en"
    )

    root = ET.fromstring(fetch(url))
    results = []

    for item in root.findall(".//item"):
        title = clean(item.findtext("title", ""))
        desc = clean(item.findtext("description", ""))
        link = item.findtext("link", "")

        if not title or not link:
            continue

        if not relevant(title, desc, company):
            continue

        text = title + " " + desc
        score = priority(text)

        results.append({
            "key": make_key(title, company),
            "title": title,
            "company": company,
            "link": link,
            "career_domain": COMPANIES[company],
            "score": score,
            "paid": bool(PAID.search(text)),
            "ppo": bool(PPO.search(text))
        })

    return results


# =========================
# EMAIL FUNCTION
# =========================

def send_email(leads):
    sections = []

    for i, lead in enumerate(leads, 1):
        sections.append(
            f"{i}. {lead['title']}\n"
            f"Company: {lead['company']}\n"
            f"Priority: {priority_label(lead['score'])}\n"
            f"Score: {lead['score']}\n"
            f"Paid keyword: {lead['paid']}\n"
            f"PPO keyword: {lead['ppo']}\n"
            f"Official company website: "
            f"https://{lead['career_domain']}\n"
            f"Source: {lead['link']}\n"
            f"Status: Unverified lead\n"
            f"{'-' * 45}\n"
        )

    body = (
        "INTERNSHIP ALERT SYSTEM V3\n\n"
        "New technical internship opportunities\n\n"
        "Verify eligibility, application deadline, "
        "stipend and PPO on the official website.\n\n"
        + "\n".join(sections)
    )

    if os.getenv("DRY_RUN") == "1":
        print(body)
        return False

    host = os.environ["SMTP_HOST"].strip()
    port = int(os.getenv("SMTP_PORT") or "465")
    user = os.environ["SMTP_USER"].strip()
    password = os.environ["SMTP_PASSWORD"]
    recipient = os.environ["ALERT_EMAIL"].strip()

    msg = EmailMessage()

    msg["Subject"] = (
        f"Internship V3: {len(leads)} new leads"
    )

    msg["From"] = user
    msg["To"] = recipient
    msg.set_content(body)

    if port == 465:
        with smtplib.SMTP_SSL(
            host, port, timeout=40
        ) as smtp:
            smtp.login(user, password)
            smtp.send_message(msg)
    else:
        with smtplib.SMTP(
            host, port, timeout=40
        ) as smtp:
            smtp.starttls()
            smtp.login(user, password)
            smtp.send_message(msg)

    print("Email sent successfully.")
    return True


# =========================
# MAIN FUNCTION
# =========================

def main():
    seen = (
        json.loads(STATE.read_text(encoding="utf-8"))
        if STATE.exists() else {}
    )

    leads = []
    errors = []

    for company in COMPANIES:
        try:
            results = search_company(company)

            for lead in results:
                if lead["key"] not in seen:
                    leads.append(lead)

        except Exception as e:
            errors.append(f"{company}: {e}")

        time.sleep(0.5)

    # Remove duplicate normalized titles
    unique = {
        lead["key"]: lead for lead in leads
    }

    leads = sorted(
        unique.values(),
        key=lambda x: x["score"],
        reverse=True
    )

    print("New relevant leads:", len(leads))
    print("Source errors:", len(errors))

    for error in errors:
        print("ERROR:", error)

    if not leads:
        print("No new relevant leads.")
        return

    # Send only after filtering
    if send_email(leads):

        # Save only after successful email
        for lead in leads:
            seen[lead["key"]] = True

        STATE.write_text(
            json.dumps(seen, indent=2),
            encoding="utf-8"
        )

        print("Alert history saved.")


if __name__ == "__main__":
    main()
