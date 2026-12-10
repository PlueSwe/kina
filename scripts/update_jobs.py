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
SWEDCHAM_JOBS = "https://www.swedcham.cn/jobs"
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

def job_ad_text(html):
    """Extract visible job-ad copy without site navigation and page chrome."""
    soup = BeautifulSoup(html, "html.parser")
    for node in soup.select("script, style, noscript, nav, header, footer, aside, form, button, svg, iframe, [role='navigation']"):
        node.decompose()
    selectors = (
        '[itemprop="description"]', '[class*="job-description"]', '[id*="job-description"]',
        '[class*="job_detail"]', '[class*="job-detail"]', '[id*="job-detail"]',
        '[class*="job-content"]', '[id*="job-content"]',
    )
    for selector in selectors:
        candidates = [node.get_text(" ", strip=True) for node in soup.select(selector)]
        candidates = [text for text in candidates if len(text) >= 80]
        if candidates:
            return max(candidates, key=len)
    for selector in ("article", "main"):
        candidates = [node.get_text(" ", strip=True) for node in soup.select(selector)]
        candidates = [text for text in candidates if len(text) >= 80]
        if candidates:
            return max(candidates, key=len)
    return soup.get_text(" ", strip=True)

def is_chinese_dominant_ad(text):
    """True only when Han characters make up a majority of ad text."""
    han = len(re.findall(r"[\u3400-\u4dbf\u4e00-\u9fff]", text))
    latin = len(re.findall(r"[A-Za-z]", text))
    return han >= 40 and han > latin

def swedish_fit(text):
    t = text.lower()
    required = r"(?:fluent|proficient|native|professional|excellent|full professional)\s+(?:in\s+)?swedish|swedish\s+(?:is\s+)?(?:required|mandatory)|fluency\s+in\s+swedish|swedish\s+language\s+(?:is\s+)?required|瑞典语.{0,12}(?:流利|精通|必须|要求|熟练)|(?:流利|精通|熟练).{0,8}瑞典语"
    optional = r"swedish.{0,35}(?:preferred|a plus|nice to have|merit|advantage)|(?:preferred|a plus|nice to have).{0,35}swedish|swedish is optional|swedish not required|no swedish required|瑞典语.{0,12}(?:优先|加分|可选)"
    if re.search(required, t): return "yes"
    if re.search(optional, t): return "no"
    return "maybe"

def get(url):
    r = requests.get(url, headers=HEADERS, timeout=25)
    r.raise_for_status()
    r.encoding = r.apparent_encoding
    return r.text

def collect_chinajob():
    found = {}
    first_soup = BeautifulSoup(get(CHINAJOB.format(1)), "html.parser")
    page_numbers = [int(a.get_text(strip=True)) for a in first_soup.select('a[href*="p="]') if a.get_text(strip=True).isdigit()]
    last_page = max(page_numbers, default=1)
    if last_page > 200:
        raise RuntimeError(f"ChinaJob pagination unexpectedly reports {last_page} pages; refusing a partial scan")
    for page in range(1, last_page + 1):
        soup = first_soup if page == 1 else BeautifulSoup(get(CHINAJOB.format(page)), "html.parser")
        cards = soup.select(".cj-job-item")
        if not cards:
            if page == 1: raise RuntimeError("ChinaJob markup changed: no job cards")
            raise RuntimeError(f"ChinaJob page {page}/{last_page} has no job cards; refusing to treat a partial scan as complete")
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
            job = {"id":"chinajob-"+ident.group(1),"title":title,"company":company,"role":role_from_title(title),"english":en,"mandarin":cn,"swedish":"maybe","work_mode":"Okänd","published":date_match.group(1) if date_match else "","source":"ChinaJob","url":url}
            # Read original ad text; mark only explicit language requirements.
            try:
                detail_html = get(url)
                detail = job_ad_text(detail_html)
                if is_chinese_dominant_ad(detail):
                    continue
                if CLOSED.search(detail):
                    continue
                job["english"], job["mandarin"] = language_fit(detail)
                job["swedish"] = swedish_fit(detail)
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
    print(f"ChinaJob: scanned all {last_page} Shanghai result pages; {len(found)} eligible IT ads found")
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
            job = {"id":"smartshanghai-"+ident.group(1),"title":title,"company":company,"role":role_from_title(title),"english":"maybe","mandarin":"maybe","swedish":"maybe","work_mode":"Okänd","published":"","source":"SmartShanghai","url":url}
            active = check_curated_job(job)
            if active:
                found[active["id"]] = active
    return found

