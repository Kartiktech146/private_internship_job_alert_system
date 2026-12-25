import os, json, re, time, smtplib, hashlib, html
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import quote, urljoin, urlparse
from xml.etree import ElementTree as ET
from html.parser import HTMLParser
from email.message import EmailMessage

ROOT=Path(__file__).resolve().parent
STATE=ROOT/'state.json'
COMPANIES='''Infosys|TCS|Wipro|Accenture|Cognizant|Capgemini|HCLTech|Tech Mahindra|LTIMindtree|IBM|Amazon|Microsoft|Google|Meta|Apple|Adobe|NVIDIA|Intel|AMD|Qualcomm|Oracle|SAP|Salesforce|ServiceNow|Atlassian|Zoho|Freshworks|Razorpay|PhonePe|Paytm|Flipkart|Swiggy|Zomato|Meesho|Myntra|Ola|Uber|Airbnb|Stripe|PayPal|Visa|Mastercard|JPMorgan Chase|Goldman Sachs|Morgan Stanley|Deutsche Bank|Barclays|HSBC|Walmart|Target|Tesco|SAP Labs|Dell|HP|Cisco|VMware|Broadcom|Samsung|Sony|Bosch|Siemens|Honeywell|GE Aerospace|General Electric|Philips|Schneider Electric|ABB|Ericsson|Nokia|MediaTek|Texas Instruments|Micron|Arm|Cadence|Synopsys|Applied Materials|KLA|Autodesk|Intuit|Dropbox|Zoom|Twilio|Snowflake|Databricks|MongoDB|Elastic|Confluent|GitHub|GitLab|Red Hat|Canonical|Thoughtworks|Publicis Sapient|Deloitte|EY|PwC|KPMG|Mu Sigma|Fractal Analytics|Tiger Analytics|Tredence|Quantiphi|InMobi|BrowserStack|Postman|Chargebee|Dream11|CRED|Groww|Juspay|Zepto|Blinkit|OYO|Nutanix|Rubrik|Palo Alto Networks|CrowdStrike|Fortinet|Zscaler|Cloudflare|Akamai|F5|Booking.com|Expedia|MakeMyTrip|Naukri|Info Edge|PayU|Fiserv|Fidelity|American Express|Intuit India|Walmart Global Tech'''.split('|')
# Public career pages; add or replace with specific internship search URLs as needed.
PAGES={
'Infosys':'https://career.infosys.com/',
'Amazon':'https://www.amazon.jobs/en/search?base_query=intern&loc_query=India',
'Microsoft':'https://careers.microsoft.com/',
'Google':'https://www.google.com/about/careers/applications/',
'Adobe':'https://careers.adobe.com/',
'Atlassian':'https://www.atlassian.com/company/careers',
'Wipro':'https://careers.wipro.com/',
'TCS':'https://nextstep.tcs.com/',
'Accenture':'https://www.accenture.com/in-en/careers',
'NVIDIA':'https://www.nvidia.com/en-us/about-nvidia/careers/',
'IBM':'https://www.ibm.com/careers',
'Salesforce':'https://careers.salesforce.com/',
'Oracle':'https://www.oracle.com/careers/',
'Flipkart':'https://www.flipkartcareers.com/',
'Intuit':'https://www.intuit.com/careers/',
'Adobe India':'https://careers.adobe.com/us/en/search-results',
}
HEADERS={'User-Agent':'InternshipAlertMonitor/1.0 (personal public page monitor)'}
class Links(HTMLParser):
 def __init__(self): super().__init__(); self.href=None; self.parts=[]; self.links=[]
 def handle_starttag(self,tag,attrs):
  if tag=='a': self.href=dict(attrs).get('href'); self.parts=[]
 def handle_data(self,data):
  if self.href: self.parts.append(data)
 def handle_endtag(self,tag):
  if tag=='a' and self.href:
   self.links.append((' '.join(' '.join(self.parts).split()),self.href)); self.href=None

