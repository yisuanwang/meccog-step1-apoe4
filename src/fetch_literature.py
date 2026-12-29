#!/usr/bin/env python3
"""
MecCog Step 1 (APOE4 Endosome Mechanisms) — Reproducible Literature Retrieval
and Open-Access Full-Text Acquisition Pipeline.

Author: Junhao Chen (@yisuanwang), SIGS, Tsinghua University
Email:  junhao-c24@mails.tsinghua.edu.cn
License: MIT

This script runs strictly single-process on CPU with polite rate limiting
against public, documented biomedical REST APIs:
  1. Europe PMC REST API (search, citations, references, fullTextXML)
  2. NCBI Entrez E-utilities (PubMed esummary/efetch, PMC efetch XML)
  3. OpenAlex API (citation/reference fallback for recent papers)
  4. Unpaywall API (open-access status and repository URL discovery)

No paywall bypass, no anti-bot circumvention, no unauthorized scraping.
Every query (including low-yield or zero-hit queries) and every full-text
access attempt is logged verbatim to data/search_log.json and
data/access_audit.json for full Method README transparency.
"""

from __future__ import annotations

import argparse
import json
import re
import time
from pathlib import Path
from typing import Any
import xml.etree.ElementTree as ET

import requests

EMAIL = "junhao-c24@mails.tsinghua.edu.cn"
USER_AGENT = f"MecCogStep1Pipeline/1.0 (mailto:{EMAIL})"
HEADERS = {"User-Agent": USER_AGENT, "Accept": "application/json"}

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
PAPERS_DIR = DATA_DIR / "papers"

