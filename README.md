# Method

MecCog Step 1 submission (APOE4 Endosome Mechanisms — Hypotheses H1–H5).

- **Team:** Tsinghua-Yisuan-MecCog
- **Team leader:** Junhao Chen (`@yisuanwang`, SIGS, Tsinghua University, `junhao-c24@mails.tsinghua.edu.cn`)
- **Hypothesis:** H1, H2, H3, H4, and H5 (five separate validated `.xlsx` workbooks in `submissions/`)
- **Submission date:** 2026-12-30

---

## 1. Who did the work

An interactive LLM coding agent (`agent`) directed by Junhao Chen (`@yisuanwang`, SIGS, Tsinghua University). Specifically:
- **Junhao Chen** defined the scope, compliance requirements (primary experimental peer-reviewed papers, retention of contradicting/null findings, strict verbatim grounding, zero scraping/403 bypass), and registered on the MecCog portal; Junhao Chen is also responsible for final human spot-check and upload of the workbooks to the Hugging Face submission Space.
- **The interactive coding agent** designed and executed the deterministic Python retrieval pipeline (`src/fetch_literature.py`), ran targeted supplemental Europe PMC searches, read cached full-text JATS XML sections/captions and abstracts (`src/inspect_papers.py`), curated structured JSON evidence tables (`curated/H1_findings.json` through `curated/H5_findings.json`), built the Excel workbooks (`src/build_submissions.py`), and verified every submission with the official validator (`validate_submission.py --strict`) and an independent programmatic verbatim-quote and metadata checker (`src/verify_quotes.py`).

## 2. Model and version

- **Retrieval, curation, and engineering agent:** `gemini-2.5-pro (interactive coding agent)` running in an interactive Linux CLI environment (CPU-only; no external fine-tuning or local GPU inference).
- No multi-agent pipeline was used for curation; all five hypothesis workbooks were produced by the same single-agent workflow with deterministic Python post-verification.

## 3. How papers were found

All literature discovery used two official, rate-limited public biomedical APIs: the **Europe PMC REST API** (`https://www.ebi.ac.uk/europepmc/webservices/rest/search`, `citations`, `references`) and **NCBI E-utilities** (`https://eutils.ncbi.nlm.nih.gov/entrez/eutils/`). Reviews, editorials, comments, and conference abstract books were filtered out programmatically (`is_review_or_nonprimary()` in `src/fetch_literature.py`) to retain peer-reviewed primary experimental studies.

### Systematic queries and snowballing (`data/search_log.json`)

For each hypothesis, we executed structured Boolean queries (both unrestricted `SRC:MED` and `OPEN_ACCESS:y` variants) plus 1-hop backward/forward citation snowballing from each official seed PMID:

| Hypothesis | Seed PMID | Primary Queries Executed (Europe PMC) | Hit Counts (`all` / `OA`) | Unique Primary Pool |
|---|---|---|---|---|
| **H1** (Endosome pH) | `29946028` | `H1_Q1_strict_endosome_pH`, `H1_Q2_NHE6_NHE9_VATPase`, `H1_Q3_lysosomal_endolysosomal_pH`, **`H1_Q4_narrow_human_astrocyte_endosome_pH`** | Q1: `41 / 30`; Q2: `196 / 147`; Q3: `99 / 71`; **Q4: `0 / 0`** | 117 |
| **H2** (ARF6 receptor recycling) | `31641056` | `H2_Q1_ARF6_APOE4`, `H2_Q2_ABCA1_trafficking_recycling`, `H2_Q3_ARF6_astrocyte_strict` | Q1: `58 / 43`; Q2: `442 / 303`; Q3: `47 / 36` | 78 |
| **H3** (Endo-lysosomal aggregation) | `39419029` | `H3_Q1_APOE4_aggregation_endolysosome`, `H3_Q2_ApoE_aggregation_phrase`, `H3_Q3_APOE4_misfolding_acidic_pH` | Q1: `1131 / 847`; Q2: `77 / 44`; Q3: `450 / 290` | 86 |
| **H4** (Tighter receptor adherence) | `30375977` | `H4_Q1_ApoER2_Reelin_IR_recycling`, `H4_Q2_recycling_block_isoelectric`, `H4_Q3_ApoE4_binding_affinity_endosome` | Q1: `528 / 352`; Q2: `210 / 146`; Q3: `546 / 384` | 91 |
| **H5** (Lipid metabolism -> LE/L function) | `37777962` | `H5_Q1_lipid_cholesterol_late_endosome_lysosome`, `H5_Q2_lysosomal_cholesterol_astrocyte_microglia`, `H5_Q3_BMP_Rab7_cathepsin_lipid_APOE4` | Q1: `391 / 304`; Q2: `612 / 492`; Q3: `922 / 748` | 68 |

### Searches that returned zero or unhelpful results

