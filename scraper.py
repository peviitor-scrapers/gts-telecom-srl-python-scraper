#!/usr/bin/env python3
"""Scraper pentru GTS TELECOM SRL (CIF 4419886) - peviitor.ro.

Două surse publice, ambele fără autentificare:
  1. API-ul ANOFM (mediere.anofm.ro), filtrat după CIF;
  2. pagina „Roluri disponibile” de pe site-ul firmei (https://www.gts.ro),
     cu dată din JSON-LD ``JobPosting.datePosted``.

La 29.11.2026 niciun job al firmei nu era în peviitor:
``/v1/scraper/jobs/?cif=4419886`` -> 404 și ``/v1/search/?company=GTS%20TELECOM%20SRL``
-> 404. ``anofm_runner.yml`` nu asociază CIF-ul, iar code search în
peviitor-ro / peviitor-scrapers după CIF / firmă / 9to5.ro -> 0 rezultate.

Reguli respectate:
  - numai GET public, fără autentificare;
  - GDPR: nu citim ``contact_name``; folosim doar datele de firmă (office@gts.ro
    și telefonul de firmă apar pe site, dar nu le copiem în joburi);
  - doar joburi create în ultimele 180 de zile;
  - anti-dublare: verificăm URL-urile deja prezente pe CIF în peviitor;
  - ``python scraper.py`` = dry run; ``python scraper.py --upload`` = upload.
"""

import json
import re
import sys
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone

CIF = "4419886"
COMPANY = "GTS TELECOM SRL"
ANOFM_API = (
    "https://mediere.anofm.ro/api/entity/vw_public_job_posting"
    "?rowCount=100&employer_tax_code=" + CIF
)
JOB_URL = "https://mediere.anofm.ro/app/module/mediere/job/"
SITE_LIST = "https://www.gts.ro/ro/roluri-disponibile"
SITE_BASE = "https://www.gts.ro"
PEVIITOR_JOBS_URL = "https://api.peviitor.ro/v1/scraper/jobs/?cif=" + CIF
UPLOAD_URL = "https://api.peviitor.ro/v1/scraper/jobs/upload/"
USER_AGENT = "gts-telecom-srl-python-scraper"
FRESH_DAYS = 180

WORKMODE_BY_REGIME = {
    1: "on-site",
    2: "remote",
    3: "remote",
    4: "hybrid",
    5: "hybrid",
    6: "remote",
}


def fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read().decode("utf-8", "replace")


def clean_location(raw):
    """'Municipiul București > ... > BUCURESTI SECTORUL 5' -> 'București'."""
    value = (raw or "").split(" > ")[-1].strip()
    if value.upper().startswith("BUCURESTI"):
        return "București"
    return value.title() if value.isupper() else value


def parse_day(value):
    """Extrage data (YYYY-MM-DD) din created_at / datePosted."""
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def is_fresh(day, today=None):
    """Jobul trebuie creat în ultimele 180 de zile (și nu în viitor)."""
    today = today or date.today()
    return bool(day and timedelta(days=0) <= today - day <= timedelta(days=FRESH_DAYS))


def anofm_jobs(today=None):
    """Joburile proaspete ale firmei din ANOFM."""
    data = json.loads(fetch(ANOFM_API))
    jobs = []
    for row in data.get("rows", []):
        if row.get("employer_tax_code") != CIF:
            continue
        day = parse_day(row.get("created_at"))
        expiry = parse_day(row.get("job_expiry_date"))
        if not is_fresh(day, today) or (expiry and expiry < (today or date.today())):
            continue
        job = {
            "url": JOB_URL + str(row["id"]),
            "title": row.get("occupation", ""),
            "company": COMPANY,
            "cif": CIF,
            "location": [clean_location(row.get("address_locality_name"))],
            "date": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "status": "scraped",
        }
        workmode = WORKMODE_BY_REGIME.get(row.get("work_regime_id"))
        if workmode:
            job["workmode"] = workmode
        jobs.append(job)
    return jobs


def site_jobs(today=None):
    """Joburile proaspete de pe site, cu date din JSON-LD."""
    html = fetch(SITE_LIST)
    slugs = []
    for match in re.finditer(r'href="(/ro/jobs/[^"]+)"', html):
        if match.group(1) not in slugs:
            slugs.append(match.group(1))

    jobs = []
    for slug in slugs:
        try:
            page = fetch(SITE_BASE + slug)
        except urllib.error.HTTPError as exc:
            # Pagini șterse/blocate (ex. /jobs/telecom-delivery-engineer -> 403).
            print(f"  site: {slug} sarit ({exc.code})")
            continue
        match = re.search(
            r'<script[^>]*type="application/ld\+json"[^>]*>([\s\S]*?)</script>',
            page, re.I)
        if not match:
            continue
        try:
            graph = json.loads(match.group(1)).get("@graph", [])
        except ValueError:
            continue
        posting = next((x for x in graph if x.get("@type") == "JobPosting"), None)
        if not posting:
            continue
        day = parse_day(posting.get("datePosted"))
        if not is_fresh(day, today):
            continue
        address = (posting.get("jobLocation") or {}).get("address", {})
        jobs.append({
            "url": SITE_BASE + slug,
            "title": posting.get("title", ""),
            "company": COMPANY,
            "cif": CIF,
            "location": [clean_location(address.get("addressLocality") or "București")],
            "date": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "status": "scraped",
        })
    return jobs


def existing_urls():
    """URL-uri deja încărcate pe acest CIF (anti-dublare)."""
    try:
        raw = fetch(PEVIITOR_JOBS_URL)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return set()
        raise
    start = min([i for i in (raw.find("["), raw.find("{")) if i >= 0], default=-1)
    if start < 0:
        return set()
    try:
        parsed = json.loads(raw[start:])
    except ValueError:
        return set()
    docs = (parsed if isinstance(parsed, list)
            else (parsed.get("response") or {}).get("docs") or parsed.get("data") or [])
    return {str(doc.get("url")) for doc in docs
            if isinstance(doc, dict) and doc.get("url")}


def upload(jobs):
    body = json.dumps(jobs, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        UPLOAD_URL, data=body, method="POST",
        headers={"Content-Type": "application/json", "User-Agent": USER_AGENT})
    return fetch_response(request)


def fetch_response(request):
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read().decode("utf-8")


def main():
    anofm = anofm_jobs()
    site = site_jobs()
    print(f"ANOFM: {len(anofm)} joburi proaspete | site gts.ro: {len(site)}")
    seen = set()
    jobs = []
    for job in anofm + site:
        if job["url"] in seen:
            continue
        seen.add(job["url"])
        jobs.append(job)

    existing = existing_urls() if "--upload" in sys.argv else set()
    to_send = [job for job in jobs if job["url"] not in existing]

    print(f"Total joburi de trimis: {len(to_send)}")
    print(json.dumps(to_send, indent=2, ensure_ascii=False))

    if "--upload" in sys.argv:
        if to_send:
            print("Uploading...", upload(to_send))
        else:
            print("No new jobs - nothing to upload.")
    else:
        print("DRY RUN - nothing was sent. Run with --upload to send the jobs.")


if __name__ == "__main__":
    main()