HYPOTHESES: dict[str, dict[str, Any]] = {
    "H1": {
        "short_title": "Lower endosome pH",
        "statement": (
            "In some types of non-Alzheimer's, non-aged human brain cells, "
            "for example astrocytes, APOE4 causes reduced endosome pH compared with APOE3."
        ),
        "seed_pmid": "29946028",
        "queries": [
            (
                "H1_Q1_strict_endosome_pH",
                '(APOE4 OR "ApoE4") AND (APOE3 OR "ApoE3") AND '
                '("endosomal pH" OR "endosome pH" OR "early endosome pH" '
                'OR "endosomal acidification" OR "hyperacidification")',
            ),
            (
                "H1_Q2_NHE6_NHE9_VATPase",
                '(APOE4 OR "ApoE4") AND (NHE6 OR SLC9A6 OR NHE9 OR SLC9A9 OR "V-ATPase") '
                'AND (endosome OR endosomal OR lysosome OR lysosomal OR pH OR acidification)',
            ),
            (
                "H1_Q3_lysosomal_endolysosomal_pH",
                '(APOE4 OR "ApoE4") AND (APOE3 OR "ApoE3") AND '
                '("lysosomal pH" OR "endolysosomal pH" OR "endo-lysosomal pH" '
                'OR "vesicular pH" OR "LysoSensor" OR "pHrodo" OR "Oregon Green")',
            ),
            (
                "H1_Q4_narrow_human_astrocyte_endosome_pH",
                '("APOE4") AND ("human astrocytes") AND ("early endosome pH")',
            ),
        ],
        "relevance_terms": [
            ("endosomal ph", 8),
            ("endosome ph", 8),
            ("endosomal acidification", 7),
            ("hyperacid", 7),
            ("nhe6", 6),
            ("slc9a6", 6),
            ("nhe9", 5),
            ("slc9a9", 5),
            ("lysosomal ph", 6),
            ("endolysosomal ph", 7),
            ("endo-lysosomal ph", 7),
            ("lysosensor", 5),
            ("phrodo", 4),
            ("oregon green", 5),
            ("v-atpase", 5),
            ("acidification", 4),
            ("alkalin", 4),
            ("luminal ph", 6),
            ("apoe4", 3),
            ("apoe3", 3),
            ("astrocyte", 2),
        ],
    },
    "H2": {
        "short_title": "Impaired receptor recycling",
        "statement": (
            "In some types of non-Alzheimer's, non-aged human brain cells, "
            "for example astrocytes, APOE4 causes impaired ARF6-related recycling "
            "of receptors between the cell surface and the endosome, compared with APOE3."
        ),
        "seed_pmid": "31641056",
        "queries": [
            (
                "H2_Q1_ARF6_APOE4",
                '(APOE4 OR "ApoE4") AND ("ARF6" OR "Arf6" OR "ADP-ribosylation factor 6")',
            ),
            (
                "H2_Q2_ABCA1_trafficking_recycling",
                '(APOE4 OR "ApoE4") AND (APOE3 OR "ApoE3") AND '
                '(ABCA1 OR "recycling endosome" OR "receptor recycling" OR Rab11) '
                'AND (endosome OR endosomal OR trafficking OR recycling)',
            ),
            (
                "H2_Q3_ARF6_astrocyte_strict",
                '(APOE4 OR "ApoE4") AND (ARF6 OR Arf6) AND (astrocyte OR astrocytes OR neuron OR microglia)',
            ),
        ],
        "relevance_terms": [
            ("arf6", 10),
            ("adp-ribosylation factor 6", 10),
            ("abca1", 6),
            ("rab11", 5),
            ("recycling endosome", 6),
            ("receptor recycling", 6),
            ("membrane trafficking", 5),
            ("endosomal recycling", 6),
            ("cell surface", 3),
            ("plasma membrane", 3),
            ("caveolin", 3),
            ("apoe4", 3),
            ("apoe3", 3),
            ("astrocyte", 2),
        ],
    },
    "H3": {
        "short_title": "APOE4 aggregation in the endo-lysosome",
        "statement": (
            "In some types of non-Alzheimer's, non-aged human brain cells, "
            "APOE4 undergoes increased aggregation in the endo-lysosome compared with APOE3."
        ),
        "seed_pmid": "39419029",
        "queries": [
            (
                "H3_Q1_APOE4_aggregation_endolysosome",
                '(APOE4 OR "ApoE4") AND (APOE3 OR "ApoE3") AND '
                '("aggregation" OR "aggregates" OR "fibrils" OR "oligomers" OR "self-association") '
                'AND (endosome OR endosomal OR lysosome OR lysosomal OR endolysosome OR "endo-lysosome" OR endolysosomal OR "acidic pH")',
            ),
            (
                "H3_Q2_ApoE_aggregation_phrase",
                '("ApoE4 aggregation" OR "APOE4 aggregation" OR "ApoE aggregation" '
                'OR "apolipoprotein E aggregation" OR "ApoE fibrils" OR "ApoE4 fibrils")',
            ),
            (
                "H3_Q3_APOE4_misfolding_acidic_pH",
                '(APOE4 OR "ApoE4") AND (APOE3 OR "ApoE3") AND '
                '("molten globule" OR "low pH" OR "acidic pH" OR "self-aggregation" OR "fibrillization")',
            ),
        ],
        "relevance_terms": [
            ("apoe4 aggregation", 10),
            ("apoe aggregation", 9),
            ("aggregation", 5),
            ("aggregates", 5),
            ("fibril", 6),
            ("amyloid-like", 5),
            ("oligomer", 4),
            ("self-association", 6),
            ("molten globule", 7),
            ("endolysosom", 7),
            ("endo-lysosom", 7),
            ("lysosom", 4),
            ("endosom", 4),
            ("acidic ph", 5),
            ("low ph", 4),
            ("apoe4", 3),
            ("apoe3", 3),
        ],
    },
    "H4": {
        "short_title": "APOE4 adhesion to recycling receptors",
        "statement": (
            "In some types of non-Alzheimer's, non-aged human brain cells, "
            "APOE4 adheres more tightly to some recycling receptors than APOE3, impeding recycling."
        ),
        "seed_pmid": "30375977",
        "queries": [
            (
                "H4_Q1_ApoER2_Reelin_IR_recycling",
                '(APOE4 OR "ApoE4") AND (APOE3 OR "ApoE3") AND '
                '(Apoer2 OR ApoER2 OR LRP8 OR VLDLR OR LDLR OR LRP1 OR "insulin receptor") '
                'AND ("recycling" OR "trapped" OR "trapping" OR "sequestered" OR "sequestration")',
            ),
            (
                "H4_Q2_recycling_block_isoelectric",
                '(APOE4 OR "ApoE4") AND ("recycling block" OR "impaired recycling" '
                'OR "receptor recycling" OR "isoelectric point" OR "Reelin resistance")',
            ),
            (
                "H4_Q3_ApoE4_binding_affinity_endosome",
                '(APOE4 OR "ApoE4") AND (APOE3 OR "ApoE3") AND '
                '("binding affinity" OR "dissociation" OR "binds more tightly" OR "co-aggregation") '
                'AND (endosome OR endosomal OR recycling OR ApoER2 OR LRP1 OR LDLR)',
            ),
        ],
        "relevance_terms": [
            ("recycling block", 10),
            ("apoer2", 8),
            ("lrp8", 7),
            ("insulin receptor", 7),
            ("receptor recycling", 8),
            ("impaired recycling", 8),
            ("sequestration", 5),
            ("sequestered", 5),
            ("trapped", 5),
            ("trapping", 5),
            ("isoelectric point", 8),
            ("reelin", 6),
            ("nhe6", 4),
            ("dissociation", 5),
            ("binding affinity", 5),
            ("nmda", 4),
            ("ampa", 4),
            ("endosom", 4),
            ("apoe4", 3),
            ("apoe3", 3),
        ],
    },
    "H5": {
        "short_title": "Lipid metabolism and late endosome function",
        "statement": (
            "In some types of non-Alzheimer's, non-aged human brain cells, "
            "APOE4 disruption of lipid metabolism, compared with APOE3, "
            "results in impaired late endosome/lysosome function."
        ),
        "seed_pmid": "37777962",
        "queries": [
            (
                "H5_Q1_lipid_cholesterol_late_endosome_lysosome",
                '(APOE4 OR "ApoE4") AND (APOE3 OR "ApoE3") AND '
                '(cholesterol OR "lipid droplet" OR "lipid droplets" OR "lipid metabolism" '
                'OR sphingolipid OR ceramide OR "bis(monoacylglycero)phosphate") '
                'AND ("late endosome" OR "late endosomal" OR "lysosomal dysfunction" '
                'OR "lysosomal function" OR "lysosomal cholesterol" OR "endolysosomal")',
            ),
            (
                "H5_Q2_lysosomal_cholesterol_astrocyte_microglia",
                '(APOE4 OR "ApoE4") AND ("lysosomal cholesterol" OR "endolysosomal cholesterol" '
                'OR "cholesterol accumulation" OR "lipid accumulation") '
                'AND (lysosome OR lysosomal OR endolysosomal OR "late endosome")',
            ),
            (
                "H5_Q3_BMP_Rab7_cathepsin_lipid_APOE4",
                '(APOE4 OR "ApoE4") AND (APOE3 OR "ApoE3") AND '
                '(lipid OR cholesterol) AND (Rab7 OR LAMP1 OR LAMP2 OR cathepsin OR TFEB OR autophagy) '
                'AND (astrocyte OR astrocytes OR microglia OR neuron OR neurons)',
            ),
        ],
        "relevance_terms": [
            ("lysosomal cholesterol", 10),
            ("endolysosomal cholesterol", 10),
            ("cholesterol accumulation", 8),
            ("lipid accumulation", 7),
            ("lipid droplet", 6),
            ("lipid metabolism", 6),
            ("late endosome", 8),
            ("late endosomal", 8),
            ("lysosomal dysfunction", 8),
            ("lysosomal function", 8),
            ("endolysosomal", 6),
            ("cathepsin", 5),
            ("lamp1", 4),
            ("lamp2", 4),
            ("rab7", 5),
            ("tfeb", 5),
            ("sphingolipid", 5),
            ("cholesterol", 4),
            ("autophag", 4),
            ("apoe4", 3),
            ("apoe3", 3),
        ],
    },
}