def collect_swedcham_swedish_jobs():
    """Find recent Shanghai IT ads in SwedCham's public portal that explicitly require Swedish."""
    found = {}
    try:
        first_soup = BeautifulSoup(get(SWEDCHAM_JOBS), "html.parser")
    except requests.RequestException as exc:
        print(f"SwedCham: source unavailable ({exc}); continuing with remaining sources")
        return found
    pages = [int(a.get_text(strip=True)) for a in first_soup.select('a[href*="page="]') if a.get_text(strip=True).isdigit()]
    last_page = max(pages, default=1)
    if last_page > 50:
        raise RuntimeError(f"SwedCham pagination unexpectedly reports {last_page} pages; refusing a partial scan")
    for page in range(1, last_page + 1):
        soup = first_soup if page == 1 else BeautifulSoup(get(f"{SWEDCHAM_JOBS}?page={page}"), "html.parser")
        for a in soup.select('a[href*="/jobs/"]'):
            href = a.get("href", "")
            if not href.startswith("/jobs/") or href == "/jobs": continue
            card_text = ""
            node = a
            for _ in range(8):
                node = node.parent
                if not node: break
                candidate = node.get_text(" ", strip=True)
                if re.search(r"\b(?:\d+\s+(?:hours?|days?|weeks?|months?|years?)\s+ago|today|yesterday)\b", candidate, re.I):
                    card_text = candidate
                    break
            # SwedCham removes job ads one month after publication; old search-index remnants are excluded.
            age = re.search(r"\b(\d+)\s+(hours?|days?|weeks?|months?|years?)\s+ago\b", card_text, re.I)
            if not age and not re.search(r"\b(?:today|yesterday)\b", card_text, re.I): continue
            if age:
                amount, unit = int(age.group(1)), age.group(2).lower()
                age_days = amount / 24 if unit.startswith("hour") else amount if unit.startswith("day") else amount * 7 if unit.startswith("week") else 31
                if age_days > 30: continue
            title = a.get_text(" ", strip=True)
            if not title or not TECH.search(title) or NON_IT.search(title): continue
            url = urljoin("https://www.swedcham.cn", href)
            try:
                detail = BeautifulSoup(get(url), "html.parser").get_text(" ", strip=True)
            except requests.RequestException:
                continue
            if CLOSED.search(detail) or swedish_fit(detail) != "yes": continue
            slug = href.rstrip("/").rsplit("/", 1)[-1]
            evidence = re.search(r"(?:fluent|proficient|native|professional|excellent|full professional)\s+(?:in\s+)?swedish|swedish\s+(?:is\s+)?(?:required|mandatory)|fluency\s+in\s+swedish|swedish\s+language\s+(?:is\s+)?required|瑞典语.{0,12}(?:流利|精通|必须|要求|熟练)|(?:流利|精通|熟练).{0,8}瑞典语", detail, re.I)
            en, cn = language_fit(detail)
            item = {"id":"swedcham-"+slug,"title":title,"company":"SwedCham-listed employer","role":role_from_title(title),"english":en,"mandarin":cn,"swedish":"yes","work_mode":"Okänd","published":"","source":"SwedCham Job Portal","url":url,"application_status":"öppen","checked_at":datetime.now(timezone.utc).date().isoformat(),"language_evidence":("Annonsen anger: " + evidence.group(0).strip()) if evidence else "Annonsen anger svenska som språkkrav.","verification":"Nylig annons på SwedCham Job Portal; originaltexten kräver svenska."}
            found[item["id"]] = item
    print(f"SwedCham: scanned {last_page} job portal pages; {len(found)} recent Shanghai IT ads explicitly require Swedish")
    return found

def last_verified_is_stale(job):
    value = str(job.get("checked_at", ""))[:10]
    try:
        checked = date.fromisoformat(value)
    except ValueError:
        return True
    return date.today() - checked > timedelta(days=14)

def closes_in_future(job):
    try:
        return date.fromisoformat(str(job.get("closes_on", ""))[:10]) >= date.today()
    except ValueError:
        return False

def check_curated_job(job):
    """Keep a curated listing only while its source still appears open.

    Temporary blocks and outages are shown as unknown and retried on the next
    run; unverified listings expire after 14 days. Explicit 404/410 responses
    or closure text remove the listing immediately.
    """
    url = job.get("url", "")
    if not url.startswith("https://"):
        return None
    evidence = str(job.get("language_evidence", "")).lower()
    if "annonsen är på kinesiska" in evidence or "job ad is in chinese" in evidence:
        return None
    try:
        response = requests.get(url, headers=HEADERS, timeout=18, allow_redirects=True)
    except requests.RequestException as exc:
        status = getattr(getattr(exc, "response", None), "status_code", None)
        if status in {404, 410}:
            if job.get("source") == "JobSiteChina" and closes_in_future(job):
                item = dict(job)
                item["application_status"] = "okänd"
                item["verification"] = "JobSiteChina blockerade kontrollen trots att annonsens angivna sista ansökningsdag inte passerat"
                return item
            return None
        if last_verified_is_stale(job):
            return None
        item = dict(job)
        item["application_status"] = "okänd"
        item["verification"] = "Källan kunde inte nås; försöker igen nästa körning"
        return item
    if response.status_code in {404, 410}:
        if job.get("source") == "JobSiteChina" and closes_in_future(job):
            item = dict(job)
            item["application_status"] = "okänd"
            item["verification"] = "JobSiteChina blockerade kontrollen trots att annonsens angivna sista ansökningsdag inte passerat"
            return item
        return None
    text = job_ad_text(response.text)
    if is_chinese_dominant_ad(text):
        return None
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
        item["swedish"] = swedish_fit(text)
    return item

def collect_manual_active(jobs):
    # The independent public and employer listings are checked directly once
    # per scheduled run. A small worker pool avoids bursts against any site.
    for job in jobs:
        job.setdefault("swedish", "maybe")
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
    try:
        feeds.update(collect_smartshanghai())
    except requests.RequestException as exc:
        print(f"SmartShanghai: source unavailable ({exc}); preserving recent saved listings as unverified")
        for job in prior.get("jobs", []):
            if job.get("source") == "SmartShanghai" and not last_verified_is_stale(job):
                item = dict(job)
                item["application_status"] = "okänd"
                item["verification"] = "SmartShanghai-listan svarade inte; annonsen visas tillfälligt som okänd och provas igen nästa körning"
                feeds[item.get("id", item.get("url"))] = item
    feeds.update(collect_swedcham_swedish_jobs())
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