def fetch(url):
 with urlopen(Request(url,headers=HEADERS),timeout=25) as r: return r.read(4_000_000)
def digest(s): return hashlib.sha256(s.encode()).hexdigest()
def clean(s): return ' '.join(html.unescape(re.sub('<[^>]+>',' ',s)).split())
role=re.compile(r'intern|trainee|apprentice|graduate engineer',re.I)
tech=re.compile(r'software|sde|engineer|developer|data|machine learning|\bai\b|\bml\b|python|technology|computer|technical|cloud|cyber|internship|winternship',re.I)
def relevant(s): return bool(role.search(s) and tech.search(s))
def main():
  if os.getenv('TEST_EMAIL', '').lower() == 'true':
  host = os.environ['SMTP_HOST']
  port = int(os.getenv('SMTP_PORT') or '465')
  user = os.environ['SMTP_USER']
  password = os.environ['SMTP_PASSWORD']
  recipient = os.environ['ALERT_EMAIL']

  msg = EmailMessage()
  msg['Subject'] = 'Internship Alert - Test'
  msg['From'] = user
  msg['To'] = recipient
  msg.set_content('Your internship alert email system is working!')

  if port == 465:
   with smtplib.SMTP_SSL(host, port, timeout=40) as smtp:
    smtp.login(user, password)
    smtp.send_message(msg)
  else:
   with smtplib.SMTP(host, port, timeout=40) as smtp:
    smtp.starttls()
    smtp.login(user, password)
    smtp.send_message(msg)

  print('Test email sent successfully')
  return
 seen=json.loads(STATE.read_text()) if STATE.exists() else {}; new=[]; errors=[]
 def record(key,title,url,source):
  ident=digest(key)
  if ident not in seen:
   seen[ident]=True; new.append((title,url,source))
 for company,url in PAGES.items():
  try:
   p=Links(); p.feed(fetch(url).decode('utf-8','replace'))
   for title,href in p.links:
    link=urljoin(url,href)
    if title and relevant(title) and urlparse(link).scheme in ('http','https'):
     record('page:'+company+':'+link+':'+title,company+' — '+title,link,'Career page')
  except Exception as e: errors.append(company+': '+str(e))
 for company in dict.fromkeys(COMPANIES):
  try:
   q=f'"{company}" (internship OR intern OR winternship) (India OR remote)'
   url='https://news.google.com/rss/search?q='+quote(q)+'&hl=en-IN&gl=IN&ceid=IN:en'
   root=ET.fromstring(fetch(url))
   for item in root.findall('.//item'):
    title=clean(item.findtext('title','')); link=item.findtext('link',''); guid=item.findtext('guid') or link
    if title and link: record('news:'+guid,title,link,'News lead — verify on official careers site')
  except Exception as e: errors.append(company+': '+str(e))
  time.sleep(.15)
 print('New leads:',len(new),'Errors:',len(errors))
 for e in errors: print('ERROR',e)
 if new:
  body='New internship leads (not verified open; check eligibility and official application page):\n\n'+'\n\n'.join(f'{t}\n{u}\n{s}' for t,u,s in new)
  if os.getenv('DRY_RUN')=='1': print(body); return
  host=os.environ['SMTP_HOST']; port=int(os.getenv('SMTP_PORT','465')); user=os.environ['SMTP_USER']; password=os.environ['SMTP_PASSWORD']; recipient=os.environ['ALERT_EMAIL']
  msg=EmailMessage(); msg['Subject']=f'Internship alerts: {len(new)} new leads'; msg['From']=user; msg['To']=recipient; msg.set_content(body)
  if port==465:
   with smtplib.SMTP_SSL(host,port,timeout=40) as smtp: smtp.login(user,password); smtp.send_message(msg)
  else:
   with smtplib.SMTP(host,port,timeout=40) as smtp: smtp.starttls(); smtp.login(user,password); smtp.send_message(msg)
 if os.getenv('DRY_RUN')!='1': STATE.write_text(json.dumps(seen,indent=2))
if __name__=='__main__': main()