def get_json(url: str, params: dict[str, Any] | None = None, timeout: int = 25) -> dict[str, Any] | None:
    for attempt in range(3):
        try:
            r = requests.get(url, params=params, headers=HEADERS, timeout=timeout)
            if r.status_code == 200:
                return r.json()
            if r.status_code in (429, 500, 502, 503, 504):
                time.sleep(1.5 * (attempt + 1))
                continue
            return None
        except requests.RequestException:
            time.sleep(1.5 * (attempt + 1))
    return None


def is_review_or_nonprimary(rec: dict[str, Any]) -> bool:
    pt_list = (rec.get("pubTypeList") or {}).get("pubType") or []
    pt_lower = {p.lower() for p in pt_list}
    bad = {"review", "systematic review", "editorial", "comment", "letter", "news", "erratum", "published erratum", "retracted publication", "retraction of publication", "book chapter"}
    if pt_lower & bad:
        return True
    title = (rec.get("title") or "").lower()
    if any(k in title for k in ("a review", "mini-review", "commentary:", "editorial:", "corrigendum", "erratum")):
        return True
    return False


def epmc_search(query: str, page_size: int = 50) -> tuple[int, list[dict[str, Any]]]:
    url = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
    data = get_json(
        url,
        params={
            "query": query,
            "format": "json",
            "resultType": "core",
            "pageSize": page_size,
            "sort": "CITED desc",
        },
    )
    if not data:
        return 0, []
    hit_count = int(data.get("hitCount", 0))
    results = (data.get("resultList") or {}).get("result") or []
    return hit_count, results


