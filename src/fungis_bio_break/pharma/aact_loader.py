"""AACT (Aggregate Analysis of ClinicalTrials.gov) bulk relational snapshot loader.

Ingests pipe-delimited (`|`), TSV, or CSV AACT relational exports (either directly from a
`.zip` snapshot archive or an extracted directory) into `PharmaWarehouse` with:
- Full bitemporal `prediction_cutoff` enforcement (`audit_temporal_leakage`),
- Deterministic pharmaceutical entity resolution across interventions and aliases,
- Deep joining of `studies`, `designs`, `sponsors`, `conditions`, `interventions`,
  `design_groups`, `design_outcomes`, `eligibilities`, `brief_summaries`, `result_groups`,
  `outcomes`, `outcome_counts`, `outcome_measurements`, and `outcome_analyses`, and
- Automatic companion `.txt` variable & column manifest generation on both the source
  AACT snapshot and the target 38-table SQLite warehouse.
"""

from __future__ import annotations

import csv
import hashlib
import io
import zipfile
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Any

from pydantic import Field

from fungis_bio_break import __version__
from fungis_bio_break.connectors.clinicaltrials_gov import _try_float, _try_int, parse_pvalue_string
from fungis_bio_break.models import AssertionRecord, Provenance, StrictModel, utc_now
from fungis_bio_break.pharma.models import CanonicalDrug
from fungis_bio_break.pharma.resolution import PharmaceuticalEntityResolver
from fungis_bio_break.pharma.warehouse import PharmaWarehouse
from fungis_bio_break.schema_manifest import generate_variables_manifest

AACT_KNOWN_TABLES = (
    "studies",
    "designs",
    "sponsors",
    "conditions",
    "interventions",
    "design_groups",
    "design_outcomes",
    "eligibilities",
    "brief_summaries",
    "result_groups",
    "outcomes",
    "outcome_counts",
    "outcome_measurements",
    "outcome_analyses",
)


class AACTImportReport(StrictModel):
    schema_version: str = "0.1.0"
    tool_version: str = __version__
    snapshot_path: str
    snapshot_sha256: str
    tables_detected: list[str] = Field(default_factory=list)
    studies_scanned: int = 0
    studies_matched: int = 0
    studies_ingested: int = 0
    temporal_leakage_findings: int = 0
    drugs_resolved: int = 0
    clinical_observations_total: int = 0
    prediction_cutoff: date | None = None
    source_variables_manifest: str
    warehouse_variables_manifest: str | None = None


