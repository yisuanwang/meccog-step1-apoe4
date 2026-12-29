#!/usr/bin/env python3
"""
Helper utility to inspect cached papers and search passages/figure legends
for a given PMID or hypothesis candidate list.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
PAPERS_DIR = DATA_DIR / "papers"


def show_candidates(hid: str, limit: int = 20) -> None:
    cands = json.loads((DATA_DIR / f"candidates_{hid}.json").read_text(encoding="utf-8"))
    print(f"=== Top {min(limit, len(cands))} candidates for {hid} (total {len(cands)}) ===")
    for i, c in enumerate(cands[:limit], 1):
        p = PAPERS_DIR / f"{c['pmid']}.json"
        ft = False
        chars = 0
        route = "not_fetched"
        if p.exists():
            d = json.loads(p.read_text(encoding="utf-8"))
            ft = d.get("has_full_text", False)
            chars = len(d.get("full_plain_text", ""))
            route = d.get("access_route", "")
        print(
            f"{i:2d}. PMID {c['pmid']} | {c['pubYear']} | cited={c['citedByCount']:3d} | score={c['relevance_score']:5.1f} | "
            f"FT={'YES' if ft else 'NO ':3s} ({route}, {chars:6d}c) | {c['journal'][:24]:24s} | {c['title']}"
        )


def search_paper(pmid: str, pattern: str, max_hits: int = 25) -> None:
    d = json.loads((PAPERS_DIR / f"{pmid}.json").read_text(encoding="utf-8"))
    print(f"=== PMID {pmid} | DOI {d.get('doi')} | PMCID {d.get('pmcid')} | FT={d.get('has_full_text')} ({d.get('access_route')}) ===")
    print(f"Title: {d.get('title')}")
    print(f"Journal: {d.get('journal')} ({d.get('pubYear')}) | Authors: {d.get('authorString')[:120]}")
    print(f"\n--- ABSTRACT ---\n{d.get('clean_abstract')}\n")

    if not d.get("has_full_text"):
        return

    rx = re.compile(pattern, re.I)
    hits = 0
    print(f"--- MATCHING SENTENCES/PARAGRAPHS (/{pattern}/i) ---")
    for sec in d.get("sections", []):
        stitle = sec.get("title", "")
        for para in sec.get("text", "").split("\n"):
            if rx.search(para):
                print(f"[SEC: {stitle}] {para}\n")
                hits += 1
                if hits >= max_hits:
                    break
        if hits >= max_hits:
            break

    print(f"--- MATCHING FIGURE LEGENDS ---")
    for fig in d.get("figures", []):
        cap = fig.get("caption", "")
        if rx.search(cap) or rx.search(fig.get("label", "")):
            print(f"[{fig.get('label')}] {cap}\n")


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p1 = sub.add_parser("list")
    p1.add_argument("hid")
    p1.add_argument("-n", type=int, default=20)
    p2 = sub.add_parser("read")
    p2.add_argument("pmid")
    p2.add_argument("-p", "--pattern", default=r"pH|acid|NHE6|NHE9|V-ATPase|endosom|lysosom|ARF6|ABCA1|Rab11|aggregat|fibril|ApoER2|Apoer2|recycl|cholesterol|lipid|cathepsin")
    p2.add_argument("-m", "--max-hits", type=int, default=25)
    args = ap.parse_args()
    if args.cmd == "list":
        show_candidates(args.hid, args.n)
    elif args.cmd == "read":
        search_paper(args.pmid, args.pattern, args.max_hits)


if __name__ == "__main__":
    main()