def epmc_lookup_pmid(pmid: str) -> dict[str, Any] | None:
    _, results = epmc_search(f"EXT_ID:{pmid} AND SRC:MED", page_size=5)
    for r in results:
        if str(r.get("pmid", "")) == str(pmid):
            return r
    return results[0] if results else None


def epmc_snowball(pmid: str, max_cit: int = 60, max_ref: int = 60) -> tuple[list[str], list[str]]:
    cit_pmids: list[str] = []
    ref_pmids: list[str] = []
    cit = get_json(
        f"https://www.ebi.ac.uk/europepmc/webservices/rest/MED/{pmid}/citations",
        params={"format": "json", "pageSize": max_cit},
    )
    if cit:
        for item in (cit.get("citationList") or {}).get("citation") or []:
            if item.get("source") == "MED" and item.get("id"):
                cit_pmids.append(str(item["id"]))
    time.sleep(0.2)
    ref = get_json(
        f"https://www.ebi.ac.uk/europepmc/webservices/rest/MED/{pmid}/references",
        params={"format": "json", "pageSize": max_ref},
    )
    if ref:
        for item in (ref.get("referenceList") or {}).get("reference") or []:
            if item.get("source") == "MED" and item.get("id"):
                ref_pmids.append(str(item["id"]))
    time.sleep(0.2)
    return cit_pmids, ref_pmids


def score_candidate(rec: dict[str, Any], hyp_cfg: dict[str, Any], sources: set[str]) -> float:
    text = ((rec.get("title") or "") + " " + (rec.get("abstractText") or "")).lower()
    score = 0.0
    for term, weight in hyp_cfg["relevance_terms"]:
        if term in text:
            score += weight
    if str(rec.get("pmid", "")) == hyp_cfg["seed_pmid"]:
        score += 100.0
    if any(s.startswith("seed_") for s in sources):
        score += 4.0
    if rec.get("isOpenAccess") == "Y":
        score += 2.0
    # Require at least APOE mention unless seed
    if "apoe" not in text and "apolipoprotein e" not in text and str(rec.get("pmid", "")) != hyp_cfg["seed_pmid"]:
        score *= 0.2
    return round(score, 2)


