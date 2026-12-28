# FDA Regulatory Evidence & eCTD Completeness Framework

`registry/fda_framework.yaml`, `src/fungis_bio_break/pharma/fda.py`, `src/fungis_bio_break/connectors/fda_crl.py`, and `src/fungis_bio_break/pharma/orange_book.py` organize pharmaceutical regulatory evidence across **eCTD Modules 1–5**, **6 FDA administrative/clinical forms**, **9 ICH/FDA guidances**, and **6 development stages** (`PRE_IND`, `IND`, `EOP2`, `PRE_NDA`, `NDA_BLA`, `POST_APPROVAL`).

## Center Routing: CDER vs. CBER for Microbial Modalities

`infer_regulatory_center()` distinguishes:
- **CDER (Center for Drug Evaluation and Research):** Small-molecule fungal/bacterial natural products, semisynthetics (`Rezafungin` NDA 217417, `Ibrexafungerp` NDA 214900, `Daptomycin` NDA 021572), and well-characterized therapeutic proteins. Indexed in `openFDA` (`drug/drugsfda.json`, `label.json`, `enforcement.json`), `fda-crl-archive` (`api.fda.gov/transparency/crl.json`), and the **FDA Orange Book** (`fda-orange-book-zip`: `products.txt`, `patent.txt`, `exclusivity.txt`).
- **CBER (Center for Biologics Evaluation and Research):** Live Biotherapeutic Products (LBPs) and purified spore/bacterial consortia (`SER-109` / `Vowst` STN 125767, `VE303`). Because CBER BLAs do not appear in CDER `drugsfda.json` or the Orange Book, the platform pairs `openFDA` `label.json` with `DailyMed` SPL v2 (`dailymed.py`).

## Complete Response Letters (`fda-crl-archive`) & Orange Book Integration (`v0.8.0`)

- **Complete Response Letters (`connectors/fda_crl.py`):** Normalizes `MM/DD/YYYY` letter dates into bitemporal ISO `public_date`, tags eCTD Module 3/4/5 deficiencies (`CMC_MANUFACTURING`, `CLINICAL_EFFICACY`, `CLINICAL_SAFETY`, `BIOSTATISTICS_DESIGN`, `NONCLINICAL_TOXICOLOGY`), persists rows across `regulatory_documents`, `regulatory_reviews`, and `regulatory_deficiencies`, and feeds `F09`, `F08`, `F01`, `F02`, and `F06` outcome classifications without altering `approval_decisions`.
- **FDA Orange Book Loader (`pharma/orange_book.py`):** Ingests tilde-delimited (`~`) `products.txt` (`latin-1` encoded), `patent.txt`, and `exclusivity.txt` archives, handles `"Approved Prior to Jan 1, 1982"` conservatively as `1981-12-31`, links patents/exclusivity codes onto `regulatory_documents` and `approval_decisions`, enforces `prediction_cutoff`, and writes companion `.txt` variable manifests.

## eCTD Modules 1–5 Mapping

- **Module 1 (Regional Administrative & Labeling):** Tracks `FDA Form 1571` (IND), `Form 1572` (Investigator), `Form 3674` (ClinicalTrials.gov compliance certification), `Form 356h` (NDA/BLA), `Forms 3454/3455` (Investigator financial disclosures), `FD&C Act 745A(a)` binding eCTD submission standards, Orange Book exclusivity/TE status, and CRL correspondence.
- **Module 2 (CTD Overviews & MIDD/AI Summaries):** Tracks published pharmacological/clinical overviews alongside `ICH M15` (MIDD Draft Guidance) and `FDA AI Credibility Draft Guidance (Jan 2025)`.
- **Module 3 (Quality / CMC — Microbial Fermentation & Cell/Spore Banks):** Links fungal/bacterial producer strains (`StrainInfo`, `BacDive`), growth media (`MediaDive`), biosynthetic scaffolds, dosage formulations, `openFDA` manufacturing enforcement recalls (`F08`), and CRL `CMC_MANUFACTURING` citations.
- **Module 4 (Nonclinical Study Reports):** Tracks molecular target and pharmacology lineage under `ICH M3(R2)` (Final Guidance) and CRL `NONCLINICAL_TOXICOLOGY` citations.
- **Module 5 (Clinical Study Reports & Statistical Estimands):** Tracks registered protocols, Phase 3 pivotal evidence, posted results, and CRL `CLINICAL_EFFICACY`/`CLINICAL_SAFETY`/`BIOSTATISTICS_DESIGN` citations under `ICH E3`, `ICH E6(R3)` (Final 2025), `ICH E9(R1)` (Estimands Final 2021), `FDA Bayesian Methodology Guidance`, and `FDA Multiple Endpoints Final Guidance (Oct 2022)`.

## Strict Separation Principle

Every `RegulatoryCompletenessReport` carries `coupled_to_therapeutic_efficacy_probability = False`. Complete regulatory paperwork never inflates clinical efficacy posteriors, and missing public filings for pre-approval programs are reported as documentation gaps rather than efficacy failures.
