"""
CHEF_PKPOST scraper — Pensionskasse Post annual report PDF
Source: https://www.pkpost.ch/ueber-uns/geschaeftsbericht
Table:  Zusammensetzung des Vermögens (page 5 of each annual report PDF)
Total:  Anlagevermögen line from Bilanz section

Usage:
  from scraper import fetch_pdf, get_pdf_urls
  year, path = fetch_pdf(2024, "downloads")
"""

import os
import re
import requests
from bs4 import BeautifulSoup

PAGE_URL = "https://www.pkpost.ch/ueber-uns/geschaeftsbericht"
BASE_URL = "https://www.pkpost.ch"
_UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}


def get_pdf_urls() -> dict:
    """Scrape the page and return {year: full_url} for all available annual report PDFs."""
    r = requests.get(PAGE_URL, headers=_UA, timeout=30)
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")
    result = {}
    for a in soup.find_all("a", href=True):
        m = re.search(r"/GB-de-(\d{4})\.pdf$", a["href"])
        if m:
            year = int(m.group(1))
            href = a["href"]
            result[year] = href if href.startswith("http") else BASE_URL + href
    return result


def fetch_pdf(year: int = None, downloads_dir: str = "downloads") -> tuple:
    """
    Download the annual report PDF for the given year (latest if None).
    Returns (year, local_path).
    """
    os.makedirs(downloads_dir, exist_ok=True)
    pdf_urls = get_pdf_urls()
    if not pdf_urls:
        raise RuntimeError("No annual report PDF links found on pkpost.ch")

    if year is None:
        year = max(pdf_urls)
    if year not in pdf_urls:
        raise ValueError(f"No PDF available for year {year}. Available: {sorted(pdf_urls)}")

    fname = f"GB-de-{year}.pdf"
    path = os.path.join(downloads_dir, fname)
    if os.path.exists(path):
        print(f"[scraper] Using cached {path}")
        return year, path

    url = pdf_urls[year]
    print(f"[scraper] Downloading {url} ...")
    r = requests.get(url, headers=_UA, timeout=120)
    r.raise_for_status()
    with open(path, "wb") as f:
        f.write(r.content)
    print(f"[scraper] Saved {path} ({len(r.content):,} bytes)")
    return year, path