def _sha256_path(path: Path) -> str:
    hasher = hashlib.sha256()
    if path.is_file():
        with path.open("rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                hasher.update(chunk)
        return hasher.hexdigest()
    for sub in sorted(p for p in path.rglob("*") if p.is_file() and not p.name.endswith("_variables.txt")):
        if sub.name == "variables_schema.txt":
            continue
        hasher.update(sub.relative_to(path).as_posix().encode("utf-8"))
        with sub.open("rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                hasher.update(chunk)
    return hasher.hexdigest()


def _detect_delimiter(header_line: str, filename: str) -> str:
    low = filename.lower()
    if low.endswith(".tsv"):
        return "\t"
    if low.endswith(".csv") and "|" not in header_line:
        return ","
    counts = {d: header_line.count(d) for d in ("|", "\t", ",")}
    best_d, best_cnt = max(counts.items(), key=lambda kv: kv[1])
    return best_d if best_cnt > 0 else "|"


def _read_table_rows(text_content: str, filename: str) -> list[dict[str, str]]:
    lines = [ln for ln in text_content.splitlines() if ln.strip()]
    if not lines:
        return []
    delim = _detect_delimiter(lines[0], filename)
    reader = csv.DictReader(io.StringIO("\n".join(lines)), delimiter=delim)
    rows: list[dict[str, str]] = []
    for raw_row in reader:
        cleaned = {str(k).strip().lower(): (str(v).strip() if v is not None else "") for k, v in raw_row.items() if k}
        rows.append(cleaned)
    return rows


def _load_aact_tables(snapshot_path: Path) -> dict[str, list[dict[str, str]]]:
    if not snapshot_path.exists():
        raise FileNotFoundError(f"AACT snapshot path does not exist: {snapshot_path}")

    tables: dict[str, list[dict[str, str]]] = {}
    if snapshot_path.is_file():
        if not zipfile.is_zipfile(snapshot_path):
            raise ValueError(f"AACT file must be a .zip archive or extracted directory: {snapshot_path}")
        with zipfile.ZipFile(snapshot_path, "r") as zf:
            for info in zf.infolist():
                if info.is_dir():
                    continue
                stem = Path(info.filename).stem.lower()
                ext = Path(info.filename).suffix.lower()
                if stem in AACT_KNOWN_TABLES and ext in {".txt", ".csv", ".tsv"}:
                    content = zf.read(info.filename).decode("utf-8", errors="replace")
                    tables[stem] = _read_table_rows(content, info.filename)
    else:
        for fpath in sorted(snapshot_path.rglob("*")):
            if not fpath.is_file():
                continue
            stem = fpath.stem.lower()
            ext = fpath.suffix.lower()
            if stem in AACT_KNOWN_TABLES and ext in {".txt", ".csv", ".tsv"}:
                tables[stem] = _read_table_rows(fpath.read_text(encoding="utf-8", errors="replace"), fpath.name)

    if "studies" not in tables:
        raise ValueError(f"AACT snapshot at {snapshot_path} is missing required 'studies.(txt|csv|tsv)' table")
    return tables


def _drug_search_terms(drug: CanonicalDrug) -> list[str]:
    terms = [
        drug.canonical_name,
        *drug.generic_names,
        *drug.brand_names,
        *drug.development_codes,
    ]
    return [t.strip().lower() for t in dict.fromkeys(terms) if t and len(t.strip()) >= 3]


def import_aact_snapshot(
    snapshot_path: Path,
    warehouse: PharmaWarehouse,
    *,
    drug_query: str | None = None,
    nct_ids: list[str] | None = None,
    prediction_cutoff: date | None = None,
    max_studies: int | None = None,
) -> AACTImportReport:
    """Load an AACT relational snapshot into `PharmaWarehouse` with bitemporal cutoff & `.txt` variable manifests."""

    tables = _load_aact_tables(snapshot_path)
    snap_sha = _sha256_path(snapshot_path)
    source_var_txt, _ = generate_variables_manifest([snapshot_path])

    resolver = PharmaceuticalEntityResolver()
    target_drug: CanonicalDrug | None = None
    target_terms: list[str] = []
    if drug_query:
        target_drug, _ = resolver.resolve_drug(drug_query)
        target_terms = _drug_search_terms(target_drug)

    allowed_ncts = {n.strip().upper() for n in (nct_ids or []) if n.strip()} or None

    # Index child tables by nct_id
    by_nct: dict[str, dict[str, list[dict[str, str]]]] = defaultdict(lambda: defaultdict(list))
    for tbl_name in AACT_KNOWN_TABLES:
        if tbl_name == "studies" or tbl_name not in tables:
            continue
        for row in tables[tbl_name]:
            nct = row.get("nct_id", "").upper()
            if nct:
                by_nct[nct][tbl_name].append(row)

    provenance = Provenance(
        source="aact",
        source_homepage="https://aact.ctti-clinicaltrials.org/",
        request_url=f"file://{snapshot_path.resolve().as_posix()}",
        query={"drug_query": drug_query, "nct_ids": sorted(allowed_ncts) if allowed_ncts else None},
        raw_path=snapshot_path.name,
        raw_sha256=snap_sha,
        connector_version=__version__,
        license_note="Public domain / open CTTI AACT relational snapshot of ClinicalTrials.gov",
    )

    records_by_drug: dict[str, tuple[CanonicalDrug, list[AssertionRecord]]] = {}
    studies_scanned = 0
    studies_matched = 0

    for srow in tables["studies"]:
        nct_id = srow.get("nct_id", "").upper()
        if not nct_id:
            continue
        studies_scanned += 1
        if allowed_ncts is not None and nct_id not in allowed_ncts:
            continue

        child = by_nct[nct_id]
        intr_rows = child["interventions"]
        cond_rows = child["conditions"]
        spon_rows = child["sponsors"]
        des_rows = child["designs"]
        grp_rows = child["design_groups"]
        dout_rows = child["design_outcomes"]
        elig_rows = child["eligibilities"]
        bsum_rows = child["brief_summaries"]
        rgrp_rows = child["result_groups"]
        out_rows = child["outcomes"]
        ocnt_rows = child["outcome_counts"]
        omeas_rows = child["outcome_measurements"]
        oana_rows = child["outcome_analyses"]

        brief_title = srow.get("brief_title") or ""
        official_title = srow.get("official_title") or ""
        brief_summary = bsum_rows[0].get("description", "") if bsum_rows else ""

        if target_drug is not None:
            haystack = " ".join(
                [
                    brief_title,
                    official_title,
                    brief_summary,
                    *(ir.get("name", "") for ir in intr_rows),
                    *(ir.get("description", "") for ir in intr_rows),
                ]
            ).lower()
            if allowed_ncts is None and not any(term in haystack for term in target_terms):
                continue
            resolved_drug = target_drug
        else:
            drug_intrs = [
                ir.get("name", "")
                for ir in intr_rows
                if ir.get("name")
                and ir.get("intervention_type", "DRUG").upper() in {"DRUG", "BIOLOGICAL", "DIETARY_SUPPLEMENT", ""}
            ]
            primary_intr = drug_intrs[0] if drug_intrs else (intr_rows[0].get("name", "") if intr_rows else nct_id)
            resolved_drug, _ = resolver.resolve_drug(primary_intr or nct_id)

        studies_matched += 1

        lead_sponsors = [
            sr.get("name", "") for sr in spon_rows if sr.get("lead_or_collaborator", "lead").lower() == "lead"
        ]
        lead_sponsor = lead_sponsors[0] if lead_sponsors else (spon_rows[0].get("name", "") if spon_rows else "unknown")
        des = des_rows[0] if des_rows else {}
        elig = elig_rows[0] if elig_rows else {}

        interventions = [
            {
                "type": ir.get("intervention_type") or "DRUG",
                "name": ir.get("name"),
                "description": ir.get("description"),
                "other_names": [],
            }
            for ir in intr_rows
        ]
        arms = [
            {
                "label": gr.get("title") or f"Group {idx + 1}",
                "type": gr.get("group_type") or "EXPERIMENTAL",
                "description": gr.get("description") or "",
                "interventions": [i["name"] for i in interventions if i.get("name")],
            }
            for idx, gr in enumerate(grp_rows)
        ]

        primary_outcomes = [
            {
                "measure": dr.get("measure"),
                "timeFrame": dr.get("time_frame"),
                "description": dr.get("description"),
            }
            for dr in dout_rows
            if "PRIMARY" in (dr.get("outcome_type") or "PRIMARY").upper()
        ]
        secondary_outcomes = [
            {
                "measure": dr.get("measure"),
                "timeFrame": dr.get("time_frame"),
                "description": dr.get("description"),
            }
            for dr in dout_rows
            if "SECONDARY" in (dr.get("outcome_type") or "").upper()
        ]

        # Reconstruct structured outcome_measures with arm denominators, measurements, and p-value analyses
        rgrp_by_code = {
            rg.get("ctgov_group_code") or rg.get("id") or f"OG{i}": rg for i, rg in enumerate(rgrp_rows)
        }
        ocnt_by_out: dict[str, list[dict[str, str]]] = defaultdict(list)
        for oc in ocnt_rows:
            ocnt_by_out[oc.get("outcome_id", "")].append(oc)
        omeas_by_out: dict[str, list[dict[str, str]]] = defaultdict(list)
        for om_r in omeas_rows:
            omeas_by_out[om_r.get("outcome_id", "")].append(om_r)
        oana_by_out: dict[str, list[dict[str, str]]] = defaultdict(list)
        for oa in oana_rows:
            oana_by_out[oa.get("outcome_id", "")].append(oa)

        outcome_measures: list[dict[str, Any]] = []
        for out_r in out_rows:
            oid = out_r.get("id", "")
            grp_map: dict[str, dict[str, Any]] = {}
            for oc in ocnt_by_out.get(oid, []):
                gcode = oc.get("ctgov_group_code") or "OG000"
                rg_meta = rgrp_by_code.get(gcode, {})
                g_entry = grp_map.setdefault(
                    gcode,
                    {
                        "group_id": gcode,
                        "title": rg_meta.get("title") or gcode,
                        "description": rg_meta.get("description"),
                        "denominator": None,
                        "denominator_units": oc.get("units") or "Participants",
                        "measurements": [],
                    },
                )
                if g_entry["denominator"] is None:
                    g_entry["denominator"] = _try_int(oc.get("count"))

            for om_m in omeas_by_out.get(oid, []):
                gcode = om_m.get("ctgov_group_code") or "OG000"
                rg_meta = rgrp_by_code.get(gcode, {})
                g_entry = grp_map.setdefault(
                    gcode,
                    {
                        "group_id": gcode,
                        "title": rg_meta.get("title") or gcode,
                        "description": rg_meta.get("description"),
                        "denominator": None,
                        "denominator_units": om_m.get("units"),
                        "measurements": [],
                    },
                )
                raw_val = om_m.get("param_value_num") or om_m.get("param_value")
                lbl = " / ".join(
                    p for p in (om_m.get("classification"), om_m.get("category"), om_m.get("title")) if p
                ) or (out_r.get("title") or "outcome_value")
                g_entry["measurements"].append(
                    {
                        "label": lbl,
                        "value": raw_val,
                        "numeric_value": _try_float(raw_val),
                        "spread": _try_float(om_m.get("dispersion_value_num")),
                        "lower_limit": _try_float(om_m.get("dispersion_lower_limit")),
                        "upper_limit": _try_float(om_m.get("dispersion_upper_limit")),
                    }
                )

            analyses: list[dict[str, Any]] = []
            for oa in oana_by_out.get(oid, []):
                mod = (oa.get("p_value_modifier") or "").strip()
                pval_str = f"{mod}{oa.get('p_value', '')}".strip() if oa.get("p_value") else ""
                p_num, p_op = parse_pvalue_string(pval_str)
                sig_005: bool | None = None
                if p_num is not None:
                    sig_005 = False if p_op in {">", ">="} else (p_num < 0.05)
                ni_type = oa.get("non_inferiority_type") or None
                analyses.append(
                    {
                        "group_ids": list(grp_map.keys()),
                        "group_description": oa.get("groups_description") or None,
                        "tested_non_inferiority": bool(ni_type and "NON_INFERIORITY" in ni_type.upper()),
                        "non_inferiority_type": ni_type,
                        "non_inferiority_comment": oa.get("non_inferiority_description") or None,
                        "p_value_raw": pval_str or None,
                        "p_value_numeric": p_num,
                        "p_value_operator": p_op,
                        "p_value_comment": oa.get("p_value_description") or None,
                        "statistically_significant_005": sig_005,
                        "statistical_method": oa.get("method") or None,
                        "statistical_comment": oa.get("method_description") or None,
                        "param_type": oa.get("param_type") or None,
                        "param_value": _try_float(oa.get("param_value")),
                        "ci_pct": _try_float(oa.get("ci_percent")),
                        "ci_num_sides": oa.get("ci_n_sides") or None,
                        "ci_lower": _try_float(oa.get("ci_lower_limit")),
                        "ci_upper": _try_float(oa.get("ci_upper_limit")),
                        "estimate_comment": None,
                    }
                )

            raw_otype = (out_r.get("outcome_type") or "PRIMARY").upper()
            norm_otype = (
                "PRIMARY"
                if "PRIMARY" in raw_otype
                else ("SECONDARY" if "SECONDARY" in raw_otype else raw_otype)
            )
            outcome_measures.append(
                {
                    "type": norm_otype,
                    "title": out_r.get("title"),
                    "description": out_r.get("description") or None,
                    "time_frame": out_r.get("time_frame") or None,
                    "population_description": out_r.get("population") or None,
                    "reporting_status": "POSTED",
                    "param_type": out_r.get("param_type") or None,
                    "dispersion_type": out_r.get("dispersion_type") or None,
                    "unit_of_measure": out_r.get("units") or None,
                    "groups": list(grp_map.values()),
                    "analyses": analyses,
                }
            )

        first_post = srow.get("study_first_posted_date") or srow.get("first_received_date") or None
        res_post = srow.get("results_first_posted_date") or None
        last_post = srow.get("last_update_posted_date") or first_post
        enroll_cnt = _try_int(srow.get("enrollment"))
        enroll_type = (srow.get("enrollment_type") or "").upper() or None

        rec = AssertionRecord(
            record_id=f"aact:{nct_id}",
            source="aact",
            source_record_id=nct_id,
            record_type="clinical_trial",
            title=official_title or brief_title or nct_id,
            source_url=f"https://clinicaltrials.gov/study/{nct_id}",
            taxa=[],
            attributes={
                "nct_id": nct_id,
                "brief_title": brief_title or None,
                "official_title": official_title or None,
                "lead_sponsor": lead_sponsor,
                "overall_status": (srow.get("overall_status") or "UNKNOWN").upper(),
                "why_stopped": srow.get("why_stopped") or None,
                "study_type": (srow.get("study_type") or "INTERVENTIONAL").upper(),
                "phase": srow.get("phase") or "UNSPECIFIED",
                "allocation": des.get("allocation") or None,
                "intervention_model": des.get("intervention_model") or None,
                "primary_purpose": des.get("primary_purpose") or None,
                "masking": des.get("masking") or None,
                "enrollment_count": enroll_cnt,
                "enrollment_type": enroll_type,
                "start_date": srow.get("start_date") or None,
                "primary_completion_date": srow.get("primary_completion_date") or None,
                "completion_date": srow.get("completion_date") or None,
                "first_post_date": first_post,
                "results_first_post_date": res_post,
                "last_update_post_date": last_post,
                "public_date": first_post or last_post,
                "has_results": bool(res_post or outcome_measures),
                "conditions": [cr["name"] for cr in cond_rows if cr.get("name")],
                "interventions": interventions,
                "arms": arms,
                "primary_outcomes": primary_outcomes,
                "secondary_outcomes": secondary_outcomes,
                "outcome_measures": outcome_measures,
                "eligibility": {
                    "sex": elig.get("gender") or elig.get("sex") or None,
                    "minimumAge": elig.get("minimum_age") or None,
                    "maximumAge": elig.get("maximum_age") or None,
                    "eligibilityCriteria": elig.get("criteria") or None,
                },
                "brief_summary": brief_summary or None,
                "version": f"aact:{snap_sha[:12]}",
            },
            provenance=provenance,
        )
        bucket = records_by_drug.setdefault(resolved_drug.drug_id, (resolved_drug, []))
        bucket[1].append(rec)

        if max_studies is not None and studies_matched >= max_studies:
            break

    studies_ingested = 0
    leakage_total = 0

    for _, (drug_obj, drug_recs) in records_by_drug.items():
        warehouse.upsert_drug(drug_obj)
        if prediction_cutoff is not None:
            eligible_recs, findings = warehouse.audit_temporal_leakage(drug_recs, prediction_cutoff)
            leakage_total += len(findings)
        else:
            eligible_recs = drug_recs
        if eligible_recs:
            cond_list = eligible_recs[0].attributes.get("conditions") or []
            ind_name = str(cond_list[0]) if cond_list else None
            counts = warehouse.ingest_assertion_records(
                eligible_recs,
                drug_id=drug_obj.drug_id,
                indication_name=ind_name,
            )
            studies_ingested += counts.get("clinical_trials", 0)

    warehouse.record_audit_event(
        "aact_snapshot_imported",
        "aact_loader",
        "aact_snapshot",
        snap_sha[:16],
        {
            "snapshot_path": str(snapshot_path),
            "studies_scanned": studies_scanned,
            "studies_matched": studies_matched,
            "studies_ingested": studies_ingested,
            "prediction_cutoff": prediction_cutoff.isoformat() if prediction_cutoff else None,
            "recorded_at": utc_now().isoformat(),
        },
    )
    wh_var_txt = warehouse.write_variables_manifest()
    obs_total_row = warehouse.conn.execute("SELECT COUNT(*) AS c FROM clinical_observations").fetchone()
    obs_total = int(obs_total_row["c"]) if obs_total_row else 0

    return AACTImportReport(
        snapshot_path=str(snapshot_path),
        snapshot_sha256=snap_sha,
        tables_detected=sorted(tables.keys()),
        studies_scanned=studies_scanned,
        studies_matched=studies_matched,
        studies_ingested=studies_ingested,
        temporal_leakage_findings=leakage_total,
        drugs_resolved=len(records_by_drug),
        clinical_observations_total=obs_total,
        prediction_cutoff=prediction_cutoff,
        source_variables_manifest=str(source_var_txt),
        warehouse_variables_manifest=str(wh_var_txt) if wh_var_txt else None,
    )
