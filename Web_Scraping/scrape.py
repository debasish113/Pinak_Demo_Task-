import ssl
import certifi

ssl._create_default_https_context = ssl._create_unverified_context

# scrape_ibps.py
import requests
from bs4 import BeautifulSoup
import pandas as pd
from urllib.parse import urljoin
import re
from datetime import datetime
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# 1) put the IBPS careers / recruitment URL here
BASE_URL = "https://www.ibps.in/"  # change to exact careers/recruitment page if known
START_PAGE = urljoin(BASE_URL, "career/")  # adjust path if needed

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; DemoBot/1.0; +https://example.com/bot)"
}

def fetch_soup(url):
    resp = requests.get(url, headers=HEADERS, timeout=15 ,verify=False)
    resp.raise_for_status()
    return BeautifulSoup(resp.text, "html.parser")

def extract_date(text):
    # try to find dd-mm-yyyy or dd Month yyyy patterns; fallback returns raw text if not found
    patterns = [
        r"\b\d{1,2}[-/]\d{1,2}[-/]\d{2,4}\b",
        r"\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d{1,2},?\s+\d{4}\b",
        r"\b\d{1,2}\s+(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{4}\b"
    ]
    for p in patterns:
        m = re.search(p, text, flags=re.IGNORECASE)
        if m:
            return m.group(0)
    return text.strip()

def parse_listings(start_url):
    soup = fetch_soup(start_url)
    results = []

    # Approach: find anchors that look like job posts (have keywords or are within list items)
    anchors = soup.find_all("a", href=True)
    # filter anchors that likely point to job notices
    job_anchors = []
    for a in anchors:
        txt = (a.get_text(" ", strip=True) or "").lower()
        href = a["href"]
        if any(k in txt for k in ("recruit", "recruitment", "vacancy", "advert", "notice", "notification")) \
           or re.search(r"recruit|vacanc|notification|advert", href, flags=re.IGNORECASE):
            job_anchors.append(a)

    # fallback: if none matched, keep first N anchors
    if not job_anchors:
        job_anchors = anchors[:30]

    for a in job_anchors:
        title = a.get_text(" ", strip=True)
        link = urljoin(start_url, a["href"])
        # try to find parent block (li, div, tr) for more info
        parent = a.find_parent(["li", "div", "tr", "article", "section"])
        textblock = parent.get_text(" ", strip=True) if parent else a.get_text(" ", strip=True)

        # attempt to extract location and date heuristically
        # location: search for words that are typical location patterns (city/state)
        loc = ""
        # naive heuristics: look for common place words or 'Location' label
        m_loc = re.search(r"(Location[:\-\s]*\s*([A-Za-z, \-\(\)]+))", textblock, flags=re.IGNORECASE)
        if m_loc:
            loc = m_loc.group(2).strip()
        else:
            # look for words like "Mumbai", "Delhi", "All India", "Pan India"
            common_places = ["Mumbai", "Delhi", "Kolkata", "Chennai", "Bengaluru", "Bangalore", "Hyderabad", "All India", "Pan India", "Remote"]
            for p in common_places:
                if p.lower() in textblock.lower():
                    loc = p
                    break

        # date
        post_date = extract_date(textblock)

        results.append({
            "Job Title": title,
            "Location": loc,
            "Post/Publish Date": post_date,
            "Link": link
        })

    # dedupe by Link
    seen = set()
    deduped = []
    for r in results:
        if r["Link"] not in seen:
            deduped.append(r)
            seen.add(r["Link"])

    return deduped

def main():
    data = parse_listings(START_PAGE)
    df = pd.DataFrame(data)
    # normalize date column if possible
    # try parse date strings (best effort)
    def normalize_date(v):
        try:
            # try several formats
            for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%d-%m-%y", "%d %B %Y", "%b %d %Y", "%B %d, %Y"):
                try:
                    return datetime.strptime(v, fmt).date().isoformat()
                except Exception:
                    continue
            # if it's already a clean yyyy-mm-dd like string, return
            return v
        except Exception:
            return v

    if not df.empty:
        df["Post/Publish Date"] = df["Post/Publish Date"].apply(lambda x: normalize_date(x) if isinstance(x, str) else x)

    out_csv = "ibps_jobs.csv"
    df.to_csv(out_csv, index=False)
    print(f"Saved {len(df)} records to {out_csv}")

if __name__ == "__main__":
    main()
