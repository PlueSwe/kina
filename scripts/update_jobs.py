import json, re, time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "site" / "jobs.json"
CURATED = ROOT / "curated_jobs.json"
CHINAJOB = "https://www.chinajob.com/job/index.php?l=Shanghai&m=s&p={}"
SMART = "https://www.smartshanghai.com/jobs/list/?page={}"
HEADERS = {"User-Agent": "KinaShanghaiJobs/1.0 (+https://techcareer.se/kina/)"}
TECH = re.compile(r"software|algorithm|data |\bAI\b|devops|cyber|\bSOC\b|digital system|cloud|\bIT\b|robot|scenario test|model training|connectivity", re.I)
NON_IT = re.compile(r"solution manager|voice director|locali[sz]ation|translator|translation evaluator|marketing|sales|business development", re.I)
CLOSED = re.compile(r"sorry,?\s*this ad has expired|this ad has expired|this ad is expired|position has been filled|job is no longer available|no longer accepting applications|job posting is closed|招聘已结束|职位已下线|岗位已关闭|职位已过期", re.I)


def role_from_title(title):
    t = title.lower()
    if re.search(r"it support|it coordinator", t): return "Support / IT-drift"
    if "vsoc" in t or re.search(r"cyber|security", t): return "Cybersäkerhet"
    if "robot" in t and re.search(r"test|software", t): return "Robotik / test"
    if re.search(r"architect|architecture", t): return "Arkitektur"
    if re.search(r"devops|platform|infrastructure", t): return "Plattform / DevOps"
    if "cloud" in t: return "Cloud / plattform"
    if re.search(r"ecu|embedded|system development", t): return "Embedded / system"
    if re.search(r"data|analyst|model training|evaluation", t): return "Data / analys"
    if "test" in t or "qa" in t: return "Test / QA"
    if re.search(r"software|developer|development|connectivity|agent", t): return "Utveckling"
    if "algorithm" in t or re.search(r"\bAI\b", title, re.I): return "AI / algoritmer"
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
                if CLOSED.search(detail):
                    continue
                job["english"], job["mandarin"] = language_fit(detail)
                job["checked_at"] = datetime.now(timezone.utc).date().isoformat()
                job["application_status"] = "öppen"
                job["verification"] = "Annonsens originaltext är åtkomlig och saknar stängningsmarkering"
            except requests.RequestException as exc:
                status = getattr(getattr(exc, "response", None), "status_code", None)
                if status in {404, 410}:
                    continue
                job["application_status"] = "okänd"
                job["verification"] = "Originalannonsen kunde inte nås; listningen provas igen nästa körning"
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
            job = {"id":"smartshanghai-"+ident.group(1),"title":title,"company":company,"role":role_from_title(title),"english":"maybe","mandarin":"maybe","work_mode":"Okänd","published":"","source":"SmartShanghai","url":url}
            active = check_curated_job(job)
            if active:
                found[active["id"]] = active
    return found

def last_verified_is_stale(job):
    value = str(job.get("checked_at", ""))[:10]
    try:
        checked = date.fromisoformat(value)
    except ValueError:
        return True
    return date.today() - checked > timedelta(days=14)

def check_curated_job(job):
    """Keep a curated listing only while its source still appears open.

    Temporary blocks and outages are shown as unknown and retried on the next
    run; unverified listings expire after 14 days. Explicit 404/410 responses
    or closure text remove the listing immediately.
    """
    url = job.get("url", "")
    if not url.startswith("https://"):
        return None
    try:
        response = requests.get(url, headers=HEADERS, timeout=18, allow_redirects=True)
    except requests.RequestException as exc:
        status = getattr(getattr(exc, "response", None), "status_code", None)
        if status in {404, 410}:
            return None
        if last_verified_is_stale(job):
            return None
        item = dict(job)
        item["application_status"] = "okänd"
        item["verification"] = "Källan kunde inte nås; försöker igen nästa körning"
        return item
    if response.status_code in {404, 410}:
        return None
    text = BeautifulSoup(response.text, "html.parser").get_text(" ", strip=True)
    if CLOSED.search(text):
        return None
    item = dict(job)
    item["checked_at"] = datetime.now(timezone.utc).date().isoformat()
    if response.status_code >= 400:
        if last_verified_is_stale(job):
            return None
        item["checked_at"] = job.get("checked_at", "")
        item["application_status"] = "okänd"
        item["verification"] = f"Källan svarade HTTP {response.status_code}; försöker igen nästa körning"
    elif re.search(r"access denied|verify you are human|captcha|sign in to continue|sign in to view this job|log in to continue", text, re.I):
        if last_verified_is_stale(job):
            return None
        item["checked_at"] = job.get("checked_at", "")
        item["application_status"] = "okänd"
        item["verification"] = "Källan kräver inloggning eller blockerar kontrollen; försöker igen nästa körning"
    else:
        item["application_status"] = "öppen"
        item["verification"] = "Källsidan svarar och annonsen saknar stängningsmarkering"
    return item

def collect_manual_active(jobs):
    # The independent public and employer listings are checked directly once
    # per scheduled run. A small worker pool avoids bursts against any site.
    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(check_curated_job, jobs))
    return {job["url"]: job for job in results if job}

def main():
    prior = json.loads(DATA.read_text(encoding="utf-8-sig"))
    curated_data = json.loads(CURATED.read_text(encoding="utf-8-sig")) if CURATED.exists() else {"jobs": []}
    feeds = {}
    # Require both feeds to load before replacing data, so an outage never
    # silently empties the published page.
    feeds.update(collect_chinajob())
    feeds.update(collect_smartshanghai())
    manual = collect_manual_active(curated_data.get("jobs", []))
    if len(feeds) + len(manual) < 8:
        raise RuntimeError(f"Only {len(feeds) + len(manual)} eligible ads found; preserving previous page data")
    previous = {j.get("url"): j for j in prior.get("jobs", [])}
    for job in feeds.values():
        old = previous.get(job.get("url"), {})
        if job.get("role") == "IT / teknik" and old.get("role"):
            job["role"] = old["role"]
        if job.get("work_mode") == "Okänd" and old.get("work_mode"):
            job["work_mode"] = old["work_mode"]
    all_jobs = dict(manual)
    all_jobs.update({j["url"]: j for j in feeds.values()})
    checked_sources = sorted({j.get("source", "Okänd") for j in all_jobs.values()})
    result = {
        "updated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "count": len(all_jobs),
        "sources_checked": checked_sources,
        "jobs": sorted(all_jobs.values(), key=lambda x: (x.get("company", "").lower(), x.get("title", "").lower())),
    }
    DATA.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Updated {len(all_jobs)} open or temporarily unverifiable Shanghai IT ads")


if __name__ == "__main__": main()