- **`H1_Q4_narrow_human_astrocyte_endosome_pH`** (`(("APOE4") AND ("human astrocytes") AND ("early endosome pH")) AND SRC:MED`): returned **0 hits** (both unrestricted and OA), directly confirming the scarcity of exact-phrase measurements of early endosomal pH specifically in human astrocytes.
- Broad `"ARF6"` + `"APOE4"` Europe PMC searches (`H2_Q1_ARF6_APOE4`, `H2_Q3_ARF6_astrocyte_strict`) returned numerous conference abstract books (e.g., ISEV / ISTH / EBSA poster supplements) and unrelated pathway papers, which were explicitly excluded during screening.

### Targeted supplemental queries

To capture high-value direct mechanistic and contradicting primary papers ranked outside the automated top-20 heuristic cutoffs (e.g., human iPSC microglial lysosomal pH, isogenic human iPSC astrocyte Rab11/endocytosis and cholesterol studies, ARF6 regulation of ABCA1, sortilin trafficking, and LRP1 endosomal trapping), we ran targeted Europe PMC follow-up queries and fetched 10 additional curated PMIDs via `src/fetch_literature.py --pmids`: `22238606`, `27758770`, `32588544`, `33027662`, `34557909`, `34919811`, `34982109`, `35235798`, `40457456`, and `41933339`.

## 4. How full text was obtained

Full-text retrieval followed a strict, authorized open-API order with **no scraping or bypassing of publisher paywalls/HTTP 403 gates**:

1. **Europe PMC `fullTextXML` API** (`/{PMCID}/fullTextXML`) when `isOpenAccess == "Y"` and a `PMCID` was present.
2. **NCBI PMC `efetch` XML API** (`db=pmc&id={PMCID}`) whenever a `PMCID` existed (this legitimately recovered full-text NIH-funded author manuscripts even when Europe PMC flagged `isOpenAccess == "N"`).
3. **Unpaywall REST API** metadata check to record OA availability without scraping 403-protected publisher pages.
4. **PubMed `efetch` XML API** (`db=pubmed`) for authoritative bibliographic metadata, DOIs, and clean abstracts when full text was unavailable.

Direct publisher HTML/PDF pages and several third-party aggregator endpoints returned HTTP 403 or 429 rate limits during exploratory checks; we respected all access controls and fell back cleanly to `abstract_only` with provenance explicitly marked `full_text_unavailable`.

### Empirical access rates (`data/access_audit.json`)

- **Across all 99 cached candidate papers:** **67/99 (67.7%) full-text JATS XML** (`50` via Europe PMC `fullTextXML`, `17` via NCBI PMC `efetch` XML — including `11` NIH manuscripts flagged `OA=N` in Europe PMC) and **32/99 (32.3%) abstract-only**.
- **Across our 57 submitted paper entries (40 unique peer-reviewed PMIDs):** **29/40 unique papers (72.5%)** had full-text JATS XML and **11/40 (27.5%)** were abstract-only (with every abstract-only finding honestly marked `full_text_unavailable` for effect size, p-value, and sample size):
  - **H1:** 11 papers (9 full-text = **81.8%**, 2 abstract-only), 19 findings
  - **H2:** 12 papers (8 full-text = **66.7%**, 4 abstract-only), 15 findings
  - **H3:** 12 papers (8 full-text = **66.7%**, 4 abstract-only), 14 findings
  - **H4:** 10 papers (7 full-text = **70.0%**, 3 abstract-only), 14 findings
  - **H5:** 12 papers (11 full-text = **91.7%**, 1 abstract-only), 16 findings

## 5. What a human checked

- **Programmatic verification (100%):** Every single submitted workbook (`H1`–`H5`, 78 findings total) passed `validate_submission.py --strict` with **0 errors and 0 warnings**, and passed `src/verify_quotes.py` confirming **78/78 (100%) exact verbatim substring matches** against the locally cached official Europe PMC/PubMed XML/abstract text, **100% PMID and DOI match**, and strict provenance honesty (`full_text_unavailable` on every abstract-only paper).
- **Human verification status:** At the time of this repository commit, **no manual human line-by-line audit of all 78 rows has yet been completed**; the workbooks are staged for final human spot-check by Junhao Chen before upload to the MecCog Hugging Face Space. (If Junhao updates any cells after manual review, this section and the commit SHA will be updated accordingly.)

## 6. Anything else

