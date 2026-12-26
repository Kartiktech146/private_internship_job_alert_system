import os, json, re, time, smtplib, hashlib, html
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import quote, urljoin, urlparse
from xml.etree import ElementTree as ET
from html.parser import HTMLParser
from email.message import EmailMessage

ROOT = Path(__file__).resolve().parent
STATE = ROOT / "state.json"

COMPANIES = """
Infosys|TCS|Wipro|Accenture|Cognizant|Capgemini|HCLTech|
Tech Mahindra|LTIMindtree|IBM|Amazon|Microsoft|Google|
Meta|Apple|Adobe|NVIDIA|Intel|AMD|Qualcomm|Oracle|SAP|
Salesforce|ServiceNow|Atlassian|Zoho|Freshworks|Razorpay|
PhonePe|Paytm|Flipkart|Swiggy|Zomato|Meesho|Myntra|
Uber|Airbnb|Stripe|PayPal|Visa|Mastercard|JPMorgan Chase|
Goldman Sachs|Morgan Stanley|Deutsche Bank|Barclays|HSBC|
Walmart|Dell|Cisco|Samsung|Bosch|Siemens|Honeywell|
Intuit|Dropbox|Twilio|Snowflake|Databricks|MongoDB|
GitHub|GitLab|Red Hat|Canonical|Thoughtworks|
Deloitte|EY|PwC|KPMG|Fractal Analytics|Tredence|
Quantiphi|InMobi|BrowserStack|Postman|Chargebee|
Groww|Juspay|Nutanix|Rubrik|Cloudflare
""".replace("\n", "").split("|")

# Public career pages. Some sites may block automated access.
PAGES = {
    "Amazon": "https://www.amazon.jobs/en/search?base_query=intern&loc_query=India",
    "Microsoft": "https://careers.microsoft.com/",
    "Google": "https://www.google.com/about/careers/applications/",
    "Adobe": "https://careers.adobe.com/",
    "Atlassian": "https://www.atlassian.com/company/careers",
    "Infosys": "https://career.infosys.com/",
    "TCS": "https://nextstep.tcs.com/",
    "IBM": "https://www.ibm.com/careers",
    "NVIDIA": "https://www.nvidia.com/en-us/about-nvidia/careers/",
}

HEADERS = {
    "User-Agent": "InternshipAlertMonitor/2.0"
}

ROLE = re.compile(
    r"\b(intern|interns|internship|internships|winternship|"
    r"summer internship|winter internship|apprentice|apprenticeship)\b",
    re.I
)

TECH = re.compile(
    r"\b(software|sde|developer|engineering|data science|"
    r"data scientist|data analyst|data analytics|machine learning|"
    r"artificial intelligence|ai|ml|python|cybersecurity|"
    r"cyber security|cloud|computer science|technology|"
    r"technical|coding|backend|frontend|full stack)\b",
    re.I
)

EXCLUDE = re.compile(
    r"\b(senior citizen|sales intern|marketing intern|"
    r"hr intern|human resources intern|finance intern|"
    r"internship scam|internship fraud)\b",
    re.I
)

def relevant(title):
    return bool(
        ROLE.search(title)
        and TECH.search(title)
        and not EXCLUDE.search(title)
    )

def clean(s):
    return " ".join(
        html.unescape(re.sub(r"<[^>]+>", " ", s)).split()
    )

def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()

def fetch(url):
    req = Request(url, headers=HEADERS)
    with urlopen(req, timeout=20) as response:
        return response.read(4_000_000)

class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.href = None
        self.parts = []
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.href = dict(attrs).get("href")
            self.parts = []

    def handle_data(self, data):
        if self.href:
            self.parts.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self.href:
            title = " ".join(" ".join(self.parts).split())
            self.links.append((title, self.href))
            self.href = None

def send_email(subject, body):
    host = os.environ["SMTP_HOST"]
    port = int(os.getenv("SMTP_PORT") or "465")
    user = os.environ["SMTP_USER"]
    password = os.environ["SMTP_PASSWORD"]
    recipient = os.environ["ALERT_EMAIL"]

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = user
    msg["To"] = recipient
    msg.set_content(body)

    if port == 465:
        with smtplib.SMTP_SSL(host, port, timeout=40) as smtp:
            smtp.login(user, password)
            smtp.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=40) as smtp:
            smtp.starttls()
            smtp.login(user, password)
            smtp.send_message(msg)

    print("Email sent successfully")

def main():
    if os.getenv("TEST_EMAIL", "").lower() == "true":
        send_email(
            "Internship Alert - Test",
            "Your internship alert email system is working!"
        )
        return

    seen = json.loads(STATE.read_text()) if STATE.exists() else {}
    new = []
    errors = []

    def record(key, title, url, source):
        ident = digest(key)
        if ident not in seen:
            seen[ident] = True
            new.append((title, url, source))

    # Check official career pages
    for company, url in PAGES.items():
        try:
            parser = Links()
            parser.feed(fetch(url).decode("utf-8", "replace"))

            for title, href in parser.links:
                link = urljoin(url, href)

                if (
                    relevant(title)
                    and urlparse(link).scheme in ("http", "https")
                ):
                    record(
                        "page:" + company + ":" + link,
                        company + " — " + title,
                        link,
                        "Career page"
                    )

        except Exception as e:
            errors.append(company + ": " + str(e))

    # Search news for relevant technical internships
    for company in dict.fromkeys(COMPANIES):
        try:
            query = (
                f'"{company}" '
                '(internship OR intern OR winternship) '
                '(India OR remote) '
                '(software OR "machine learning" OR '
                '"data science" OR developer OR engineering) '
                'when:7d'
            )

            url = (
                "https://news.google.com/rss/search?q="
                + quote(query)
                + "&hl=en-IN&gl=IN&ceid=IN:en"
            )

            root = ET.fromstring(fetch(url))

            for item in root.findall(".//item"):
                title = clean(item.findtext("title", ""))
                link = item.findtext("link", "")
                guid = item.findtext("guid") or link

                if title and link and relevant(title):
                    record(
                        "news:" + guid,
                        title,
                        link,
                        "News lead — verify on official site"
                    )

        except Exception as e:
            errors.append(company + ": " + str(e))

        time.sleep(0.2)

    print("New relevant leads:", len(new))
    print("Source errors:", len(errors))

    for error in errors:
        print("ERROR:", error)

    if new:
        body = (
            "New technical internship leads\n"
            "Check eligibility, stipend, PPO and application status "
            "on the official company website.\n\n"
        )

        body += "\n\n".join(
            f"{title}\n{url}\n{source}"
            for title, url, source in new
        )

        send_email(
            f"Internship alerts: {len(new)} new leads",
            body
        )
    else:
        print("No new relevant leads. Email not sent.")

    # Save only after successful email delivery
    STATE.write_text(json.dumps(seen, indent=2))

if __name__ == "__main__":
    main()
