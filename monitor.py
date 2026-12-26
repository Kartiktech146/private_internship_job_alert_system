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

COMPANIES = [
    "Amazon", "Microsoft", "Google", "Adobe",
    "Atlassian", "NVIDIA", "Infosys", "TCS",
    "Wipro", "Accenture", "Flipkart", "Zoho",
    "Freshworks", "Razorpay", "PhonePe", "Paytm",
    "Swiggy", "Zomato", "Meesho", "Myntra",
    "IBM", "Oracle", "SAP", "Salesforce",
    "JPMorgan Chase", "Goldman Sachs", "Uber",
    "Databricks", "Intuit", "Walmart",
    "ServiceNow", "Zoho", "BrowserStack",
    "Postman", "Groww", "PayPal"
]

HEADERS = {
    "User-Agent": "PersonalInternshipMonitor/2.0"
}

ROLE = re.compile(
    r"\b(intern|internship|internships|"
    r"winternship|summer intern|"
    r"software engineering intern)\b", re.I
)

TECH = re.compile(
    r"\b(software|sde|developer|development|"
    r"machine learning|artificial intelligence|"
    r"ai|ml|data science|data scientist|"
    r"data analyst|data engineering|"
    r"python|computer science|"
    r"cloud|cybersecurity)\b", re.I
)

REJECT = re.compile(
    r"\b(guide|how to|tips|top \d+|"
    r"best internships|course|certification|"
    r"interview questions|roadmap|"
    r"previous year|last date passed)\b", re.I
)

INDIA = re.compile(
    r"\b(india|indian|bengaluru|bangalore|"
    r"hyderabad|pune|noida|gurugram|gurgaon|"
    r"mumbai|chennai|delhi|remote)\b", re.I
)

PAID = re.compile(
    r"\b(paid|stipend|stipendiary)\b", re.I
)

PPO = re.compile(
    r"\b(ppo|pre[- ]placement offer|"
    r"full[- ]time offer)\b", re.I
)


def clean(text):
    text = re.sub(r"<[^>]+>", " ", text)
    return " ".join(html.unescape(text).split())


def fetch(url):
    req = Request(url, headers=HEADERS)
    with urlopen(req, timeout=30) as response:
        return response.read(4_000_000)


def relevant(title, description):
    text = title + " " + description

    if REJECT.search(title):
        return False

    return bool(
        ROLE.search(title)
        and TECH.search(text)
        and INDIA.search(text)
    )


def priority(text):
    score = 0

    if PAID.search(text):
        score += 2

    if PPO.search(text):
        score += 2

    return score


def main():
    seen = (
        json.loads(STATE.read_text())
        if STATE.exists() else {}
    )

    leads = []
    errors = []

    for company in dict.fromkeys(COMPANIES):
        try:
            query = (
                f'"{company}" '
                '(internship OR intern) '
                '(India OR remote) '
                '(software OR AI OR ML OR "data science")'
            )

            url = (
                "https://news.google.com/rss/search?q="
                + quote(query)
                + "&hl=en-IN&gl=IN&ceid=IN:en"
            )

            root = ET.fromstring(fetch(url))

            for item in root.findall(".//item"):
                title = clean(item.findtext("title", ""))
                desc = clean(item.findtext("description", ""))
                link = item.findtext("link", "")
                guid = item.findtext("guid", "") or link

                if not title or not link:
                    continue

                if not relevant(title, desc):
                    continue

                key = hashlib.sha256(
                    guid.encode()
                ).hexdigest()

                if key in seen:
                    continue

                text = title + " " + desc

                leads.append({
                    "key": key,
                    "title": title,
                    "link": link,
                    "company": company,
                    "score": priority(text),
                    "paid": bool(PAID.search(text)),
                    "ppo": bool(PPO.search(text))
                })

        except Exception as e:
            errors.append(f"{company}: {e}")

        time.sleep(0.3)

    # Remove duplicates across company searches
    unique = {lead["key"]: lead for lead in leads}
    leads = sorted(
        unique.values(),
        key=lambda x: x["score"],
        reverse=True
    )

    print("New relevant leads:", len(leads))
    print("Source errors:", len(errors))

    for error in errors:
        print("ERROR", error)

    if not leads:
        print("No new relevant leads.")
        return

    sections = []

    for i, lead in enumerate(leads, 1):
        sections.append(
            f"{i}. {lead['title']}\n"
            f"Company search: {lead['company']}\n"
            f"Paid mentioned: {lead['paid']}\n"
            f"PPO mentioned: {lead['ppo']}\n"
            f"Link: {lead['link']}\n"
            "Status: Unverified lead\n"
        )

    body = (
        "New technical internship leads\n\n"
        "Check the official website for availability, "
        "eligibility, stipend and PPO.\n\n"
        + "\n".join(sections)
    )

    if os.getenv("DRY_RUN") == "1":
        print(body)
        return

    host = os.environ["SMTP_HOST"].strip()
    port = int(os.getenv("SMTP_PORT") or "465")
    user = os.environ["SMTP_USER"].strip()
    password = os.environ["SMTP_PASSWORD"]
    recipient = os.environ["ALERT_EMAIL"].strip()

    msg = EmailMessage()
    msg["Subject"] = (
        f"Internship V2: {len(leads)} new leads"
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

    # Save only after successful email delivery
    for lead in leads:
        seen[lead["key"]] = True

    STATE.write_text(json.dumps(seen, indent=2))
    print("Email sent successfully.")


if __name__ == "__main__":
    main()