- **Deliberate retention of contradicting, null, and alternative-mechanism findings:** Per MecCog guidelines, we actively retained primary experimental findings that contradict, bound, or complicate each hypothesis:
  - *H1:* Six full-text papers reporting **higher (more alkaline) endosomal/lysosomal pH** or reduced acidic-organelle staining in APOE4 vs APOE3 cells (`40845853`, `32517777`, `41103078`, `40675218`, `42274838`, `40457456`) plus the two NHE6-depletion rescue papers (`34617884`, `30375977`) where further *lowering* endosomal pH rescues ApoE4 recycling defects.
  - *H2:* Human isogenic iPSC astrocytes showing **no change in Rab11 recycling endosomes** (`33027662`), human isogenic iPSC brain endothelial cells showing **unchanged TfR1 recycling rates** (`40845853`), astrocyte ABCA1 cholesterol lipidation reported as **largely unaffected by APOE isoform** (`35235798`), and follow-up proteomics implicating **caveolin-1** alongside ARF6 (`39901180`).
  - *H3:* Boundary conditions showing that **reconstituted HDL-like lipidation protects ApoE4 from aggregation** (`31058310`; POPC/CE(18:1) controls in `39532095`), monomeric uniformity at 1 nM (`42660456`), and age-dependent insolubility in 22-month vs 3-month mouse brain (`28957663`).
  - *H4:* Direct contrast between **similar neutral-pH Apoer2 binding** of ApoE3 and ApoE4 in `30375977` (with prolonged intracellular retention driven by endosomal pH), **tighter IR binding** of ApoE4 > ApoE3 in `28957663` (contradicting the null IR effect in `30375977`), and **both lipApoE3 and lipApoE4 impairing LDLR surface recycling** relative to lipApoE2 in `39532095`.
  - *H5:* **Null E4-vs-E3 difference in bulk lysosomal activity** in isogenic human iPSC astrocytes (`34919811`), **no early defect at 18 DIV** before 25–26 DIV emergence in primary neurons (`40675218`), **lower total cholesterol and HMGCR** in immortalized TR astrocytes (`36358540`), and an **alternative non-lipid TMED5 overflow mechanism** for neuronal APOE4 lysosomal dysfunction (`41103078`).
- **Deliberate exclusions:** Reviews/commentaries, conference abstract books, and peripheral cancer overexpression papers without an APOE3 comparator (e.g., `38274331` in cholangiocarcinoma) were excluded.
- **Formatting and source caveats:** Logarithmic pH-unit shifts (e.g., `+0.14 pH units`, `pH 5.86 vs 4.30`) are preserved verbatim in finding descriptions/quotes rather than converted into misleading percentages in Column L (`Effect size`). In `42274838`, an apparent author typographical inversion in the Fig 4B caption ("lysosomal pH is lower") contradicted the paper's own Results (lower LysoTracker signal in APOE4, Fig 4D) and Discussion ("impaired lysosomal acidity"); we quoted the unambiguous Results text and noted the caption discrepancy in `Experimental system`.
- **Known weakness:** All five official seed papers except H4 (`30375977`) — namely `29946028`, `31641056`, `39419029`, and `37777962` — were accessible only as PubMed/Europe PMC abstracts via open APIs, so quantitative effect sizes/p-values/sample sizes for those four seeds remain `N/A` (`full_text_unavailable`).

---

## Code and prompts

All reproducible code, query logs, curated JSON evidence files, and generated Excel workbooks are included in this repository (raw downloaded publisher JATS XML files in `data/papers/` are excluded from git via `.gitignore` to respect publisher copyrights and can be regenerated deterministically):

- `src/fetch_literature.py` — Europe PMC REST API search, citation/reference snowballing, NCBI PMC/PubMed `efetch` XML retrieval, and Unpaywall audit.
- `src/inspect_papers.py` — Lightweight CLI inspector for candidate rankings and cached paper sections/figures.
- `src/build_submissions.py` — Deterministic Excel workbook builder cloning `templates/submission_template.xlsx` from `curated/H1_findings.json`–`curated/H5_findings.json` and recording the exact git commit SHA on the `Method` sheet.
- `src/verify_quotes.py` — Independent programmatic auditor checking every `.xlsx` workbook's PMIDs, DOIs, exact normalized verbatim quote substrings, and access-route provenance consistency against cached official documents.
- `curated/H1_findings.json` … `curated/H5_findings.json` — Structured, quote-grounded evidence tables for all five hypotheses.
- `data/search_log.json` & `data/access_audit.json` — Complete machine-readable logs of all executed queries (including zero-hit queries) and full-text retrieval routes.
- `submissions/meccog_step1_H1.xlsx` … `submissions/meccog_step1_H5.xlsx` — Final validated MecCog Step 1 Excel workbooks.

### Reproducing from scratch

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 1. Re-fetch primary corpus and supplemental PMIDs via official Europe PMC & NCBI APIs
python src/fetch_literature.py --hypotheses H1 H2 H3 H4 H5 --top-k 20
python src/fetch_literature.py --pmids 22238606 27758770 32588544 33027662 34557909 34919811 34982109 35235798 40457456 41933339

# 2. Rebuild Excel workbooks with the exact git commit SHA
python src/build_submissions.py --hypotheses H1 H2 H3 H4 H5

# 3. Verify 100% verbatim quotes, PMIDs, DOIs, and provenances
python src/verify_quotes.py submissions/meccog_step1_H*.xlsx
```