def compact_record(rec: dict[str, Any], sources: set[str], score: float) -> dict[str, Any]:
    return {
        "pmid": str(rec.get("pmid") or ""),
        "pmcid": rec.get("pmcid") or "",
        "doi": rec.get("doi") or "",
        "source": rec.get("source") or "",
        "title": rec.get("title") or "",
        "authorString": rec.get("authorString") or "",
        "journal": (rec.get("journalInfo") or {}).get("journal", {}).get("title") or rec.get("journalTitle") or "",
        "pubYear": str(rec.get("pubYear") or ""),
        "pubType": (rec.get("pubTypeList") or {}).get("pubType") or [],
        "isOpenAccess": rec.get("isOpenAccess") or "N",
        "inPMC": rec.get("inPMC") or "N",
        "citedByCount": int(rec.get("citedByCount") or 0),
        "abstractText": rec.get("abstractText") or "",
        "discovery_sources": sorted(sources),
        "relevance_score": score,
    }


def extract_jats_sections(xml_text: str) -> dict[str, Any]:
    """Parse JATS XML into clean plain-text sections, figure legends, and tables."""
    root = ET.fromstring(xml_text)

    def elem_text(el: ET.Element) -> str:
        return re.sub(r"\s+", " ", "".join(el.itertext())).strip()

    abstracts = [elem_text(a) for a in root.findall(".//abstract") if elem_text(a)]
    sections: list[dict[str, str]] = []
    body = root.find(".//body")
    if body is not None:
        for sec in body.findall(".//sec"):
            title_el = sec.find("title")
            sec_title = elem_text(title_el) if title_el is not None else ""
            # Direct paragraphs of this section (avoid duplicating nested sec paragraphs)
            paras = [elem_text(p) for p in sec.findall("p") if elem_text(p)]
            if paras:
                sections.append({"title": sec_title, "text": "\n".join(paras)})
        # Top-level paragraphs directly under body
        top_paras = [elem_text(p) for p in body.findall("p") if elem_text(p)]
        if top_paras:
            sections.insert(0, {"title": "Body", "text": "\n".join(top_paras)})

    figures: list[dict[str, str]] = []
    for fig in root.findall(".//fig"):
        label = elem_text(fig.find("label")) if fig.find("label") is not None else ""
        cap = elem_text(fig.find("caption")) if fig.find("caption") is not None else ""
        if label or cap:
            figures.append({"label": label, "caption": cap})

    tables: list[dict[str, str]] = []
    for tw in root.findall(".//table-wrap"):
        label = elem_text(tw.find("label")) if tw.find("label") is not None else ""
        cap = elem_text(tw.find("caption")) if tw.find("caption") is not None else ""
        tbody = elem_text(tw.find("table")) if tw.find("table") is not None else ""
        if label or cap or tbody:
            tables.append({"label": label, "caption": cap, "content": tbody[:4000]})

    full_plain_parts = []
    if abstracts:
        full_plain_parts.append("=== ABSTRACT ===\n" + "\n".join(abstracts))
    for s in sections:
        full_plain_parts.append(f"=== SECTION: {s['title']} ===\n{s['text']}")
    for f in figures:
        full_plain_parts.append(f"=== FIGURE: {f['label']} ===\n{f['caption']}")
    for t in tables:
        full_plain_parts.append(f"=== TABLE: {t['label']} ===\n{t['caption']}\n{t['content']}")

    return {
        "abstracts": abstracts,
        "sections": sections,
        "figures": figures,
        "tables": tables,
        "full_plain_text": "\n\n".join(full_plain_parts),
    }


