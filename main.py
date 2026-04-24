"""
CHEF_PKPOST main — Pensionskasse Post annual report pipeline

Output (relative to CHEF_PKPOST/):
  output/CHEF_PKPOST_DATA_YYYYMMDD.xlsx
  output/CHEF_PKPOST_META_YYYYMMDD.xlsx
  output/CHEF_PKPOST_{YYYYMMDD}.ZIP

Usage:
  cd CHEF_PKPOST
  python main.py                  # process the latest annual report
  python main.py --year 2023      # process the 2023 annual report
  python main.py --all            # backfill all available reports
"""

import argparse
import datetime
import os
import zipfile

import openpyxl
import pandas as pd

import mapper
import scraper

OUTPUT_DIR = "output"
DOWNLOADS_DIR = "downloads"
OUTPUT_PREFIX = "CHEF_PKPOST"


def _datestamp() -> str:
    return datetime.date.today().strftime("%Y%m%d")


def _apply_number_format(filepath: str) -> None:
    """Apply comma number format to all numeric data cells (rows 3+, col 2+)."""
    wb = openpyxl.load_workbook(filepath)
    ws = wb.active
    for row in ws.iter_rows(min_row=3, min_col=2):
        for cell in row:
            if isinstance(cell.value, (int, float)):
                cell.number_format = "#,##0.##"
    wb.save(filepath)


def _save_data(df: pd.DataFrame, datestamp: str) -> str:
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    path = os.path.join(OUTPUT_DIR, f"{OUTPUT_PREFIX}_DATA_{datestamp}.xlsx")
    df.to_excel(path, index=False, header=False)
    _apply_number_format(path)
    print(f"[main] Saved {path}")
    return path


def _save_metadata(datestamp: str, next_release: str = "") -> str:
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    path = os.path.join(OUTPUT_DIR, f"{OUTPUT_PREFIX}_META_{datestamp}.xlsx")
    rows = mapper.build_metadata_rows()
    for row in rows:
        row["NEXT_RELEASE_DATE"] = next_release
    meta_df = pd.DataFrame(rows)
    meta_df.to_excel(path, index=False)
    print(f"[main] Saved {path}")
    return path


def _create_zip(data_path: str, meta_path: str, datestamp: str) -> str:
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    zip_path = os.path.join(OUTPUT_DIR, f"{OUTPUT_PREFIX}_{datestamp}.ZIP")
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.write(data_path, os.path.basename(data_path))
        zf.write(meta_path, os.path.basename(meta_path))
    print(f"[main] Saved {zip_path}")
    return zip_path


def run(years: list = None) -> None:
    """
    Process one or more annual report years.
    If years is None, process the latest two available PDFs so the output
    covers curr year, prev year, and prev-prev year (3 years of data).
    """
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    os.makedirs(DOWNLOADS_DIR, exist_ok=True)

    if years is None:
        all_urls = scraper.get_pdf_urls()
        sorted_years = sorted(all_urls.keys(), reverse=True)
        # Latest two PDFs → covers 3 years of data (curr, prev, prev-prev)
        years_to_fetch = sorted(sorted_years[:2])
        pdf_paths = {}
        for yr in years_to_fetch:
            _, path = scraper.fetch_pdf(yr, DOWNLOADS_DIR)
            pdf_paths[yr] = path
    else:
        pdf_paths = {}
        for yr in years:
            _, path = scraper.fetch_pdf(yr, DOWNLOADS_DIR)
            pdf_paths[yr] = path
        years_to_fetch = years

    parsed_list = []
    for yr in sorted(years_to_fetch):
        print(f"[main] Parsing {pdf_paths[yr]} ...")
        parsed = mapper.parse_pdf(pdf_paths[yr])
        print(
            f"[main]   curr_year={parsed['curr_year']} "
            f"prev_year={parsed['prev_year']} "
            f"curr_total={parsed['curr_total']:,}"
        )
        parsed_list.append(parsed)

    df = mapper.map_to_output(parsed_list)
    data_rows = len(df) - 2  # subtract 2 header rows
    print(f"[main] Output: {data_rows} data rows, {len(df.columns)} columns")

    # Estimate next release (~April of the following year)
    latest_year = max(p["curr_year"] for p in parsed_list)
    next_release = f"{latest_year + 1}-04-01T00:00:00"

    datestamp = _datestamp()
    data_path = _save_data(df, datestamp)
    meta_path = _save_metadata(datestamp, next_release)
    _create_zip(data_path, meta_path, datestamp)


def main() -> None:
    parser = argparse.ArgumentParser(description="CHEF_PKPOST data pipeline")
    parser.add_argument("--year", type=int, help="Process a specific year's annual report")
    parser.add_argument(
        "--all", action="store_true", help="Backfill all available annual reports"
    )
    args = parser.parse_args()

    if args.all:
        pdf_urls = scraper.get_pdf_urls()
        all_years = sorted(pdf_urls.keys())
        print(f"[main] Backfill: processing {len(all_years)} years: {all_years}")
        run(years=all_years)
    elif args.year:
        run(years=[args.year])
    else:
        run(years=None)


if __name__ == "__main__":
    main()
