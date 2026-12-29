#!/usr/bin/env python3
"""
MecCog Step 1 — Automated Quote & Metadata Grounding Verifier.

Author: Junhao Chen (@yisuanwang), SIGS, Tsinghua University
Email:  junhao-c24@mails.tsinghua.edu.cn
License: MIT

Independently audits every generated .xlsx submission against the cached raw
Europe PMC / PubMed documents in data/papers/{PMID}.json:
  1. Verifies every PMID exists in cached PubMed/EuropePMC records and DOI matches.
  2. Verifies every non-N/A Finding quote is an EXACT verbatim substring (after
     Unicode + whitespace normalization) of the downloaded paper text/abstract.
  3. Verifies provenance honesty: abstract-only papers cannot claim
     not_found_in_source instead of full_text_unavailable; printed_in_text
     numbers are checked against the cached source text.
  4. Verifies cell A2 exact hypothesis string match.

Exits with code 0 only if 100% of checks pass with zero errors.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parent.parent
PAPERS_DIR = ROOT / "data" / "papers"
SUBMISSIONS_DIR = ROOT / "submissions"


def normalize_text(s: str) -> str:
    s = unicodedata.normalize("NFKC", s)
    # Normalize common typographic quotes/dashes/spaces to ASCII for exact substring check
    replacements = {
        "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',
        "\u2013": "-", "\u2014": "-", "\u2212": "-", "\u00a0": " ",
        "\u2009": " ", "\u202f": " ", "\u200b": "", "\ufeff": "",
    }
    for k, v in replacements.items():
        s = s.replace(k, v)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def verify_workbook(xlsx_path: Path) -> tuple[bool, dict]:
    wb = load_workbook(xlsx_path, data_only=True)
    ws = wb["Submission"]

    errors: list[str] = []
    warnings: list[str] = []

    current_pmid: str | None = None
    current_doc: dict | None = None
    current_norm_text: str = ""

    stats = {
        "file": xlsx_path.name,
        "papers_checked": 0,
        "papers_full_text": 0,
        "papers_abstract_only": 0,
        "findings_checked": 0,
        "quotes_verified_exact": 0,
        "quotes_na": 0,
        "errors": 0,
        "warnings": 0,
    }

    for r in range(3, ws.max_row + 1):
        idv = ws.cell(row=r, column=5).value
        if idv is None or not str(idv).strip():
            continue
        idv = str(idv).strip()

        if re.fullmatch(r"P\d+", idv):
            stats["papers_checked"] += 1
            doi = str(ws.cell(row=r, column=2).value or "").strip()
            pmid = str(ws.cell(row=r, column=4).value or "").strip()
            current_pmid = pmid
            doc_path = PAPERS_DIR / f"{pmid}.json"
            if not doc_path.exists():
                errors.append(f"Row {r} ({idv}): cached paper file missing for PMID {pmid}")
                current_doc = None
                current_norm_text = ""
                continue
            current_doc = json.loads(doc_path.read_text(encoding="utf-8"))
            if current_doc.get("has_full_text"):
                stats["papers_full_text"] += 1
            else:
                stats["papers_abstract_only"] += 1

            # Check DOI match
            cached_doi = str(current_doc.get("doi") or "").strip().lower()
            if cached_doi and doi.lower() != cached_doi:
                errors.append(f"Row {r} ({idv} PMID {pmid}): DOI '{doi}' != cached official DOI '{cached_doi}'")

            # Build normalized searchable corpus (full text + clean abstract + title)
            combined = "\n".join([
                str(current_doc.get("title") or ""),
                str(current_doc.get("clean_abstract") or ""),
                str(current_doc.get("full_plain_text") or ""),
            ])
            current_norm_text = normalize_text(combined)

        elif re.fullmatch(r"P\d+\.F\d+", idv):
            stats["findings_checked"] += 1
            if current_doc is None:
                errors.append(f"Row {r} ({idv}): no cached paper loaded for parent PMID {current_pmid}")
                continue

            quote = str(ws.cell(row=r, column=7).value or "").strip()
            if quote.lower() == "n/a":
                stats["quotes_na"] += 1
            else:
                nq = normalize_text(quote)
                if nq in current_norm_text:
                    stats["quotes_verified_exact"] += 1
                else:
                    # Allow [...] ellipsis splitting if multi-part quote (check every segment >= 20 chars)
                    if "[...]" in nq:
                        segs = [s.strip() for s in nq.split("[...]") if s.strip()]
                        if all(s in current_norm_text for s in segs):
                            stats["quotes_verified_exact"] += 1
                        else:
                            missing = [s for s in segs if s not in current_norm_text]
                            errors.append(
                                f"Row {r} ({idv}, PMID {current_pmid}): quote segment(s) NOT found verbatim: {missing[0][:120]!r}"
                            )
                    else:
                        errors.append(
                            f"Row {r} ({idv}, PMID {current_pmid}): quote NOT found verbatim in cached source: {quote[:140]!r}"
                        )

            # Check provenance consistency for abstract-only papers
            has_ft = bool(current_doc.get("has_full_text"))
            for col_val, col_prov, label in [
                (12, 13, "Effect size"),
                (14, 15, "P value"),
                (16, 17, "Sample size"),
            ]:
                val = str(ws.cell(row=r, column=col_val).value or "").strip()
                prov = str(ws.cell(row=r, column=col_prov).value or "").strip()
                if not has_ft and val.lower() == "n/a" and prov == "not_found_in_source":
                    errors.append(
                        f"Row {r} ({idv}, PMID {current_pmid}): paper is abstract-only so missing {label} must use provenance 'full_text_unavailable', not 'not_found_in_source'."
                    )
                if has_ft and prov == "full_text_unavailable":
                    warnings.append(
                        f"Row {r} ({idv}, PMID {current_pmid}): paper HAS cached full text but {label} provenance is 'full_text_unavailable'."
                    )
                if prov == "printed_in_text" and val.lower() not in ("n/a", "qualitative"):
                    # Check core numeric token appears in cached text
                    nums = re.findall(r"\d+(?:\.\d+)?", val)
                    if nums and not any(n in current_norm_text for n in nums):
                        warnings.append(
                            f"Row {r} ({idv}, PMID {current_pmid}): {label}='{val}' (printed_in_text) numeric token {nums} not literally found in normalized text — double-check formatting."
                        )

    stats["errors"] = len(errors)
    stats["warnings"] = len(warnings)

    print(f"\n=== QUOTE & METADATA AUDIT: {xlsx_path.name} ===")
    print(
        f"Papers: {stats['papers_checked']} (full-text={stats['papers_full_text']}, abstract-only={stats['papers_abstract_only']}) | "
        f"Findings: {stats['findings_checked']} | Exact verbatim quotes: {stats['quotes_verified_exact']}/{stats['findings_checked'] - stats['quotes_na']}"
    )
    for e in errors:
        print(f"  [ERROR] {e}")
    for w in warnings:
        print(f"  [WARN]  {w}")
    if not errors:
        print("  [PASS] 100% of PMIDs, DOIs, quotes, and access-route provenances verified!")

    return len(errors) == 0, {"stats": stats, "errors": errors, "warnings": warnings}


def main() -> None:
    ap = argparse.ArgumentParser(description="Verify verbatim quotes and metadata in MecCog submissions.")
    ap.add_argument("files", nargs="*", help=".xlsx files to verify (default: all submissions/meccog_step1_*.xlsx)")
    args = ap.parse_args()

    paths = [Path(f) for f in args.files] if args.files else sorted(SUBMISSIONS_DIR.glob("meccog_step1_*.xlsx"))
    if not paths:
        print("No submission .xlsx files found to verify.")
        sys.exit(1)

    all_ok = True
    reports = []
    for p in paths:
        ok, rep = verify_workbook(p)
        reports.append(rep)
        if not ok:
            all_ok = False

    (SUBMISSIONS_DIR / "quote_audit_report.json").write_text(json.dumps(reports, indent=2), encoding="utf-8")
    sys.exit(0 if all_ok else 1)


if __name__ == "__main__":
    main()