def fetch_full_text_for_paper(rec: dict[str, Any]) -> dict[str, Any]:
    """Attempt authorized open full-text retrieval in documented order:
    1. Europe PMC fullTextXML (when PMCID present and isOpenAccess == 'Y')
    2. NCBI PMC efetch XML (when PMCID present)
    3. Unpaywall metadata check (recording OA availability without bypassing 403s)
    4. PubMed efetch XML (authoritative metadata + abstract)
    """
    pmid = rec["pmid"]
    pmcid = rec.get("pmcid") or ""
    doi = rec.get("doi") or ""
    out_path = PAPERS_DIR / f"{pmid}.json"
    if out_path.exists():
        return json.loads(out_path.read_text(encoding="utf-8"))

    attempts: list[dict[str, Any]] = []
    parsed_xml: dict[str, Any] | None = None
    access_route = "abstract_only"

    # Route 1: Europe PMC fullTextXML (only try if PMCID exists and OA == Y; bronze OA returns 500/timeout)
    if pmcid and rec.get("isOpenAccess") == "Y":
        url = f"https://www.ebi.ac.uk/europepmc/webservices/rest/{pmcid}/fullTextXML"
        try:
            r = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=30)
            has_body = r.status_code == 200 and "<body" in r.text
            attempts.append({"route": "EuropePMC_fullTextXML", "url": url, "status": r.status_code, "has_body": has_body, "bytes": len(r.text)})
            if has_body:
                parsed_xml = extract_jats_sections(r.text)
                if len(parsed_xml["full_plain_text"]) > 2000:
                    access_route = "EuropePMC_fullTextXML"
        except requests.RequestException as e:
            attempts.append({"route": "EuropePMC_fullTextXML", "url": url, "error": str(e)})
        time.sleep(0.25)

    # Route 2: NCBI PMC efetch XML
    if access_route == "abstract_only" and pmcid:
        url = f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pmc&id={pmcid}&retmode=xml"
        try:
            r = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=30)
            has_body = r.status_code == 200 and "<body" in r.text
            attempts.append({"route": "NCBI_PMC_efetch_XML", "url": url, "status": r.status_code, "has_body": has_body, "bytes": len(r.text)})
            if has_body:
                parsed_xml = extract_jats_sections(r.text)
                if len(parsed_xml["full_plain_text"]) > 2000:
                    access_route = "NCBI_PMC_efetch_XML"
        except requests.RequestException as e:
            attempts.append({"route": "NCBI_PMC_efetch_XML", "url": url, "error": str(e)})
        time.sleep(0.35)

    # Route 3: Unpaywall check (logs OA locations cleanly; never bypasses 403/paywall)
    unpaywall_info: dict[str, Any] = {}
    if access_route == "abstract_only" and doi:
        u_url = f"https://api.unpaywall.org/v2/{doi}?email={EMAIL}"
        u_data = get_json(u_url, timeout=15)
        if u_data:
            best = u_data.get("best_oa_location") or {}
            unpaywall_info = {
                "is_oa": u_data.get("is_oa"),
                "oa_status": u_data.get("oa_status"),
                "best_oa_pdf": best.get("url_for_pdf"),
                "best_oa_url": best.get("url"),
            }
            attempts.append({"route": "Unpaywall_metadata", "is_oa": u_data.get("is_oa"), "oa_status": u_data.get("oa_status")})
        time.sleep(0.2)

    # Route 4: PubMed authoritative abstract + metadata verification via E-utilities
    pubmed_abstract = rec.get("abstractText") or ""
    if not pubmed_abstract:
        pm_url = f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pubmed&id={pmid}&retmode=xml"
        try:
            r = requests.get(pm_url, headers={"User-Agent": USER_AGENT}, timeout=20)
            if r.status_code == 200:
                pm_root = ET.fromstring(r.text)
                abs_parts = [re.sub(r"\s+", " ", "".join(el.itertext())).strip() for el in pm_root.findall(".//AbstractText")]
                pubmed_abstract = " ".join(p for p in abs_parts if p)
                attempts.append({"route": "NCBI_PubMed_efetch_abstract", "status": 200, "chars": len(pubmed_abstract)})
        except Exception as e:
            attempts.append({"route": "NCBI_PubMed_efetch_abstract", "error": str(e)})
        time.sleep(0.35)

    # Strip HTML tags from EuropePMC abstractText if present
    clean_abstract = re.sub(r"<[^>]+>", "", pubmed_abstract)
    clean_abstract = re.sub(r"\s+", " ", clean_abstract).strip()

    paper_doc = {
        **rec,
        "clean_abstract": clean_abstract,
        "access_route": access_route,
        "has_full_text": access_route != "abstract_only",
        "access_attempts": attempts,
        "unpaywall": unpaywall_info,
        "sections": parsed_xml["sections"] if parsed_xml else [],
        "figures": parsed_xml["figures"] if parsed_xml else [],
        "tables": parsed_xml["tables"] if parsed_xml else [],
        "full_plain_text": (
            parsed_xml["full_plain_text"]
            if parsed_xml and parsed_xml["full_plain_text"]
            else f"=== ABSTRACT ===\n{clean_abstract}"
        ),
    }
    PAPERS_DIR.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(paper_doc, indent=2, ensure_ascii=False), encoding="utf-8")
    return paper_doc


