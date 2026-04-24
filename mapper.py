"""
CHEF_PKPOST mapper — parse Pensionskasse Post annual report PDF

PDF page 5 table: "Zusammensetzung des Vermögens per 31.12. YYYY"
  Columns: prev-year actual % | curr-year actual % | Anlage-strategie (target) %
  Rows:    Liquidität | Obligationen CHF/FW | Aktien Schweiz/Ausland |
           Alternative Anlagen | Immobilien

Anlagevermögen (total assets in CHF) comes from the Bilanz section:
  "Anlagevermögen  <curr>  <prev>  6.4"
"""

import re
import pandas as pd

COLUMN_HEADERS = {
    "codes": [
        None,
        "PKPOST.TOTAL.LEVEL.NONE.A.1@PKPOST",
        "PKPOST.CASH.TARGETALLOCATION.NONE.A.1@PKPOST",
        "PKPOST.BONDS.TARGETALLOCATION.NONE.A.1@PKPOST",
        "PKPOST.DOMESTICBONDSLOCALFX.TARGETALLOCATION.NONE.A.1@PKPOST",
        "PKPOST.FOREIGNBONDS.TARGETALLOCATION.NONE.A.1@PKPOST",
        "PKPOST.EQUITIES.TARGETALLOCATION.NONE.A.1@PKPOST",
        "PKPOST.DOMESTICEQUITIES.TARGETALLOCATION.NONE.A.1@PKPOST",
        "PKPOST.FOREIGNEQUITIES.TARGETALLOCATION.NONE.A.1@PKPOST",
        "PKPOST.ALTERNATIVES.TARGETALLOCATION.NONE.A.1@PKPOST",
        "PKPOST.REALESTATE.TARGETALLOCATION.NONE.A.1@PKPOST",
        "PKPOST.CASH.ACTUALALLOCATION.NONE.A.1@PKPOST",
        "PKPOST.BONDS.ACTUALALLOCATION.NONE.A.1@PKPOST",
        "PKPOST.DOMESTICBONDSLOCALFX.ACTUALALLOCATION.NONE.A.1@PKPOST",
        "PKPOST.FOREIGNBONDS.ACTUALALLOCATION.NONE.A.1@PKPOST",
        "PKPOST.EQUITIES.ACTUALALLOCATION.NONE.A.1@PKPOST",
        "PKPOST.DOMESTICEQUITIES.ACTUALALLOCATION.NONE.A.1@PKPOST",
        "PKPOST.FOREIGNEQUITIES.ACTUALALLOCATION.NONE.A.1@PKPOST",
        "PKPOST.ALTERNATIVES.ACTUALALLOCATION.NONE.A.1@PKPOST",
        "PKPOST.REALESTATE.ACTUALALLOCATION.NONE.A.1@PKPOST",
    ],
    "descriptions": [
        None,
        "Balance, Total",
        "Composition of wealth, Target Allocation, Cash",
        "Composition of wealth, Target Allocation, Obligations",
        "Composition of wealth, Target Allocation, CHF bonds",
        "Composition of wealth, Target Allocation, Foreign currency bonds",
        "Composition of wealth, Target Allocation, Shares",
        "Composition of wealth, Target Allocation, Swiss Equities",
        "Composition of wealth, Target Allocation, Foreign stocks",
        "Composition of wealth, Target Allocation, Alternative investments",
        "Composition of wealth, Target Allocation, Immovable",
        "Composition of wealth, Actual Allocation, Cash",
        "Composition of wealth, Actual Allocation, Obligations",
        "Composition of wealth, Actual Allocation, CHF bonds",
        "Composition of wealth, Actual Allocation, Foreign currency bonds",
        "Composition of wealth, Actual Allocation, Shares",
        "Composition of wealth, Actual Allocation, Swiss Equities",
        "Composition of wealth, Actual Allocation, Foreign stocks",
        "Composition of wealth, Actual Allocation, Alternative investments",
        "Composition of wealth, Actual Allocation, Immovable",
    ],
}

# (regex_pattern, internal_key) for each row in the Zusammensetzung table
_CATEGORIES = [
    (r"Liquidit[äa]t", "cash"),
    (r"Obligationen CHF", "dom_bonds"),
    (r"Obligationen FW", "for_bonds"),
    (r"Aktien Schweiz", "dom_equities"),
    (r"Aktien Ausland", "for_equities"),
    (r"Alternative Anlagen", "alternatives"),
    (r"Immobilien", "realestate"),
]


def _pct(s: str) -> float:
    return float(s.replace(",", "."))


