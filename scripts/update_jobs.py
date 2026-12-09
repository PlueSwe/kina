import json, re, sys, time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "site" / "jobs.json"
CHINAJOB = "https://www.chinajob.com/job/index.php?l=Shanghai&m=s&p={}"
SMART = "https://www.smartshanghai.com/jobs/list/?page={}"
HEADERS = {"User-Agent": "KinaShanghaiJobs/1.0 (+https://techcareer.se/kina/)"}
TECH = re.compile(r"software|algorithm|data |\bAI\b|devops|cyber|\bSOC\b|digital system|cloud|\bIT\b|robot|scenario test|model training|connectivity", re.I)
NON_IT = re.compile(r"solution manager|voice director|locali[sz]ation|translator|translation evaluator|marketing|sales|business development", re.I)

def role_from_title(title):
    t = title.lower()
    if re.search(r"devops|cloud|platform|infrastructure", t): return "Plattform / DevOps"
    if re.search(r"cyber|security|\bsoc\b", t): return "Cybersäkerhet"
    if re.search(r"data|analyst|model training|evaluation", t): return "Data / analys"
    if re.search(r"test|\bqa\b", t): return "Test / QA"
    if re.search(r"robot|algorithm|\bai\b", t): return "AI / algoritmer"
    if re.search(r"it support|it coordinator", t): return "Support / IT-drift"
    if re.search(r"software|developer|development|connectivity", t): return "Utveckling"
    return "IT / teknik"

def language_fit(text):
    t = text.lower()
    en = "yes" if re.search(r"(fluent|proficient|excellent|strong).{0,30}english|english.{0,30}(required|fluent|proficient)|native english", t) else "maybe"
    cn = "yes" if re.search(r"(fluent|proficient|native).{0,30}(mandarin|chinese)|(?:mandarin|chinese).{0,30}(required|fluent|proficient)|普通话.{0,20}(流利|必须|熟练)", t) else ("no" if re.search(r"mandarin.{0,30}(not required|not necessary)|chinese.{0,30}(not required|not necessary)", t) else "maybe")
    return en, cn

def get(url):
    r = requests.get(url, headers=HEADERS, timeout=25)
    r.raise_for_status()
    r.encoding = r.apparent_encoding
    return r.text

def collect_chinajob():
    found = {}
    for page in range(1, 13):
        html = get(CHINAJOB.format(page))
        soup = BeautifulSoup(html, "html.parser")
        cards = soup.select(".cj-job-item")
        if not cards:
            if page == 1: raise RuntimeError("ChinaJob markup changed: no job cards")
            break
        for card in cards:
            title_el = card.select_one(".job-title")
            main = card.select_one(".cj-job-item-left[onclick]")
            if not title_el or not main: continue
            title = title_el.get_text(" ", strip=True)
            if not TECH.search(title) or NON_IT.search(title): continue
            post = card.select_one(".job-post")
            company = post.get_text(" ", strip=True).split(" by ", 1)[-1] if post else "ChinaJob"
            loc = card.select_one(".cj-icon-location")
            loc_text = loc.parent.get_text(" ", strip=True) if loc and loc.parent else ""
            if "shanghai" not in loc_text.lower(): continue
            m = re.search(r"location\.href=['\"]([^'\"]+)", main.get("onclick", ""))
            if not m: continue
            url = urljoin("https://www.chinajob.com", m.group(1))
            ident = re.search(r"jobid=([^&]+)", url)
            if not ident: continue
            date_match = re.search(r"Posted on ([A-Z][a-z]+ \d{1,2}, \d{4})", post.get_text(" ", strip=True) if post else "")
            en, cn = language_fit(title)
            job = {"id":"chinajob-"+ident.group(1),"title":title,"company":company,"role":role_from_title(title),"english":en,"mandarin":cn,"work_mode":"Okänd","published":date_match.group(1) if date_match else "","source":"ChinaJob","url":url}
            # Read original ad text; mark only explicit language requirements.
            try:
                detail = BeautifulSoup(get(url), "html.parser").get_text(" ", strip=True)
                job["english"], job["mandarin"] = language_fit(detail)
            except requests.RequestException:
                pass
            found[job["id"]] = job
        time.sleep(0.25)
    return found

def collect_smartshanghai():
    found = {}
    for page in range(1, 4):
        soup = BeautifulSoup(get(SMART.format(page)), "html.parser")
        for a in soup.select('a[href*="/jobs/it-and-web/"]'):
            card_text = a.get_text(" ", strip=True)
            title = re.split(r"\s+(?:Full time|Part time|Freelance|Intern)\s+at\s+", card_text, maxsplit=1, flags=re.I)[0].strip()
            company_match = re.search(r"\b(?:Full time|Part time|Freelance|Intern)\s+at\s+(.+?)\s+Posted\b", card_text, re.I)
            company = company_match.group(1).strip() if company_match else "Se originalannons"
            if not title or not TECH.search(title) or NON_IT.search(title): continue
            url = urljoin("https://www.smartshanghai.com", a.get("href", ""))
            ident = re.search(r"/(\d+)$", url)
            if not ident: continue
            found["smartshanghai-"+ident.group(1)] = {"id":"smartshanghai-"+ident.group(1),"title":title,"company":company,"role":role_from_title(title),"english":"maybe","mandarin":"maybe","work_mode":"Okänd","published":"","source":"SmartShanghai","url":url}
    return found

def main():
    prior = json.loads(DATA.read_text(encoding="utf-8-sig"))
    found = {}
    # Each public source must load successfully before replacing the list, so an outage never empties the page.
    found.update(collect_chinajob())
    found.update(collect_smartshanghai())
    if len(found) < 8:
        raise RuntimeError(f"Only {len(found)} eligible ads found; preserving previous page data")
    previous = {j.get("id"): j for j in prior.get("jobs", [])}
    # Keep manually verified records from independent sources when the two public
    # feeds refresh. They must not disappear merely because those feeds do not
    # contain them. A maintainer removes them after checking that the source has
    # closed the original listing.
    automatic_sources = {"ChinaJob", "SmartShanghai"}
    for job in previous.values():
        if job.get("source") not in automatic_sources:
            found.setdefault(job.get("id"), job)
    # Keep manual records until the corresponding automated source sees them or confirms closure.
    for job in found.values():
        old = previous.get(job["id"], {})
        if job.get("role") == "IT / teknik" and old.get("role"):
            job["role"] = old["role"]
        if job.get("work_mode") == "Okänd" and old.get("work_mode"):
            job["work_mode"] = old["work_mode"]
    result = {"updated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),"count":len(found),"sources_checked":["ChinaJob Shanghai listings","SmartShanghai Jobs"],"jobs":sorted(found.values(),key=lambda x:(x.get("company","").lower(),x.get("title","").lower()))}
    DATA.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(f"Updated {len(found)} open Shanghai IT ads")

if __name__ == "__main__": main()