def run_retrieval(hyp_ids: list[str], top_k_fetch: int = 22) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    PAPERS_DIR.mkdir(parents=True, exist_ok=True)

    search_log: dict[str, Any] = {"timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "hypotheses": {}}
    access_audit: dict[str, Any] = {"papers": {}}

    for hid in hyp_ids:
        cfg = HYPOTHESES[hid]
        print(f"\n==================== {hid}: {cfg['short_title']} ====================")
        candidates_raw: dict[str, dict[str, Any]] = {}
        sources_map: dict[str, set[str]] = {}
        query_logs: list[dict[str, Any]] = []

        # 1. Seed paper
        seed_pmid = cfg["seed_pmid"]
        seed_rec = epmc_lookup_pmid(seed_pmid)
        if seed_rec:
            candidates_raw[seed_pmid] = seed_rec
            sources_map.setdefault(seed_pmid, set()).add("seed_official")
            print(f"  [Seed] PMID {seed_pmid} (OA={seed_rec.get('isOpenAccess')}, PMCID={seed_rec.get('pmcid')}): {seed_rec.get('title', '')[:80]}")

        # 2. Targeted Europe PMC queries (both all-MED and OA-filtered)
        for qname, qstr in cfg["queries"]:
            # All PubMed articles
            full_q = f"({qstr}) AND SRC:MED"
            hits, rows = epmc_search(full_q, page_size=40)
            kept = 0
            for r in rows:
                pmid = str(r.get("pmid") or "")
                if not pmid or is_review_or_nonprimary(r):
                    continue
                candidates_raw.setdefault(pmid, r)
                sources_map.setdefault(pmid, set()).add(qname)
                kept += 1
            query_logs.append({"name": qname, "query": full_q, "hitCount": hits, "returned": len(rows), "kept_primary": kept})
            print(f"  [{qname}] hits={hits}, returned={len(rows)}, primary={kept}")
            time.sleep(0.25)

            # Open-Access subset query (ensures OA primary experimental papers aren't buried behind highly-cited reviews)
            oa_q = f"({qstr}) AND SRC:MED AND OPEN_ACCESS:y"
            hits_oa, rows_oa = epmc_search(oa_q, page_size=40)
            kept_oa = 0
            for r in rows_oa:
                pmid = str(r.get("pmid") or "")
                if not pmid or is_review_or_nonprimary(r):
                    continue
                candidates_raw.setdefault(pmid, r)
                sources_map.setdefault(pmid, set()).add(qname + "_OA")
                kept_oa += 1
            query_logs.append({"name": qname + "_OA", "query": oa_q, "hitCount": hits_oa, "returned": len(rows_oa), "kept_primary": kept_oa})
            print(f"  [{qname}_OA] hits={hits_oa}, returned={len(rows_oa)}, primary={kept_oa}")
            time.sleep(0.25)

        # 3. 1-hop citation & reference snowballing from seed PMID
        cit_pmids, ref_pmids = epmc_snowball(seed_pmid, max_cit=60, max_ref=60)
        snowball_ids = [(p, "seed_citation") for p in cit_pmids] + [(p, "seed_reference") for p in ref_pmids]
        new_snow = [p for p, _ in snowball_ids if p not in candidates_raw]
        # Batch lookup up to 80 snowball PMIDs in chunks of 20
        for i in range(0, min(len(new_snow), 80), 20):
            chunk = new_snow[i : i + 20]
            q = " OR ".join(f"EXT_ID:{p}" for p in chunk)
            _, rows = epmc_search(f"({q}) AND SRC:MED", page_size=25)
            for r in rows:
                p = str(r.get("pmid") or "")
                if p and not is_review_or_nonprimary(r):
                    candidates_raw.setdefault(p, r)
            time.sleep(0.25)
        for p, tag in snowball_ids:
            if p in candidates_raw:
                sources_map.setdefault(p, set()).add(tag)
        query_logs.append({
            "name": f"{hid}_snowball_seed_{seed_pmid}",
            "citations_found": len(cit_pmids),
            "references_found": len(ref_pmids),
            "primary_candidates_added": sum(1 for p in set(cit_pmids + ref_pmids) if p in candidates_raw),
        })
        print(f"  [Snowball {seed_pmid}] citations={len(cit_pmids)}, references={len(ref_pmids)}, unique_primary_pool={len(candidates_raw)}")

        # 4. Score and rank candidates
        ranked = []
        for pmid, rec in candidates_raw.items():
            sc = score_candidate(rec, cfg, sources_map.get(pmid, set()))
            ranked.append(compact_record(rec, sources_map.get(pmid, set()), sc))
        ranked.sort(key=lambda x: (-x["relevance_score"], -x["citedByCount"]))

        cand_path = DATA_DIR / f"candidates_{hid}.json"
        cand_path.write_text(json.dumps(ranked, indent=2, ensure_ascii=False), encoding="utf-8")

        # 5. Fetch full text / authoritative abstract for top candidates
        ft_ok = 0
        ft_total = 0
        for item in ranked[:top_k_fetch]:
            doc = fetch_full_text_for_paper(item)
            ft_total += 1
            if doc["has_full_text"]:
                ft_ok += 1
            access_audit["papers"][item["pmid"]] = {
                "pmcid": doc.get("pmcid"),
                "doi": doc.get("doi"),
                "isOpenAccess": doc.get("isOpenAccess"),
                "access_route": doc["access_route"],
                "has_full_text": doc["has_full_text"],
                "text_chars": len(doc["full_plain_text"]),
                "title": doc["title"][:100],
            }
            print(f"    -> PMID {item['pmid']} (score={item['relevance_score']}, OA={item['isOpenAccess']}, route={doc['access_route']}, chars={len(doc['full_plain_text'])}): {item['title'][:72]}")

        search_log["hypotheses"][hid] = {
            "seed_pmid": seed_pmid,
            "queries": query_logs,
            "total_unique_primary_candidates": len(ranked),
            "fetched_top_k": ft_total,
            "full_text_retrieved": ft_ok,
        }

    (DATA_DIR / "search_log.json").write_text(json.dumps(search_log, indent=2, ensure_ascii=False), encoding="utf-8")
    (DATA_DIR / "access_audit.json").write_text(json.dumps(access_audit, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\nRetrieval complete. Logs saved to data/search_log.json and data/access_audit.json.")


def fetch_explicit_pmids(pmids: list[str]) -> None:
    """Fetch full text / authoritative abstract for explicit supplemental PMIDs."""
    PAPERS_DIR.mkdir(parents=True, exist_ok=True)
    for pmid in pmids:
        rec = epmc_lookup_pmid(str(pmid).strip())
        if not rec:
            print(f"  [WARN] PMID {pmid} not found in Europe PMC")
            continue
        item = compact_record(rec, {"targeted_supplemental_query"}, 0.0)
        doc = fetch_full_text_for_paper(item)
        print(
            f"  -> PMID {item['pmid']} (OA={item['isOpenAccess']}, route={doc['access_route']}, "
            f"chars={len(doc['full_plain_text'])}): {item['title'][:72]}"
        )


def main() -> None:
    ap = argparse.ArgumentParser(description="Retrieve APOE4 endosome literature for MecCog Step 1.")
    ap.add_argument("--hypotheses", nargs="+", default=["H1", "H2", "H3", "H4", "H5"], choices=list(HYPOTHESES.keys()))
    ap.add_argument("--top-k", type=int, default=22, help="Top-ranked candidate papers per hypothesis to fetch full text for")
    ap.add_argument("--pmids", nargs="+", default=None, help="Optional explicit supplemental PMIDs to fetch directly")
    args = ap.parse_args()
    if args.pmids:
        fetch_explicit_pmids(args.pmids)
    else:
        run_retrieval(args.hypotheses, top_k_fetch=args.top_k)


if __name__ == "__main__":
    main()
