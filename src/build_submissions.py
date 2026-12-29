#!/usr/bin/env python3
"""
MecCog Step 1 — Deterministic Excel Submission Builder.

Author: Junhao Chen (@yisuanwang), SIGS, Tsinghua University
Email:  junhao-c24@mails.tsinghua.edu.cn
License: MIT

Reads structured, quote-grounded JSON files from curated/H{1..5}_findings.json,
clones templates/submission_template.xlsx, fills the Submission and Method
sheets cleanly, and saves validated-ready workbooks to submissions/.
"""

from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path
from typing import Any

from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font, PatternFill

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE_PATH = ROOT / "templates" / "submission_template.xlsx"
CURATED_DIR = ROOT / "curated"
OUT_DIR = ROOT / "submissions"

HYPOTHESIS_STATEMENTS = {
    "H1": "In some types of non-Alzheimer's, non-aged human brain cells, for example astrocytes, APOE4 causes reduced endosome pH compared with APOE3.",
    "H2": "In some types of non-Alzheimer's, non-aged human brain cells, for example astrocytes, APOE4 causes impaired ARF6-related recycling of receptors between the cell surface and the endosome, compared with APOE3.",
    "H3": "In some types of non-Alzheimer's, non-aged human brain cells, APOE4 undergoes increased aggregation in the endo-lysosome compared with APOE3.",
    "H4": "In some types of non-Alzheimer's, non-aged human brain cells, APOE4 adheres more tightly to some recycling receptors than APOE3, impeding recycling.",
    "H5": "In some types of non-Alzheimer's, non-aged human brain cells, APOE4 disruption of lipid metabolism, compared with APOE3, results in impaired late endosome/lysosome function.",
}

DEFAULT_METHOD = {
    "Team": "Tsinghua-Yisuan-MecCog",
    "Team leader": "Junhao Chen",
    "Team leader email": "junhao-c24@mails.tsinghua.edu.cn",
    "Method URL": "https://github.com/yisuanwang/meccog-step1-apoe4",
    "Who did the work": "agent",
    "Model and version": "gemini-2.5-pro (interactive coding agent)",
}


def detect_git_sha() -> str:
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True, stderr=subprocess.DEVNULL
        ).strip()
        if len(out) >= 7:
            return out
    except Exception:
        pass
    return "0000000"


def build_workbook(hid: str, curated_path: Path, out_path: Path, method_meta: dict[str, str]) -> dict[str, Any]:
    data = json.loads(curated_path.read_text(encoding="utf-8"))
    expected_stmt = HYPOTHESIS_STATEMENTS[hid]
    assert data["hypothesis_statement"] == expected_stmt, (
        f"{hid}: hypothesis_statement mismatch!\nGot: {data['hypothesis_statement']}\nExp: {expected_stmt}"
    )

    wb = load_workbook(TEMPLATE_PATH)
    ws = wb["Submission"]

    # Clear any template placeholder rows below row 2
    if ws.max_row > 2:
        ws.delete_rows(3, ws.max_row - 2)

    # Row 2, Column A: exact verbatim hypothesis statement
    ws.cell(row=2, column=1, value=expected_stmt)

    paper_fill = PatternFill(start_color="FFF4E8", end_color="FFF4E8", fill_type="solid")
    paper_font = Font(bold=True, size=10)
    finding_font = Font(size=10)
    wrap_align = Alignment(wrap_text=True, vertical="top")

    row_idx = 3
    total_papers = 0
    total_findings = 0

    for p_num, paper in enumerate(data["papers"], start=1):
        pid = f"P{p_num}"
        total_papers += 1

        # Paper row: B=DOI, C=Paper/source type, D=PubMed ID, E=Paper/Finding ID
        ws.cell(row=row_idx, column=2, value=str(paper["doi"]).strip())
        ws.cell(row=row_idx, column=3, value=str(paper["source_type"]).strip())
        pmid_val = str(paper["pmid"]).strip()
        ws.cell(row=row_idx, column=4, value=pmid_val)
        ws.cell(row=row_idx, column=5, value=pid)
        for col in range(2, 6):
            c = ws.cell(row=row_idx, column=col)
            c.fill = paper_fill
            c.font = paper_font
            c.alignment = wrap_align
        row_idx += 1

        findings = paper.get("findings") or []
        assert len(findings) >= 1, f"{hid} {pid}: paper must have at least 1 finding"

        for f_num, f in enumerate(findings, start=1):
            fid = f"{pid}.F{f_num}"
            total_findings += 1
            vals = {
                5: fid,
                6: str(f["finding_description"]).strip(),
                7: str(f["finding_quote"]).strip(),
                8: str(f["finding_summary"]).strip(),
                9: float(f["finding_relevance"]),
                10: str(f["experimental_system"]).strip(),
                11: str(f["data_location"]).strip(),
                12: str(f["effect_size"]).strip(),
                13: str(f["effect_size_provenance"]).strip(),
                14: str(f["p_value"]).strip(),
                15: str(f["p_value_provenance"]).strip(),
                16: str(f["sample_size"]).strip(),
                17: str(f["sample_size_provenance"]).strip(),
                18: int(f["directness_class"]),
                19: str(f["directness_strength"]).strip(),
            }
            for col, v in vals.items():
                c = ws.cell(row=row_idx, column=col, value=v)
                c.font = finding_font
                c.alignment = wrap_align
            row_idx += 1

    # Populate Method sheet
    ms = wb["Method"]
    for r in range(1, ms.max_row + 1):
        label = str(ms.cell(row=r, column=1).value or "").strip()
        if label in method_meta:
            ms.cell(row=r, column=2, value=method_meta[label])

    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_path)
    rel_out = str(out_path.relative_to(ROOT)) if out_path.is_relative_to(ROOT) else out_path.name
    return {
        "hypothesis": hid,
        "papers": total_papers,
        "findings": total_findings,
        "commit_sha": method_meta.get("Commit SHA", ""),
        "out_path": rel_out,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Build validated-ready MecCog Step 1 .xlsx submissions.")
    ap.add_argument("--hypotheses", nargs="+", default=["H1", "H2", "H3", "H4", "H5"])
    ap.add_argument("--commit-sha", default=None, help="Git commit SHA to record on Method sheet")
    ap.add_argument("--who", default=DEFAULT_METHOD["Who did the work"])
    ap.add_argument("--model", default=DEFAULT_METHOD["Model and version"])
    args = ap.parse_args()

    sha = args.commit_sha or detect_git_sha()
    meta = dict(DEFAULT_METHOD)
    meta["Commit SHA"] = sha
    meta["Who did the work"] = args.who
    meta["Model and version"] = args.model

    summary = []
    for hid in args.hypotheses:
        cpath = CURATED_DIR / f"{hid}_findings.json"
        if not cpath.exists():
            print(f"[SKIP] {hid}: {cpath} not found")
            continue
        opath = OUT_DIR / f"meccog_step1_{hid}.xlsx"
        res = build_workbook(hid, cpath, opath, meta)
        summary.append(res)
        print(f"[BUILT] {hid}: {res['papers']} papers, {res['findings']} findings -> {opath} (SHA={sha[:12]})")

    (OUT_DIR / "build_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