def parse_pdf(pdf_path: str) -> dict:
    """
    Parse the annual report PDF and return a structured dict:
      curr_year, prev_year, curr_total, prev_total,
      curr_actual, prev_actual, target  (dicts keyed by internal key)
    target is None if the Anlage-strategie column is not found.
    """
    import pdfplumber

    full_text = ""
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            full_text += (page.extract_text() or "") + "\n"

    # Year from table title
    m = re.search(
        r"Zusammensetzung des Verm[öo]gens per 31\.12\.\s*(\d{4})", full_text
    )
    if not m:
        raise ValueError(f"'Zusammensetzung des Vermögens' table not found in {pdf_path}")
    curr_year = int(m.group(1))
    prev_year = curr_year - 1

    # Allocation rows: prev% curr% target%
    prev_actual, curr_actual, target = {}, {}, {}
    has_target = False
    for pattern, key in _CATEGORIES:
        m = re.search(
            pattern + r"\s+([\d,]+)%\s+([\d,]+)%\s+([\d,]+)%",
            full_text,
        )
        if m:
            prev_actual[key] = _pct(m.group(1))
            curr_actual[key] = _pct(m.group(2))
            target[key] = _pct(m.group(3))
            has_target = True

    # Compute aggregate bonds and equities
    for d in (prev_actual, curr_actual, target):
        if d:
            d["bonds"] = round(d.get("dom_bonds", 0.0) + d.get("for_bonds", 0.0), 10)
            d["equities"] = round(
                d.get("dom_equities", 0.0) + d.get("for_equities", 0.0), 10
            )

    # Total assets from Bilanz: "Anlagevermögen  <curr>  <prev>  6.4"
    # Numbers use space as thousands separator: "16 966 056 179"
    # (\d{1,2}(?:[ ]\d{3})+) matches each number without spilling into the next
    m = re.search(
        r"Anlageverm[öo]gen\s+"
        r"(\d{1,2}(?:[ ]\d{3})+)\s+"
        r"(\d{1,2}(?:[ ]\d{3})+)\s+"
        r"6\.4",
        full_text,
    )
    curr_total = int(m.group(1).replace(" ", "")) if m else None
    prev_total = int(m.group(2).replace(" ", "")) if m else None

    return {
        "curr_year": curr_year,
        "prev_year": prev_year,
        "curr_total": curr_total,
        "prev_total": prev_total,
        "curr_actual": curr_actual,
        "prev_actual": prev_actual,
        "target": target if has_target else None,
    }


def _row_values(year: int, total, actual: dict, target: dict | None) -> list:
    t = target or {}
    return [
        str(year),
        total,
        t.get("cash"),
        t.get("bonds"),
        t.get("dom_bonds"),
        t.get("for_bonds"),
        t.get("equities"),
        t.get("dom_equities"),
        t.get("for_equities"),
        t.get("alternatives"),
        t.get("realestate"),
        actual.get("cash"),
        actual.get("bonds"),
        actual.get("dom_bonds"),
        actual.get("for_bonds"),
        actual.get("equities"),
        actual.get("dom_equities"),
        actual.get("for_equities"),
        actual.get("alternatives"),
        actual.get("realestate"),
    ]


def map_to_output(parsed_list: list) -> pd.DataFrame:
    """
    Convert a list of parse_pdf() dicts to AfricaAI 2-header-row format.

    For each parsed PDF:
      - current year row: actual + target
      - previous year row: actual only (no target)
    Years appearing as both curr (one PDF) and prev (another PDF) keep the
    curr version (which has target data).
    Rows are sorted oldest-first.
    """
    # Build year → row_values, preferring rows that have target data
    year_rows: dict[int, list] = {}

    for p in parsed_list:
        # Prev year row — actual only, no target (target belongs to the curr year)
        # Added first so the dedicated curr-year entry from an older PDF can overwrite
        prev_yr = p["prev_year"]
        if prev_yr not in year_rows:
            year_rows[prev_yr] = _row_values(
                prev_yr, p["prev_total"], p["prev_actual"], None
            )

        # Curr year row — always overwrites any prev-year-only entry
        curr_yr = p["curr_year"]
        year_rows[curr_yr] = _row_values(
            curr_yr, p["curr_total"], p["curr_actual"], p["target"]
        )

    cols = COLUMN_HEADERS["codes"]
    ncols = len(cols)

    header0 = [cols]
    header1 = [COLUMN_HEADERS["descriptions"]]
    data_rows = [year_rows[yr] for yr in sorted(year_rows)]

    df = pd.DataFrame(header0 + header1 + data_rows, columns=range(ncols))
    return df


def build_metadata_rows() -> list:
    codes = COLUMN_HEADERS["codes"]
    descs = COLUMN_HEADERS["descriptions"]
    rows = []
    for code, desc in zip(codes[1:], descs[1:]):
        rows.append(
            {
                "CODE": code,
                "DESCRIPTION": desc,
                "DATASET": "CHEF_PKPOST",
                "SOURCE": "Pensionskasse Post - PKPOST",
                "FREQUENCY": "Annual",
                "UNIT": "Percent / CHF",
                "NEXT_RELEASE_DATE": "",
            }
        )
    return rows
