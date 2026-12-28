"""Three-layer (Bronze -> Silver -> Gold) bitemporal pharmaceutical research warehouse.

Uses Python's built-in SQLite 3.45+ engine (with FTS5 and strict foreign keys) so that
the full 38-entity relational warehouse operates offline in `pip install .` without
external servers, and optionally mirrors Silver/Gold tables into DuckDB + Parquet when
the `[analytics]` or `[pharma]` extra is installed.
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from datetime import date
from pathlib import Path
from typing import Any

from fungis_bio_break.models import AssertionRecord, utc_now
from fungis_bio_break.pharma.models import (
    BayesianConfidenceAssessment,
    CanonicalDrug,
    ChallengeFinding,
    ClaimVerification,
    EvidenceClaim,
    ExpertOverrideRecord,
    OutcomeClassification,
    PredictionRecord,
    TemporalLeakageFinding,
)

SECTION_8_ENTITIES: tuple[str, ...] = (
    "drugs",
    "drug_aliases",
    "indications",
    "therapeutic_areas",
    "biological_targets",
    "organizations",
    "clinical_trials",
    "trial_versions",
    "trial_arms",
    "trial_endpoints",
    "clinical_observations",
    "patient_population_summaries",
    "publications",
    "regulatory_documents",
    "regulatory_reviews",
    "regulatory_deficiencies",
    "approval_decisions",
    "evidence_sources",
    "evidence_claims",
    "evidence_relationships",
    "evidence_verifications",
    "conflicting_evidence",
    "failure_reasons",
    "outcome_classifications",
    "study_similarity_scores",
    "research_questions",
    "research_sessions",
    "research_reports",
    "prediction_records",
    "expert_assessments",
    "model_registry",
    "model_versions",
    "validation_results",
    "confidence_history",
    "data_quality_findings",
    "audit_events",
)

MICROBIAL_BRIDGE_ENTITIES: tuple[str, ...] = (
    "microbial_origins",
    "biosynthetic_lineages",
)

ALL_WAREHOUSE_TABLES: tuple[str, ...] = SECTION_8_ENTITIES + MICROBIAL_BRIDGE_ENTITIES

MIGRATIONS: tuple[tuple[int, str, str], ...] = (
    (
        1,
        "001_core_pharma_and_microbial_entities",
        """
        CREATE TABLE IF NOT EXISTS drugs (
            drug_id TEXT PRIMARY KEY,
            canonical_name TEXT NOT NULL,
            rxcui TEXT,
            chembl_id TEXT,
            pubchem_cid TEXT,
            chebi_id TEXT,
            inchikey TEXT,
            unii TEXT,
            distinct_formulations_json TEXT NOT NULL DEFAULT '[]',
            resolution_method TEXT NOT NULL DEFAULT 'deterministic_id',
            resolution_confidence REAL NOT NULL DEFAULT 1.0,
            valid_from TEXT NOT NULL,
            valid_to TEXT,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS drug_aliases (
            alias_id TEXT PRIMARY KEY,
            drug_id TEXT NOT NULL REFERENCES drugs(drug_id),
            alias_name TEXT NOT NULL,
            alias_type TEXT NOT NULL,
            source_id TEXT NOT NULL,
            confidence REAL NOT NULL DEFAULT 1.0,
            valid_from TEXT NOT NULL,
            valid_to TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_drug_aliases_name ON drug_aliases(LOWER(alias_name));

        CREATE TABLE IF NOT EXISTS microbial_origins (
            origin_id TEXT PRIMARY KEY,
            drug_id TEXT NOT NULL REFERENCES drugs(drug_id),
            organism_name TEXT NOT NULL,
            organism_group TEXT NOT NULL,
            relationship_role TEXT NOT NULL,
            modality TEXT NOT NULL,
            ncbi_taxon_id INTEGER,
            gbif_usage_key TEXT,
            strain_identifier TEXT,
            bacdive_id TEXT,
            mediadive_medium_id TEXT,
            notes TEXT NOT NULL DEFAULT ''
        );

        CREATE TABLE IF NOT EXISTS biosynthetic_lineages (
            lineage_id TEXT PRIMARY KEY,
            drug_id TEXT NOT NULL REFERENCES drugs(drug_id),
            scaffold_class TEXT NOT NULL,
            mibig_bgc_id TEXT,
            chebi_id TEXT,
            chembl_id TEXT,
            pubchem_cid TEXT,
            inchikey TEXT,
            target_gene_or_protein TEXT,
            target_uniprot_id TEXT,
            target_pdb_id TEXT,
            resistance_catalog_ref TEXT
        );

        CREATE TABLE IF NOT EXISTS therapeutic_areas (
            therapeutic_area_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            ontology_code TEXT
        );

        CREATE TABLE IF NOT EXISTS indications (
            indication_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            therapeutic_area_id TEXT REFERENCES therapeutic_areas(therapeutic_area_id),
            mesh_id TEXT,
            icd10_code TEXT
        );

        CREATE TABLE IF NOT EXISTS biological_targets (
            target_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            organism_group TEXT NOT NULL DEFAULT 'human_or_pathogen',
            uniprot_id TEXT,
            interpro_id TEXT,
            pdb_id TEXT,
            mechanism_class TEXT
        );

        CREATE TABLE IF NOT EXISTS organizations (
            organization_id TEXT PRIMARY KEY,
            canonical_name TEXT NOT NULL,
            org_type TEXT NOT NULL DEFAULT 'sponsor',
            parent_organization_id TEXT,
            valid_from TEXT NOT NULL,
            valid_to TEXT
        );
        """,
    ),
    (
        2,
        "002_bitemporal_clinical_and_regulatory_tables",
        """
        CREATE TABLE IF NOT EXISTS evidence_sources (
            evidence_source_id TEXT PRIMARY KEY,
            upstream_source TEXT NOT NULL,
            source_record_id TEXT NOT NULL,
            document_identifier TEXT NOT NULL,
            source_url TEXT,
            raw_path TEXT,
            raw_sha256 TEXT,
            event_date TEXT,
            public_date TEXT NOT NULL,
            ingestion_date TEXT NOT NULL,
            valid_from TEXT NOT NULL,
            valid_to TEXT,
            source_version TEXT NOT NULL DEFAULT 'v1',
            license_note TEXT NOT NULL DEFAULT '',
            evidence_accessibility TEXT NOT NULL DEFAULT 'public_open'
        );
        CREATE INDEX IF NOT EXISTS idx_evidence_sources_public_date ON evidence_sources(public_date);

        CREATE TABLE IF NOT EXISTS clinical_trials (
            clinical_trial_id TEXT PRIMARY KEY,
            nct_id TEXT UNIQUE,
            drug_id TEXT REFERENCES drugs(drug_id),
            indication_id TEXT REFERENCES indications(indication_id),
            sponsor_organization_id TEXT REFERENCES organizations(organization_id),
            title TEXT NOT NULL,
            phase TEXT NOT NULL DEFAULT 'UNSPECIFIED',
            overall_status TEXT NOT NULL DEFAULT 'UNKNOWN',
            study_type TEXT NOT NULL DEFAULT 'INTERVENTIONAL',
            allocation TEXT,
            masking TEXT,
            enrollment_count INTEGER,
            enrollment_type TEXT,
            why_stopped TEXT,
            start_date TEXT,
            primary_completion_date TEXT,
            completion_date TEXT,
            first_post_date TEXT NOT NULL,
            results_first_post_date TEXT,
            last_update_post_date TEXT NOT NULL,
            has_results INTEGER NOT NULL DEFAULT 0,
            evidence_source_id TEXT REFERENCES evidence_sources(evidence_source_id)
        );

        CREATE TABLE IF NOT EXISTS trial_versions (
            trial_version_id TEXT PRIMARY KEY,
            clinical_trial_id TEXT NOT NULL REFERENCES clinical_trials(clinical_trial_id),
            version_label TEXT NOT NULL,
            overall_status TEXT NOT NULL,
            enrollment_count INTEGER,
            enrollment_type TEXT,
            why_stopped TEXT,
            has_results INTEGER NOT NULL DEFAULT 0,
            public_date TEXT NOT NULL,
            valid_from TEXT NOT NULL,
            valid_to TEXT,
            snapshot_json TEXT NOT NULL,
            evidence_source_id TEXT REFERENCES evidence_sources(evidence_source_id)
        );
        CREATE INDEX IF NOT EXISTS idx_trial_versions_temporal
            ON trial_versions(clinical_trial_id, public_date, valid_from);

        CREATE TABLE IF NOT EXISTS trial_arms (
            arm_id TEXT PRIMARY KEY,
            clinical_trial_id TEXT NOT NULL REFERENCES clinical_trials(clinical_trial_id),
            arm_label TEXT NOT NULL,
            arm_type TEXT NOT NULL DEFAULT 'EXPERIMENTAL',
            interventions_json TEXT NOT NULL DEFAULT '[]',
            description TEXT NOT NULL DEFAULT ''
        );

        CREATE TABLE IF NOT EXISTS trial_endpoints (
            endpoint_id TEXT PRIMARY KEY,
            clinical_trial_id TEXT NOT NULL REFERENCES clinical_trials(clinical_trial_id),
            endpoint_tier TEXT NOT NULL,
            measure TEXT NOT NULL,
            time_frame TEXT NOT NULL DEFAULT '',
            description TEXT NOT NULL DEFAULT ''
        );

        CREATE TABLE IF NOT EXISTS clinical_observations (
            observation_id TEXT PRIMARY KEY,
            drug_id TEXT NOT NULL REFERENCES drugs(drug_id),
            indication_id TEXT REFERENCES indications(indication_id),
            clinical_trial_id TEXT REFERENCES clinical_trials(clinical_trial_id),
            endpoint_id TEXT REFERENCES trial_endpoints(endpoint_id),
            arm_label TEXT NOT NULL,
            metric_name TEXT NOT NULL,
            original_value REAL NOT NULL,
            original_unit TEXT NOT NULL,
            normalized_value REAL NOT NULL,
            normalized_unit TEXT NOT NULL,
            events INTEGER,
            denominator INTEGER,
            ci_lower REAL,
            ci_upper REAL,
            p_value REAL,
            observation_date TEXT NOT NULL,
            public_date TEXT NOT NULL,
            origin_kind TEXT NOT NULL DEFAULT 'reported',
            source_location TEXT NOT NULL,
            evidence_source_id TEXT REFERENCES evidence_sources(evidence_source_id)
        );

        CREATE TABLE IF NOT EXISTS patient_population_summaries (
            population_id TEXT PRIMARY KEY,
            clinical_trial_id TEXT NOT NULL REFERENCES clinical_trials(clinical_trial_id),
            eligible_sex TEXT,
            minimum_age TEXT,
            maximum_age TEXT,
            criteria_text TEXT NOT NULL DEFAULT '',
            analysis_population TEXT NOT NULL DEFAULT 'unspecified',
            baseline_json TEXT NOT NULL DEFAULT '{}'
        );

        CREATE TABLE IF NOT EXISTS publications (
            publication_id TEXT PRIMARY KEY,
            pmid TEXT,
            pmcid TEXT,
            doi TEXT,
            clinical_trial_id TEXT REFERENCES clinical_trials(clinical_trial_id),
            drug_id TEXT REFERENCES drugs(drug_id),
            title TEXT NOT NULL,
            journal TEXT,
            pub_date TEXT NOT NULL,
            publication_types_json TEXT NOT NULL DEFAULT '[]',
            is_retracted INTEGER NOT NULL DEFAULT 0,
            correction_notes TEXT NOT NULL DEFAULT '',
            evidence_source_id TEXT REFERENCES evidence_sources(evidence_source_id)
        );

        CREATE TABLE IF NOT EXISTS regulatory_documents (
            regulatory_doc_id TEXT PRIMARY KEY,
            drug_id TEXT REFERENCES drugs(drug_id),
            application_number TEXT,
            doc_type TEXT NOT NULL,
            ectd_module INTEGER,
            title TEXT NOT NULL,
            sponsor_name TEXT,
            public_date TEXT NOT NULL,
            raw_metadata_json TEXT NOT NULL DEFAULT '{}',
            evidence_source_id TEXT REFERENCES evidence_sources(evidence_source_id)
        );

        CREATE TABLE IF NOT EXISTS regulatory_reviews (
            review_id TEXT PRIMARY KEY,
            regulatory_doc_id TEXT NOT NULL REFERENCES regulatory_documents(regulatory_doc_id),
            discipline TEXT NOT NULL,
            summary TEXT NOT NULL,
            review_date TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS regulatory_deficiencies (
            deficiency_id TEXT PRIMARY KEY,
            drug_id TEXT NOT NULL REFERENCES drugs(drug_id),
            regulatory_doc_id TEXT REFERENCES regulatory_documents(regulatory_doc_id),
            deficiency_category TEXT NOT NULL,
            ectd_module INTEGER,
            description TEXT NOT NULL,
            public_date TEXT NOT NULL,
            resolved INTEGER NOT NULL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS approval_decisions (
            decision_id TEXT PRIMARY KEY,
            drug_id TEXT NOT NULL REFERENCES drugs(drug_id),
            indication_id TEXT REFERENCES indications(indication_id),
            application_number TEXT NOT NULL,
            regulatory_center TEXT NOT NULL DEFAULT 'CDER',
            decision_type TEXT NOT NULL,
            decision_date TEXT NOT NULL,
            public_date TEXT NOT NULL,
            evidence_source_id TEXT REFERENCES evidence_sources(evidence_source_id)
        );
        """,
    ),
    (
        3,
        "003_claims_outcomes_analytics_models_and_audit",
        """
        CREATE TABLE IF NOT EXISTS evidence_claims (
            claim_id TEXT PRIMARY KEY,
            drug_id TEXT NOT NULL REFERENCES drugs(drug_id),
            indication TEXT,
            clinical_trial_id TEXT,
            statement TEXT NOT NULL,
            origin_kind TEXT NOT NULL,
            supporting_sources_json TEXT NOT NULL,
            quotes_json TEXT NOT NULL DEFAULT '[]',
            public_date TEXT NOT NULL,
            valid_from TEXT NOT NULL,
            valid_to TEXT
        );

        CREATE TABLE IF NOT EXISTS evidence_relationships (
            relationship_id TEXT PRIMARY KEY,
            subject_type TEXT NOT NULL,
            subject_id TEXT NOT NULL,
            predicate TEXT NOT NULL,
            object_type TEXT NOT NULL,
            object_id TEXT NOT NULL,
            evidence_source_id TEXT,
            evidence_date TEXT NOT NULL,
            evidence_quality TEXT NOT NULL DEFAULT 'moderate',
            verification_status TEXT NOT NULL DEFAULT 'VERIFIED',
            contradictory_flag INTEGER NOT NULL DEFAULT 0,
            context_json TEXT NOT NULL DEFAULT '{}'
        );
        CREATE INDEX IF NOT EXISTS idx_kg_subject ON evidence_relationships(subject_id, predicate);
        CREATE INDEX IF NOT EXISTS idx_kg_object ON evidence_relationships(object_id, predicate);

        CREATE TABLE IF NOT EXISTS evidence_verifications (
            verification_id TEXT PRIMARY KEY,
            claim_id TEXT NOT NULL REFERENCES evidence_claims(claim_id),
            status TEXT NOT NULL,
            citation_exists INTEGER NOT NULL,
            source_authentic INTEGER NOT NULL,
            numerics_verified INTEGER NOT NULL,
            temporally_valid INTEGER NOT NULL,
            not_retracted INTEGER NOT NULL,
            independent_sources_count INTEGER NOT NULL,
            verifier_model_or_rule TEXT NOT NULL,
            rationale TEXT NOT NULL,
            verified_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS conflicting_evidence (
            conflict_id TEXT PRIMARY KEY,
            drug_id TEXT NOT NULL REFERENCES drugs(drug_id),
            primary_claim_id TEXT,
            category TEXT NOT NULL,
            severity TEXT NOT NULL,
            counter_evidence_summary TEXT NOT NULL,
            supporting_sources_json TEXT NOT NULL,
            recommended_status TEXT NOT NULL,
            recorded_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS failure_reasons (
            failure_reason_id TEXT PRIMARY KEY,
            drug_id TEXT NOT NULL REFERENCES drugs(drug_id),
            clinical_trial_id TEXT,
            failure_code TEXT NOT NULL,
            failure_scope TEXT NOT NULL,
            mechanism_summary TEXT NOT NULL,
            public_date TEXT NOT NULL,
            supporting_sources_json TEXT NOT NULL DEFAULT '[]'
        );

        CREATE TABLE IF NOT EXISTS outcome_classifications (
            classification_id TEXT PRIMARY KEY,
            drug_id TEXT NOT NULL REFERENCES drugs(drug_id),
            indication TEXT NOT NULL,
            clinical_trial_id TEXT,
            codes_json TEXT NOT NULL,
            failure_scope TEXT NOT NULL,
            evidence_status TEXT NOT NULL,
            rationale TEXT NOT NULL,
            supporting_sources_json TEXT NOT NULL,
            as_of_date TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS study_similarity_scores (
            similarity_id TEXT PRIMARY KEY,
            query_study_id TEXT NOT NULL,
            reference_study_id TEXT NOT NULL,
            weight_profile_version TEXT NOT NULL,
            overall_similarity REAL NOT NULL,
            data_coverage REAL NOT NULL,
            borrowing_justified INTEGER NOT NULL DEFAULT 0,
            dimensions_json TEXT NOT NULL,
            computed_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS research_questions (
            question_id TEXT PRIMARY KEY,
            drug_id TEXT NOT NULL,
            indication TEXT NOT NULL,
            question_text TEXT NOT NULL,
            success_criteria TEXT NOT NULL,
            prediction_cutoff TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS research_sessions (
            session_id TEXT PRIMARY KEY,
            question_id TEXT NOT NULL REFERENCES research_questions(question_id),
            status TEXT NOT NULL,
            steps_completed_json TEXT NOT NULL,
            stopping_reason TEXT NOT NULL,
            started_at TEXT NOT NULL,
            completed_at TEXT
        );

        CREATE TABLE IF NOT EXISTS research_reports (
            report_id TEXT PRIMARY KEY,
            session_id TEXT NOT NULL REFERENCES research_sessions(session_id),
            drug_id TEXT NOT NULL,
            prediction_cutoff TEXT NOT NULL,
            report_json TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS prediction_records (
            prediction_id TEXT PRIMARY KEY,
            drug_id TEXT NOT NULL,
            indication TEXT NOT NULL,
            clinical_trial_id TEXT,
            target_event TEXT NOT NULL,
            forecaster_name TEXT NOT NULL,
            forecaster_version TEXT NOT NULL,
            prediction_cutoff TEXT NOT NULL,
            predicted_probability REAL,
            abstained INTEGER NOT NULL DEFAULT 0,
            ci_lower REAL,
            ci_upper REAL,
            evidence_snapshot_sha256 TEXT NOT NULL,
            memorization_risk INTEGER NOT NULL DEFAULT 0,
            observed_outcome INTEGER,
            observed_date TEXT,
            recorded_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS expert_assessments (
            review_id TEXT PRIMARY KEY,
            prediction_id TEXT NOT NULL REFERENCES prediction_records(prediction_id),
            reviewer_identifier TEXT NOT NULL,
            review_category TEXT NOT NULL,
            original_model_probability REAL,
            evidence_snapshot_sha256 TEXT NOT NULL,
            independent_expert_probability REAL NOT NULL,
            expert_confidence REAL NOT NULL,
            disagreement_reason TEXT NOT NULL,
            proposed_override_probability REAL NOT NULL,
            final_decision TEXT NOT NULL,
            final_probability REAL,
            observed_outcome INTEGER,
            recorded_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS model_registry (
            model_id TEXT PRIMARY KEY,
            hf_repo_id TEXT NOT NULL,
            task TEXT NOT NULL,
            license TEXT NOT NULL,
            commercial_safe INTEGER NOT NULL,
            runtime_tier TEXT NOT NULL,
            knowledge_cutoff TEXT
        );

        CREATE TABLE IF NOT EXISTS model_versions (
            model_version_id TEXT PRIMARY KEY,
            model_id TEXT NOT NULL REFERENCES model_registry(model_id),
            pinned_revision TEXT NOT NULL,
            quantization TEXT NOT NULL,
            runtime_backend TEXT NOT NULL,
            hardware_summary TEXT NOT NULL,
            context_size INTEGER NOT NULL,
            inference_settings_json TEXT NOT NULL,
            validated_at TEXT NOT NULL,
            limitations TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS validation_results (
            validation_id TEXT PRIMARY KEY,
            forecaster_name TEXT NOT NULL,
            split_strategy TEXT NOT NULL,
            sample_size INTEGER NOT NULL,
            brier_score REAL,
            brier_skill_score REAL,
            ece REAL,
            auroc REAL,
            auprc REAL,
            metrics_json TEXT NOT NULL,
            evaluated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS confidence_history (
            assessment_id TEXT PRIMARY KEY,
            drug_id TEXT NOT NULL,
            indication TEXT NOT NULL,
            development_stage TEXT NOT NULL,
            as_of_date TEXT NOT NULL,
            dimensions_json TEXT NOT NULL,
            sensitivity_json TEXT NOT NULL,
            assumptions_json TEXT NOT NULL,
            recorded_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS data_quality_findings (
            finding_id TEXT PRIMARY KEY,
            target_table TEXT NOT NULL,
            target_record_id TEXT NOT NULL,
            severity TEXT NOT NULL,
            rule_name TEXT NOT NULL,
            detail TEXT NOT NULL,
            detected_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS audit_events (
            event_id TEXT PRIMARY KEY,
            event_type TEXT NOT NULL,
            actor TEXT NOT NULL,
            entity_type TEXT NOT NULL,
            entity_id TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            occurred_at TEXT NOT NULL
        );

        CREATE VIRTUAL TABLE IF NOT EXISTS evidence_fts USING fts5(
            doc_id UNINDEXED,
            drug_id UNINDEXED,
            doc_kind UNINDEXED,
            public_date UNINDEXED,
            title,
            body
        );
        """,
    ),
)

_ISO_DATE_RE = re.compile(r"^(\d{4})(?:-(\d{2}))?(?:-(\d{2}))?")


def parse_flexible_date(raw: str | date | None, *, fallback: date) -> date:
    """Normalize partial clinical/bibliographic dates conservatively against leakage.

    When only YYYY or YYYY-MM is supplied, use the *end* of the year or month so a
    partial date like '2023-04' is never falsely treated as visible on '2023-04-01'.
    """

    if isinstance(raw, date):
        return raw
    if not raw or not isinstance(raw, str):
        return fallback
    text = raw.strip()
    match = _ISO_DATE_RE.match(text)
    if match:
        year = int(match.group(1))
        month = int(match.group(2)) if match.group(2) else 12
        if match.group(3):
            day = int(match.group(3))
        else:
            # Conservative month-end day to prevent intra-month forward leakage
            if month in {1, 3, 5, 7, 8, 10, 12}:
                day = 31
            elif month in {4, 6, 9, 11}:
                day = 30
            else:
                day = 29 if (year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)) else 28
        try:
            return date(year, month, day)
        except ValueError:
            return fallback
    # Handle formats like "Apr 27, 2026" or "2026 Jul"
    months = {
        "jan": 1,
        "feb": 2,
        "mar": 3,
        "apr": 4,
        "may": 5,
        "jun": 6,
        "jul": 7,
        "aug": 8,
        "sep": 9,
        "oct": 10,
        "nov": 11,
        "dec": 12,
    }
    tokens = re.findall(r"[A-Za-z]+|\d+", text)
    year_tok = next((int(t) for t in tokens if t.isdigit() and len(t) == 4), None)
    month_tok = next((months[t[:3].lower()] for t in tokens if t[:3].lower() in months), None)
    day_tok = next((int(t) for t in tokens if t.isdigit() and len(t) <= 2 and 1 <= int(t) <= 31), None)
    if year_tok:
        m = month_tok or 12
        d = day_tok or 28
        try:
            return date(year_tok, m, d)
        except ValueError:
            return date(year_tok, m, 28)
    return fallback


class PharmaWarehouse:
    """Embedded 38-table Silver/Gold warehouse with bitemporal cutoff enforcement."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.db_path))
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON;")
        self.conn.execute("PRAGMA journal_mode = WAL;")
        self.apply_migrations()

    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> PharmaWarehouse:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def apply_migrations(self) -> list[str]:
        """Run numbered idempotent migrations and verify DDL SHA-256 integrity."""

        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                checksum_sha256 TEXT NOT NULL,
                applied_at TEXT NOT NULL
            );
            """
        )
        applied_rows = self.conn.execute(
            "SELECT version, name, checksum_sha256 FROM schema_migrations ORDER BY version"
        ).fetchall()
        applied = {int(row["version"]): (str(row["name"]), str(row["checksum_sha256"])) for row in applied_rows}
        newly_applied: list[str] = []

        for version, name, ddl in MIGRATIONS:
            digest = hashlib.sha256(ddl.strip().encode("utf-8")).hexdigest()
            if version in applied:
                prev_name, prev_digest = applied[version]
                if prev_digest != digest:
                    raise RuntimeError(
                        f"Migration checksum drift on v{version} ({prev_name}): expected {prev_digest}, got {digest}"
                    )
                continue
            with self.conn:
                self.conn.executescript(ddl)
                self.conn.execute(
                    "INSERT INTO schema_migrations(version, name, checksum_sha256, applied_at) VALUES (?, ?, ?, ?)",
                    (version, name, digest, utc_now().isoformat()),
                )
            newly_applied.append(name)
        if newly_applied:
            self.write_variables_manifest()
        return newly_applied

    def write_variables_manifest(self, output_path: Path | None = None) -> Path | None:
        """Emit `<warehouse_stem>_variables.txt` cataloging all 38+ SQLite tables, columns, FKs, and JSON keys."""

        from fungis_bio_break.schema_manifest import write_sqlite_variables_manifest

        return write_sqlite_variables_manifest(self.db_path, conn=self.conn, output_path=output_path)

    def list_tables(self) -> set[str]:
        rows = self.conn.execute(
            "SELECT name FROM sqlite_master WHERE type IN ('table', 'view') AND name NOT LIKE 'sqlite_%'"
        ).fetchall()
        return {str(row["name"]) for row in rows}

    def record_audit_event(self, event_type: str, actor: str, entity_type: str, entity_id: str, payload: dict) -> None:
        now = utc_now().isoformat()
        event_id = hashlib.sha256(f"{event_type}:{entity_type}:{entity_id}:{now}".encode()).hexdigest()[:20]
        with self.conn:
            self.conn.execute(
                """
                INSERT OR REPLACE INTO audit_events(
                    event_id, event_type, actor, entity_type, entity_id, payload_json, occurred_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (event_id, event_type, actor, entity_type, entity_id, json.dumps(payload, sort_keys=True), now),
            )

    def upsert_drug(self, drug: CanonicalDrug, *, valid_from: date | None = None) -> None:
        v_from = (valid_from or date(1970, 1, 1)).isoformat()
        now = utc_now().isoformat()
        with self.conn:
            self.conn.execute(
                """
                INSERT INTO drugs(
                    drug_id, canonical_name, rxcui, chembl_id, pubchem_cid, chebi_id, inchikey, unii,
                    distinct_formulations_json, resolution_method, resolution_confidence, valid_from, valid_to,
                    created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?)
                ON CONFLICT(drug_id) DO UPDATE SET
                    canonical_name = excluded.canonical_name,
                    rxcui = COALESCE(excluded.rxcui, drugs.rxcui),
                    chembl_id = COALESCE(excluded.chembl_id, drugs.chembl_id),
                    pubchem_cid = COALESCE(excluded.pubchem_cid, drugs.pubchem_cid),
                    chebi_id = COALESCE(excluded.chebi_id, drugs.chebi_id),
                    inchikey = COALESCE(excluded.inchikey, drugs.inchikey),
                    unii = COALESCE(excluded.unii, drugs.unii),
                    distinct_formulations_json = excluded.distinct_formulations_json,
                    resolution_method = excluded.resolution_method,
                    resolution_confidence = excluded.resolution_confidence
                """,
                (
                    drug.drug_id,
                    drug.canonical_name,
                    drug.rxcui,
                    drug.chembl_id,
                    drug.pubchem_cid,
                    drug.chebi_id,
                    drug.inchikey,
                    drug.unii,
                    json.dumps(drug.distinct_formulations),
                    drug.resolution_method,
                    drug.resolution_confidence,
                    v_from,
                    now,
                ),
            )
            alias_pairs: list[tuple[str, str]] = [(drug.canonical_name, "canonical")]
            alias_pairs.extend((n, "generic") for n in drug.generic_names)
            alias_pairs.extend((n, "brand") for n in drug.brand_names)
            alias_pairs.extend((n, "development_code") for n in drug.development_codes)
            alias_pairs.extend((n, "fda_application") for n in drug.fda_application_numbers)
            for alias_name, alias_kind in alias_pairs:
                if not alias_name.strip():
                    continue
                alias_id = hashlib.sha256(f"{drug.drug_id}:{alias_kind}:{alias_name.lower()}".encode()).hexdigest()[:20]
                self.conn.execute(
                    """
                    INSERT OR REPLACE INTO drug_aliases(
                        alias_id, drug_id, alias_name, alias_type, source_id, confidence, valid_from, valid_to
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, NULL)
                    """,
                    (
                        alias_id,
                        drug.drug_id,
                        alias_name.strip(),
                        alias_kind,
                        drug.resolution_method,
                        drug.resolution_confidence,
                        v_from,
                    ),
                )
            for origin in drug.microbial_origins:
                self.conn.execute(
                    """
                    INSERT OR REPLACE INTO microbial_origins(
                        origin_id, drug_id, organism_name, organism_group, relationship_role, modality,
                        ncbi_taxon_id, gbif_usage_key, strain_identifier, bacdive_id, mediadive_medium_id, notes
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        origin.origin_id,
                        drug.drug_id,
                        origin.organism_name,
                        origin.organism_group,
                        origin.relationship_role,
                        origin.modality,
                        origin.ncbi_taxon_id,
                        origin.gbif_usage_key,
                        origin.strain_identifier,
                        origin.bacdive_id,
                        origin.mediadive_medium_id,
                        origin.notes,
                    ),
                )
            for lineage in drug.biosynthetic_lineages:
                self.conn.execute(
                    """
                    INSERT OR REPLACE INTO biosynthetic_lineages(
                        lineage_id, drug_id, scaffold_class, mibig_bgc_id, chebi_id, chembl_id, pubchem_cid,
                        inchikey, target_gene_or_protein, target_uniprot_id, target_pdb_id, resistance_catalog_ref
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        lineage.lineage_id,
                        drug.drug_id,
                        lineage.scaffold_class,
                        lineage.mibig_bgc_id,
                        lineage.chebi_id,
                        lineage.chembl_id,
                        lineage.pubchem_cid,
                        lineage.inchikey,
                        lineage.target_gene_or_protein,
                        lineage.target_uniprot_id,
                        lineage.target_pdb_id,
                        lineage.resistance_catalog_ref,
                    ),
                )

    def _index_fts(self, doc_id: str, drug_id: str, doc_kind: str, public_date: str, title: str, body: str) -> None:
        self.conn.execute("DELETE FROM evidence_fts WHERE doc_id = ?", (doc_id,))
        self.conn.execute(
            "INSERT INTO evidence_fts(doc_id, drug_id, doc_kind, public_date, title, body) VALUES (?, ?, ?, ?, ?, ?)",
            (doc_id, drug_id, doc_kind, public_date, title, body),
        )

    def ingest_assertion_records(
        self,
        records: list[AssertionRecord],
        *,
        drug_id: str,
        indication_name: str | None = None,
    ) -> dict[str, int]:
        """Materialize Bronze `AssertionRecord` envelopes into normalized Silver tables."""

        counts = {
            "evidence_sources": 0,
            "clinical_trials": 0,
            "publications": 0,
            "regulatory_documents": 0,
            "relationships": 0,
        }
        indication_id: str | None = None
        if indication_name:
            indication_id = f"ind:{re.sub(r'[^a-z0-9]+', '-', indication_name.lower()).strip('-')}"
            with self.conn:
                self.conn.execute(
                    "INSERT OR IGNORE INTO indications(indication_id, name) VALUES (?, ?)",
                    (indication_id, indication_name),
                )

        for rec in records:
            retrieved_day = rec.provenance.retrieved_at.date()
            attrs = rec.attributes
            raw_pub_date = (
                attrs.get("public_date")
                or attrs.get("last_update_post_date")
                or attrs.get("first_post_date")
                or attrs.get("published_date")
                or attrs.get("submission_status_date")
                or attrs.get("pub_date")
                or attrs.get("publication_year")
            )
            pub_date = parse_flexible_date(
                str(raw_pub_date) if raw_pub_date is not None else None,
                fallback=retrieved_day,
            )
            ev_source_id = f"ev:{rec.record_id}"

            with self.conn:
                self.conn.execute(
                    """
                    INSERT OR REPLACE INTO evidence_sources(
                        evidence_source_id, upstream_source, source_record_id, document_identifier,
                        source_url, raw_path, raw_sha256, event_date, public_date, ingestion_date,
                        valid_from, valid_to, source_version, license_note, evidence_accessibility
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?, 'public_open')
                    """,
                    (
                        ev_source_id,
                        rec.source,
                        rec.source_record_id,
                        rec.record_id,
                        rec.source_url or rec.provenance.request_url,
                        rec.provenance.raw_path,
                        rec.provenance.raw_sha256,
                        str(attrs.get("start_date") or pub_date.isoformat()),
                        pub_date.isoformat(),
                        rec.provenance.retrieved_at.isoformat(),
                        pub_date.isoformat(),
                        str(attrs.get("version") or rec.provenance.connector_version),
                        rec.provenance.license_note,
                    ),
                )
                counts["evidence_sources"] += 1

                if rec.source in {"clinicaltrials-gov", "aact"}:
                    nct_id = str(attrs.get("nct_id") or rec.source_record_id)
                    first_post = parse_flexible_date(attrs.get("first_post_date"), fallback=pub_date)
                    last_post = parse_flexible_date(attrs.get("last_update_post_date"), fallback=pub_date)
                    results_post_raw = attrs.get("results_first_post_date")
                    results_post = (
                        parse_flexible_date(results_post_raw, fallback=last_post).isoformat()
                        if results_post_raw
                        else None
                    )
                    sponsor = str(attrs.get("lead_sponsor") or "unspecified")
                    org_id = f"org:{re.sub(r'[^a-z0-9]+', '-', sponsor.lower()).strip('-') or 'unknown'}"
                    self.conn.execute(
                        """
                        INSERT OR IGNORE INTO organizations(
                            organization_id, canonical_name, org_type, valid_from
                        ) VALUES (?, ?, 'sponsor', ?)
                        """,
                        (org_id, sponsor, first_post.isoformat()),
                    )
                    trial_id = f"trial:{nct_id}"
                    self.conn.execute(
                        """
                        INSERT OR REPLACE INTO clinical_trials(
                            clinical_trial_id, nct_id, drug_id, indication_id, sponsor_organization_id,
                            title, phase, overall_status, study_type, allocation, masking,
                            enrollment_count, enrollment_type, why_stopped, start_date,
                            primary_completion_date, completion_date, first_post_date,
                            results_first_post_date, last_update_post_date, has_results, evidence_source_id
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            trial_id,
                            nct_id,
                            drug_id,
                            indication_id,
                            org_id,
                            rec.title or nct_id,
                            str(attrs.get("phase") or "UNSPECIFIED"),
                            str(attrs.get("overall_status") or "UNKNOWN"),
                            str(attrs.get("study_type") or "INTERVENTIONAL"),
                            attrs.get("allocation"),
                            attrs.get("masking"),
                            attrs.get("enrollment_count"),
                            attrs.get("enrollment_type"),
                            attrs.get("why_stopped"),
                            attrs.get("start_date"),
                            attrs.get("primary_completion_date"),
                            attrs.get("completion_date"),
                            first_post.isoformat(),
                            results_post,
                            last_post.isoformat(),
                            1 if attrs.get("has_results") else 0,
                            ev_source_id,
                        ),
                    )
                    # Record bitemporal initial registration snapshot AND latest update snapshot
                    init_snap = {
                        "nct_id": nct_id,
                        "phase": attrs.get("phase"),
                        "overall_status": "REGISTERED_AT_FIRST_POST",
                        "conditions": attrs.get("conditions", []),
                        "primary_outcomes": attrs.get("primary_outcomes", []),
                    }
                    v1_valid_to = last_post.isoformat() if last_post > first_post else None
                    self.conn.execute(
                        """
                        INSERT OR REPLACE INTO trial_versions(
                            trial_version_id, clinical_trial_id, version_label, overall_status,
                            enrollment_count, enrollment_type, why_stopped, has_results,
                            public_date, valid_from, valid_to, snapshot_json, evidence_source_id
                        ) VALUES (?, ?, 'initial_registration', ?, ?, ?, NULL, 0, ?, ?, ?, ?, ?)
                        """,
                        (
                            f"{trial_id}:v1:{first_post.isoformat()}",
                            trial_id,
                            "REGISTERED" if last_post > first_post else str(attrs.get("overall_status") or "UNKNOWN"),
                            attrs.get("enrollment_count") if attrs.get("enrollment_type") == "ESTIMATED" else None,
                            "ESTIMATED" if attrs.get("enrollment_type") == "ESTIMATED" else None,
                            first_post.isoformat(),
                            first_post.isoformat(),
                            v1_valid_to,
                            json.dumps(init_snap),
                            ev_source_id,
                        ),
                    )
                    if last_post > first_post:
                        self.conn.execute(
                            """
                            INSERT OR REPLACE INTO trial_versions(
                                trial_version_id, clinical_trial_id, version_label, overall_status,
                                enrollment_count, enrollment_type, why_stopped, has_results,
                                public_date, valid_from, valid_to, snapshot_json, evidence_source_id
                            ) VALUES (?, ?, 'latest_update', ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?)
                            """,
                            (
                                f"{trial_id}:v2:{last_post.isoformat()}",
                                trial_id,
                                str(attrs.get("overall_status") or "UNKNOWN"),
                                attrs.get("enrollment_count"),
                                attrs.get("enrollment_type"),
                                attrs.get("why_stopped"),
                                1 if attrs.get("has_results") else 0,
                                last_post.isoformat(),
                                last_post.isoformat(),
                                json.dumps(attrs),
                                ev_source_id,
                            ),
                        )
                    for idx, arm in enumerate(attrs.get("arms") or []):
                        if isinstance(arm, dict):
                            self.conn.execute(
                                """
                                INSERT OR REPLACE INTO trial_arms(
                                    arm_id, clinical_trial_id, arm_label, arm_type, interventions_json, description
                                ) VALUES (?, ?, ?, ?, ?, ?)
                                """,
                                (
                                    f"{trial_id}:arm:{idx}",
                                    trial_id,
                                    str(arm.get("label") or f"Arm {idx + 1}"),
                                    str(arm.get("type") or "EXPERIMENTAL"),
                                    json.dumps(arm.get("interventions") or []),
                                    str(arm.get("description") or ""),
                                ),
                            )
                    for tier_key, tier_name in (("primary_outcomes", "PRIMARY"), ("secondary_outcomes", "SECONDARY")):
                        for idx, ep in enumerate(attrs.get(tier_key) or []):
                            if isinstance(ep, dict):
                                self.conn.execute(
                                    """
                                    INSERT OR REPLACE INTO trial_endpoints(
                                        endpoint_id, clinical_trial_id, endpoint_tier, measure, time_frame, description
                                    ) VALUES (?, ?, ?, ?, ?, ?)
                                    """,
                                    (
                                        f"{trial_id}:{tier_name.lower()}:{idx}",
                                        trial_id,
                                        tier_name,
                                        str(ep.get("measure") or "unspecified"),
                                        str(ep.get("timeFrame") or ""),
                                        str(ep.get("description") or ""),
                                    ),
                                )
                    obs_pub_date = results_post or last_post.isoformat()
                    for om_idx, om in enumerate(attrs.get("outcome_measures") or []):
                        if not isinstance(om, dict):
                            continue
                        om_tier = str(om.get("type") or "PRIMARY").upper()
                        om_title = str(om.get("title") or f"outcome_{om_idx}")
                        res_ep_id = f"{trial_id}:result_ep:{om_idx}"
                        self.conn.execute(
                            """
                            INSERT OR REPLACE INTO trial_endpoints(
                                endpoint_id, clinical_trial_id, endpoint_tier, measure, time_frame, description
                            ) VALUES (?, ?, ?, ?, ?, ?)
                            """,
                            (
                                res_ep_id,
                                trial_id,
                                om_tier,
                                om_title,
                                str(om.get("time_frame") or ""),
                                str(om.get("description") or ""),
                            ),
                        )
                        uom = str(om.get("unit_of_measure") or "unit")
                        for grp in om.get("groups") or []:
                            if not isinstance(grp, dict):
                                continue
                            gid = str(grp.get("group_id") or "arm")
                            arm_lbl = str(grp.get("title") or gid)
                            denom = grp.get("denominator") if isinstance(grp.get("denominator"), int) else None
                            for m_idx, gm in enumerate(grp.get("measurements") or []):
                                if not isinstance(gm, dict) or gm.get("numeric_value") is None:
                                    continue
                                val_f = float(gm["numeric_value"])
                                self.conn.execute(
                                    """
                                    INSERT OR REPLACE INTO clinical_observations(
                                        observation_id, drug_id, indication_id, clinical_trial_id, endpoint_id,
                                        arm_label, metric_name, original_value, original_unit, normalized_value,
                                        normalized_unit, events, denominator, ci_lower, ci_upper, p_value,
                                        observation_date, public_date, origin_kind, source_location, evidence_source_id
                                    ) VALUES (
                                        ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?, ?, NULL, ?, ?, 'reported', ?, ?
                                    )
                                    """,
                                    (
                                        f"{trial_id}:obs:om{om_idx}:{gid}:{m_idx}",
                                        drug_id,
                                        indication_id,
                                        trial_id,
                                        res_ep_id,
                                        arm_lbl,
                                        str(gm.get("label") or om_title)[:120],
                                        val_f,
                                        uom,
                                        val_f,
                                        uom,
                                        denom,
                                        gm.get("lower_limit"),
                                        gm.get("upper_limit"),
                                        obs_pub_date,
                                        obs_pub_date,
                                        f"resultsSection.outcomeMeasuresModule[{om_idx}].groups[{gid}]",
                                        ev_source_id,
                                    ),
                                )
                        for a_idx, ana in enumerate(om.get("analyses") or []):
                            if not isinstance(ana, dict):
                                continue
                            p_num = ana.get("p_value_numeric")
                            param_val = ana.get("param_value")
                            if p_num is None and param_val is None:
                                continue
                            val_f = float(param_val) if param_val is not None else float(p_num)
                            unit_lbl = str(ana.get("param_type") or "p_value")
                            comp_arm = ",".join(str(g) for g in (ana.get("group_ids") or [])) or "comparison"
                            self.conn.execute(
                                """
                                INSERT OR REPLACE INTO clinical_observations(
                                    observation_id, drug_id, indication_id, clinical_trial_id, endpoint_id,
                                    arm_label, metric_name, original_value, original_unit, normalized_value,
                                    normalized_unit, events, denominator, ci_lower, ci_upper, p_value,
                                    observation_date, public_date, origin_kind, source_location, evidence_source_id
                                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL, ?, ?, ?, ?, ?, 'reported', ?, ?)
                                """,
                                (
                                    f"{trial_id}:obs:om{om_idx}:ana:{a_idx}",
                                    drug_id,
                                    indication_id,
                                    trial_id,
                                    res_ep_id,
                                    comp_arm,
                                    str(ana.get("statistical_method") or unit_lbl)[:120],
                                    val_f,
                                    unit_lbl,
                                    val_f,
                                    unit_lbl,
                                    ana.get("ci_lower"),
                                    ana.get("ci_upper"),
                                    p_num,
                                    obs_pub_date,
                                    obs_pub_date,
                                    f"resultsSection.outcomeMeasuresModule[{om_idx}].analyses[{a_idx}]",
                                    ev_source_id,
                                ),
                            )
                    elig = attrs.get("eligibility") or {}
                    if isinstance(elig, dict):
                        self.conn.execute(
                            """
                            INSERT OR REPLACE INTO patient_population_summaries(
                                population_id, clinical_trial_id, eligible_sex, minimum_age, maximum_age, criteria_text
                            ) VALUES (?, ?, ?, ?, ?, ?)
                            """,
                            (
                                f"{trial_id}:pop",
                                trial_id,
                                elig.get("sex"),
                                elig.get("minimumAge"),
                                elig.get("maximumAge"),
                                str(elig.get("eligibilityCriteria") or "")[:4000],
                            ),
                        )
                    self._add_relationship(
                        "drug",
                        drug_id,
                        "evaluated_in_trial",
                        "clinical_trial",
                        trial_id,
                        ev_source_id,
                        first_post.isoformat(),
                    )
                    body = " ".join(
                        filter(
                            None,
                            [
                                str(attrs.get("brief_summary") or ""),
                                " ".join(str(c) for c in (attrs.get("conditions") or [])),
                                " ".join(
                                    str(o.get("measure", ""))
                                    for o in (attrs.get("primary_outcomes") or [])
                                    if isinstance(o, dict)
                                ),
                            ],
                        )
                    )
                    self._index_fts(
                        trial_id, drug_id, "clinical_trial", first_post.isoformat(), rec.title or nct_id, body
                    )
                    counts["clinical_trials"] += 1
                    counts["relationships"] += 1

                elif rec.source in {"pubmed", "europe-pmc", "openalex", "crossref"}:
                    pub_id = f"pub:{rec.source}:{rec.source_record_id}"
                    is_retracted = 1 if attrs.get("is_retracted") else 0
                    linked_nct = attrs.get("linked_nct_id")
                    linked_trial = f"trial:{linked_nct}" if linked_nct else None
                    if linked_trial:
                        exists = self.conn.execute(
                            "SELECT 1 FROM clinical_trials WHERE clinical_trial_id = ?",
                            (linked_trial,),
                        ).fetchone()
                        if not exists:
                            linked_trial = None
                    self.conn.execute(
                        """
                        INSERT OR REPLACE INTO publications(
                            publication_id, pmid, pmcid, doi, clinical_trial_id, drug_id, title, journal,
                            pub_date, publication_types_json, is_retracted, correction_notes, evidence_source_id
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            pub_id,
                            str(attrs["pmid"]) if attrs.get("pmid") else None,
                            str(attrs["pmcid"]) if attrs.get("pmcid") else None,
                            str(attrs["doi"]) if attrs.get("doi") else None,
                            linked_trial,
                            drug_id,
                            rec.title or rec.source_record_id,
                            str(attrs.get("journal") or ""),
                            pub_date.isoformat(),
                            json.dumps(attrs.get("publication_types") or []),
                            is_retracted,
                            str(attrs.get("correction_notes") or ""),
                            ev_source_id,
                        ),
                    )
                    self._add_relationship(
                        "drug",
                        drug_id,
                        "mentioned_in_publication",
                        "publication",
                        pub_id,
                        ev_source_id,
                        pub_date.isoformat(),
                    )
                    self._index_fts(
                        pub_id,
                        drug_id,
                        "publication",
                        pub_date.isoformat(),
                        rec.title or rec.source_record_id,
                        str(attrs.get("abstract") or attrs.get("correction_notes") or ""),
                    )
                    counts["publications"] += 1
                    counts["relationships"] += 1

                elif rec.source in {"openfda", "dailymed", "fda-crl-archive", "fda-orange-book"}:
                    reg_id = f"reg:{rec.source}:{rec.source_record_id}"
                    doc_type = rec.record_type
                    if doc_type in {"fda_spl_label", "fda_approval", "fda_orange_book_product"}:
                        ectd_mod = 1
                    elif doc_type == "fda_crl":
                        ectd_mod = 1
                    else:
                        ectd_mod = 3
                    app_num = str(attrs.get("application_number") or rec.source_record_id)
                    self.conn.execute(
                        """
                        INSERT OR REPLACE INTO regulatory_documents(
                            regulatory_doc_id, drug_id, application_number, doc_type, ectd_module,
                            title, sponsor_name, public_date, raw_metadata_json, evidence_source_id
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            reg_id,
                            drug_id,
                            app_num,
                            doc_type,
                            ectd_mod,
                            rec.title or app_num,
                            attrs.get("sponsor_name"),
                            pub_date.isoformat(),
                            json.dumps(attrs),
                            ev_source_id,
                        ),
                    )
                    if doc_type in {"fda_approval", "fda_orange_book_product"}:
                        self.conn.execute(
                            """
                            INSERT OR REPLACE INTO approval_decisions(
                                decision_id, drug_id, indication_id, application_number, regulatory_center,
                                decision_type, decision_date, public_date, evidence_source_id
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                f"dec:{app_num}:{pub_date.isoformat()}",
                                drug_id,
                                indication_id,
                                app_num,
                                "CBER" if app_num.upper().startswith("BLA") else "CDER",
                                str(attrs.get("submission_status") or "APPROVED"),
                                pub_date.isoformat(),
                                pub_date.isoformat(),
                                ev_source_id,
                            ),
                        )
                    if doc_type == "fda_enforcement":
                        self.conn.execute(
                            """
                            INSERT OR REPLACE INTO regulatory_deficiencies(
                                deficiency_id, drug_id, regulatory_doc_id, deficiency_category,
                                ectd_module, description, public_date, resolved
                            ) VALUES (?, ?, ?, 'CMC_MANUFACTURING_ENFORCEMENT', 3, ?, ?, 0)
                            """,
                            (
                                f"def:{rec.source_record_id}",
                                drug_id,
                                reg_id,
                                str(attrs.get("reason_for_recall") or rec.title or "Enforcement action"),
                                pub_date.isoformat(),
                            ),
                        )
                    if doc_type == "fda_crl":
                        centers = attrs.get("approver_center") or []
                        disc_lbl = ", ".join(str(c) for c in centers) if isinstance(centers, list) else str(centers)
                        self.conn.execute(
                            """
                            INSERT OR REPLACE INTO regulatory_reviews(
                                review_id, regulatory_doc_id, discipline, summary, review_date
                            ) VALUES (?, ?, ?, ?, ?)
                            """,
                            (
                                f"rev:{rec.source_record_id}",
                                reg_id,
                                disc_lbl or "FDA_CRL",
                                str(attrs.get("text_excerpt") or rec.title)[:2000],
                                pub_date.isoformat(),
                            ),
                        )
                        is_approved_later = str(attrs.get("approval_status") or "").lower() == "approved"
                        for d_idx, df in enumerate(attrs.get("deficiencies") or []):
                            if isinstance(df, dict):
                                terms = ", ".join(str(t) for t in (df.get("matched_terms") or []))
                                self.conn.execute(
                                    """
                                    INSERT OR REPLACE INTO regulatory_deficiencies(
                                        deficiency_id, drug_id, regulatory_doc_id, deficiency_category,
                                        ectd_module, description, public_date, resolved
                                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                                    """,
                                    (
                                        f"def:crl:{rec.source_record_id}:{d_idx}",
                                        drug_id,
                                        reg_id,
                                        str(df.get("category") or "REGULATORY_DEFICIENCY"),
                                        int(df.get("ectd_module") or 5),
                                        f"CRL {app_num} cited terms: {terms}"[:1000],
                                        pub_date.isoformat(),
                                        1 if is_approved_later else 0,
                                    ),
                                )
                    self._add_relationship(
                        "drug",
                        drug_id,
                        "documented_in_regulatory_record",
                        "regulatory_document",
                        reg_id,
                        ev_source_id,
                        pub_date.isoformat(),
                    )
                    self._index_fts(
                        reg_id,
                        drug_id,
                        "regulatory_document",
                        pub_date.isoformat(),
                        rec.title or app_num,
                        json.dumps(attrs),
                    )
                    counts["regulatory_documents"] += 1
                    counts["relationships"] += 1

        self.write_variables_manifest()
        return counts

    def _add_relationship(
        self,
        subject_type: str,
        subject_id: str,
        predicate: str,
        object_type: str,
        object_id: str,
        evidence_source_id: str,
        evidence_date: str,
        *,
        contradictory: bool = False,
    ) -> None:
        rel_id = hashlib.sha256(
            f"{subject_type}:{subject_id}:{predicate}:{object_type}:{object_id}:{evidence_source_id}".encode()
        ).hexdigest()[:24]
        self.conn.execute(
            """
            INSERT OR REPLACE INTO evidence_relationships(
                relationship_id, subject_type, subject_id, predicate, object_type, object_id,
                evidence_source_id, evidence_date, evidence_quality, verification_status,
                contradictory_flag, context_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'primary_registry', 'VERIFIED', ?, '{}')
            """,
            (
                rel_id,
                subject_type,
                subject_id,
                predicate,
                object_type,
                object_id,
                evidence_source_id,
                evidence_date,
                1 if contradictory else 0,
            ),
        )

    def get_trials_as_of(self, drug_id: str, cutoff: date) -> list[dict[str, Any]]:
        """Retrieve bitemporal trial states strictly available at `cutoff` (Section 7)."""

        cutoff_iso = cutoff.isoformat()
        rows = self.conn.execute(
            """
            SELECT
                ct.clinical_trial_id,
                ct.nct_id,
                ct.title,
                ct.phase,
                ct.study_type,
                ct.allocation,
                ct.masking,
                ct.start_date,
                ct.first_post_date,
                tv.version_label,
                tv.overall_status AS status_as_of,
                tv.enrollment_count AS enrollment_as_of,
                tv.enrollment_type AS enrollment_type_as_of,
                tv.why_stopped AS why_stopped_as_of,
                tv.has_results AS has_results_as_of,
                tv.public_date,
                tv.snapshot_json
            FROM clinical_trials ct
            JOIN trial_versions tv ON tv.clinical_trial_id = ct.clinical_trial_id
            WHERE ct.drug_id = ?
              AND tv.public_date <= ?
              AND tv.valid_from <= ?
              AND (tv.valid_to IS NULL OR tv.valid_to > ?)
            ORDER BY ct.first_post_date DESC
            """,
            (drug_id, cutoff_iso, cutoff_iso, cutoff_iso),
        ).fetchall()
        return [dict(row) for row in rows]

    def get_publications_as_of(self, drug_id: str, cutoff: date) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            """
            SELECT * FROM publications
            WHERE drug_id = ? AND pub_date <= ?
            ORDER BY pub_date DESC
            """,
            (drug_id, cutoff.isoformat()),
        ).fetchall()
        return [dict(row) for row in rows]

    def get_regulatory_docs_as_of(self, drug_id: str, cutoff: date) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            """
            SELECT * FROM regulatory_documents
            WHERE drug_id = ? AND public_date <= ?
            ORDER BY public_date DESC
            """,
            (drug_id, cutoff.isoformat()),
        ).fetchall()
        return [dict(row) for row in rows]

    def audit_temporal_leakage(
        self,
        records: list[AssertionRecord],
        cutoff: date,
        *,
        model_knowledge_cutoff: date | None = None,
    ) -> tuple[list[AssertionRecord], list[TemporalLeakageFinding]]:
        """Filter records strictly to `cutoff` and emit structured leakage diagnostics."""

        eligible: list[AssertionRecord] = []
        findings: list[TemporalLeakageFinding] = []

        if model_knowledge_cutoff is not None and cutoff < model_knowledge_cutoff:
            findings.append(
                TemporalLeakageFinding(
                    record_id="model:pretraining_cutoff",
                    leakage_category="model_pretraining_memorization_risk",
                    cutoff_date=cutoff,
                    offending_date=model_knowledge_cutoff,
                    detail=(
                        f"Model pretraining cutoff ({model_knowledge_cutoff}) is newer than historical "
                        f"prediction cutoff ({cutoff}); evaluation flagged for potential memorization."
                    ),
                )
            )

        for rec in records:
            attrs = rec.attributes
            fallback_day = rec.provenance.retrieved_at.date()
            if rec.source in {"clinicaltrials-gov", "aact"}:
                first_post = parse_flexible_date(attrs.get("first_post_date"), fallback=fallback_day)
                if first_post > cutoff:
                    findings.append(
                        TemporalLeakageFinding(
                            record_id=rec.record_id,
                            leakage_category="post_cutoff_public_date",
                            cutoff_date=cutoff,
                            offending_date=first_post,
                            detail=f"Trial {rec.source_record_id} was first posted on {first_post} after {cutoff}.",
                        )
                    )
                    continue

                redacted_attrs = dict(attrs)
                last_post = parse_flexible_date(attrs.get("last_update_post_date"), fallback=first_post)
                comp_raw = attrs.get("completion_date") or attrs.get("primary_completion_date")
                comp_date = parse_flexible_date(comp_raw, fallback=last_post) if comp_raw else None
                res_raw = attrs.get("results_first_post_date")
                res_date = parse_flexible_date(res_raw, fallback=last_post) if res_raw else None

                if attrs.get("enrollment_type") == "ACTUAL" and comp_date and comp_date > cutoff:
                    findings.append(
                        TemporalLeakageFinding(
                            record_id=rec.record_id,
                            leakage_category="post_cutoff_final_enrollment",
                            cutoff_date=cutoff,
                            offending_date=comp_date,
                            detail="Excluded ACTUAL final enrollment unavailable prior to study completion.",
                        )
                    )
                    redacted_attrs["enrollment_count"] = None
                    redacted_attrs["enrollment_type"] = "REDACTED_AT_CUTOFF"

                if attrs.get("why_stopped") and last_post > cutoff:
                    findings.append(
                        TemporalLeakageFinding(
                            record_id=rec.record_id,
                            leakage_category="post_cutoff_termination_reason",
                            cutoff_date=cutoff,
                            offending_date=last_post,
                            detail="Excluded post-cutoff trial termination explanation.",
                        )
                    )
                    redacted_attrs["why_stopped"] = None
                    redacted_attrs["overall_status"] = "ACTIVE_AT_CUTOFF"

                if attrs.get("has_results") and res_date and res_date > cutoff:
                    findings.append(
                        TemporalLeakageFinding(
                            record_id=rec.record_id,
                            leakage_category="post_cutoff_clinical_results",
                            cutoff_date=cutoff,
                            offending_date=res_date,
                            detail=f"Excluded clinical results posted on {res_date} after cutoff {cutoff}.",
                        )
                    )
                    redacted_attrs["has_results"] = False
                    redacted_attrs["results_summary"] = None
                    redacted_attrs["outcome_measures"] = []
                    redacted_attrs["adverse_event_summary"] = []

                eligible.append(rec.model_copy(update={"attributes": redacted_attrs}))
                continue

            raw_pub = (
                attrs.get("public_date")
                or attrs.get("published_date")
                or attrs.get("submission_status_date")
                or attrs.get("pub_date")
                or attrs.get("publication_year")
            )
            pub_day = parse_flexible_date(str(raw_pub) if raw_pub is not None else None, fallback=fallback_day)
            if pub_day > cutoff:
                cat = (
                    "post_cutoff_regulatory_decision"
                    if rec.source in {"openfda", "dailymed", "fda-crl-archive", "fda-orange-book"}
                    else "post_cutoff_publication"
                )
                findings.append(
                    TemporalLeakageFinding(
                        record_id=rec.record_id,
                        leakage_category=cat,  # type: ignore[arg-type]
                        cutoff_date=cutoff,
                        offending_date=pub_day,
                        detail=f"Excluded {rec.source} record published on {pub_day} after cutoff {cutoff}.",
                    )
                )
                continue
            eligible.append(rec)

        return eligible, findings

    def save_claim_and_verification(self, claim: EvidenceClaim, verification: ClaimVerification) -> None:
        with self.conn:
            self.conn.execute(
                """
                INSERT OR REPLACE INTO evidence_claims(
                    claim_id, drug_id, indication, clinical_trial_id, statement, origin_kind,
                    supporting_sources_json, quotes_json, public_date, valid_from, valid_to
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    claim.claim_id,
                    claim.drug_id,
                    claim.indication,
                    claim.clinical_trial_id,
                    claim.statement,
                    claim.origin_kind,
                    json.dumps(claim.supporting_source_ids),
                    json.dumps(claim.source_quotes),
                    claim.temporal.public_date.isoformat(),
                    claim.temporal.valid_from.isoformat(),
                    claim.temporal.valid_to.isoformat() if claim.temporal.valid_to else None,
                ),
            )
            self.conn.execute(
                """
                INSERT OR REPLACE INTO evidence_verifications(
                    verification_id, claim_id, status, citation_exists, source_authentic,
                    numerics_verified, temporally_valid, not_retracted, independent_sources_count,
                    verifier_model_or_rule, rationale, verified_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    verification.verification_id,
                    verification.claim_id,
                    verification.status,
                    int(verification.citation_exists),
                    int(verification.source_authentic),
                    int(verification.numerics_verified),
                    int(verification.temporally_valid),
                    int(verification.not_retracted),
                    verification.independent_sources_count,
                    verification.verifier_model_or_rule,
                    verification.rationale,
                    utc_now().isoformat(),
                ),
            )

    def save_challenge(self, challenge: ChallengeFinding) -> None:
        with self.conn:
            self.conn.execute(
                """
                INSERT OR REPLACE INTO conflicting_evidence(
                    conflict_id, drug_id, primary_claim_id, category, severity,
                    counter_evidence_summary, supporting_sources_json, recommended_status, recorded_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    challenge.challenge_id,
                    challenge.drug_id,
                    challenge.target_claim_id,
                    challenge.category,
                    challenge.severity,
                    challenge.counter_evidence_summary,
                    json.dumps(challenge.supporting_source_ids),
                    challenge.recommended_status,
                    utc_now().isoformat(),
                ),
            )

    def save_outcome(self, outcome: OutcomeClassification) -> None:
        with self.conn:
            self.conn.execute(
                """
                INSERT OR REPLACE INTO outcome_classifications(
                    classification_id, drug_id, indication, clinical_trial_id, codes_json,
                    failure_scope, evidence_status, rationale, supporting_sources_json, as_of_date
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    outcome.classification_id,
                    outcome.drug_id,
                    outcome.indication,
                    outcome.clinical_trial_id,
                    json.dumps(outcome.codes),
                    outcome.failure_scope,
                    outcome.evidence_status,
                    outcome.rationale,
                    json.dumps(outcome.supporting_source_ids),
                    outcome.as_of_date.isoformat(),
                ),
            )
            for code in outcome.codes:
                if code.startswith("F"):
                    fid = f"fail:{outcome.classification_id}:{code}"
                    self.conn.execute(
                        """
                        INSERT OR REPLACE INTO failure_reasons(
                            failure_reason_id, drug_id, clinical_trial_id, failure_code, failure_scope,
                            mechanism_summary, public_date, supporting_sources_json
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            fid,
                            outcome.drug_id,
                            outcome.clinical_trial_id,
                            code,
                            outcome.failure_scope,
                            outcome.rationale,
                            outcome.as_of_date.isoformat(),
                            json.dumps(outcome.supporting_source_ids),
                        ),
                    )

    def save_confidence(self, assessment: BayesianConfidenceAssessment) -> None:
        dims = {
            k: getattr(assessment, k).model_dump(mode="json")
            for k in (
                "scientific_evidence_strength",
                "clinical_endpoint_success_prob",
                "meaningful_benefit_prob",
                "stage_transition_prob",
                "regulatory_outcome_prob",
                "evidence_completeness",
                "prediction_reliability",
            )
        }
        with self.conn:
            self.conn.execute(
                """
                INSERT OR REPLACE INTO confidence_history(
                    assessment_id, drug_id, indication, development_stage, as_of_date,
                    dimensions_json, sensitivity_json, assumptions_json, recorded_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    assessment.assessment_id,
                    assessment.drug_id,
                    assessment.indication,
                    assessment.development_stage,
                    assessment.as_of_date.isoformat(),
                    json.dumps(dims),
                    json.dumps([s.model_dump(mode="json") for s in assessment.sensitivity_scenarios]),
                    json.dumps(assessment.assumptions),
                    utc_now().isoformat(),
                ),
            )

    def save_prediction(self, pred: PredictionRecord) -> None:
        """Persist a forecast without overwriting prior prediction IDs (immutable ledger)."""

        existing = self.conn.execute(
            "SELECT prediction_id FROM prediction_records WHERE prediction_id = ?",
            (pred.prediction_id,),
        ).fetchone()
        if existing:
            raise ValueError(
                f"PredictionRecord '{pred.prediction_id}' already exists; historical predictions are immutable."
            )
        ci_low, ci_high = pred.credible_interval_95 if pred.credible_interval_95 else (None, None)
        with self.conn:
            self.conn.execute(
                """
                INSERT INTO prediction_records(
                    prediction_id, drug_id, indication, clinical_trial_id, target_event,
                    forecaster_name, forecaster_version, prediction_cutoff, predicted_probability,
                    abstained, ci_lower, ci_upper, evidence_snapshot_sha256, memorization_risk,
                    observed_outcome, observed_date, recorded_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    pred.prediction_id,
                    pred.drug_id,
                    pred.indication,
                    pred.clinical_trial_id,
                    pred.target_event,
                    pred.forecaster_name,
                    pred.forecaster_version,
                    pred.prediction_cutoff.isoformat(),
                    pred.predicted_probability,
                    int(pred.abstained),
                    ci_low,
                    ci_high,
                    pred.evidence_snapshot_sha256,
                    int(pred.memorization_risk),
                    pred.observed_outcome,
                    pred.observed_date.isoformat() if pred.observed_date else None,
                    utc_now().isoformat(),
                ),
            )

    def reconcile_prediction_outcome(self, prediction_id: str, observed_outcome: int, observed_date: date) -> None:
        """Attach subsequently observed outcome without modifying original predicted_probability."""

        if observed_outcome not in {0, 1}:
            raise ValueError("observed_outcome must be 0 or 1")
        with self.conn:
            cur = self.conn.execute(
                """
                UPDATE prediction_records
                SET observed_outcome = ?, observed_date = ?
                WHERE prediction_id = ?
                """,
                (observed_outcome, observed_date.isoformat(), prediction_id),
            )
            if cur.rowcount == 0:
                raise KeyError(f"Unknown prediction_id '{prediction_id}'")

    def save_expert_override(self, override: ExpertOverrideRecord) -> None:
        existing = self.conn.execute(
            "SELECT review_id FROM expert_assessments WHERE review_id = ?",
            (override.review_id,),
        ).fetchone()
        if existing:
            raise ValueError(f"ExpertOverrideRecord '{override.review_id}' already exists and is immutable.")
        with self.conn:
            self.conn.execute(
                """
                INSERT INTO expert_assessments(
                    review_id, prediction_id, reviewer_identifier, review_category,
                    original_model_probability, evidence_snapshot_sha256, independent_expert_probability,
                    expert_confidence, disagreement_reason, proposed_override_probability,
                    final_decision, final_probability, observed_outcome, recorded_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    override.review_id,
                    override.prediction_id,
                    override.reviewer_identifier,
                    override.review_category,
                    override.original_model_probability,
                    override.evidence_snapshot_sha256,
                    override.independent_expert_probability,
                    override.expert_confidence,
                    override.disagreement_reason,
                    override.proposed_override_probability,
                    override.final_decision,
                    override.final_probability,
                    override.observed_outcome,
                    override.recorded_at.isoformat(),
                ),
            )

    def build_gold_summary(self) -> dict[str, Any]:
        """Materialize Gold analytical counts traceable back to Silver/Bronze tables."""

        table_counts: dict[str, int] = {}
        for table_name in ALL_WAREHOUSE_TABLES:
            row = self.conn.execute(f"SELECT COUNT(*) AS cnt FROM {table_name}").fetchone()  # noqa: S608
            table_counts[table_name] = int(row["cnt"]) if row else 0
        return {
            "db_path": str(self.db_path),
            "table_count": len(ALL_WAREHOUSE_TABLES),
            "table_row_counts": table_counts,
        }

    def export_gold_json_or_duckdb(self, output_dir: Path) -> dict[str, str]:
        """Export Gold analytical tables to JSONL (always) and DuckDB/Parquet (if installed)."""

        output_dir.mkdir(parents=True, exist_ok=True)
        exported: dict[str, str] = {}
        gold_tables = (
            "drugs",
            "microbial_origins",
            "biosynthetic_lineages",
            "clinical_trials",
            "outcome_classifications",
            "prediction_records",
            "expert_assessments",
            "confidence_history",
            "evidence_verifications",
            "conflicting_evidence",
        )
        for tbl in gold_tables:
            rows = [dict(r) for r in self.conn.execute(f"SELECT * FROM {tbl}").fetchall()]  # noqa: S608
            dest = output_dir / f"gold_{tbl}.jsonl"
            dest.write_text("\n".join(json.dumps(r, sort_keys=True) for r in rows) + ("\n" if rows else ""), "utf-8")
            exported[tbl] = str(dest)

        from fungis_bio_break.schema_manifest import write_gold_export_variables_manifest

        try:
            import duckdb  # type: ignore[import-not-found]
        except ImportError:
            var_txt = write_gold_export_variables_manifest(output_dir, db_path=self.db_path)
            exported["variables_manifest"] = str(var_txt)
            return exported

        duck_path = output_dir / "pharma_gold.duckdb"
        dconn = duckdb.connect(str(duck_path))
        try:
            for tbl in gold_tables:
                jsonl_file = exported[tbl]
                if Path(jsonl_file).stat().st_size > 0:
                    dconn.execute(f"CREATE OR REPLACE TABLE {tbl} AS SELECT * FROM read_json_auto(?)", [jsonl_file])
                    pq_path = output_dir / f"gold_{tbl}.parquet"
                    dconn.execute(f"COPY {tbl} TO ? (FORMAT PARQUET)", [str(pq_path)])
        finally:
            dconn.close()
        exported["duckdb"] = str(duck_path)
        var_txt = write_gold_export_variables_manifest(output_dir, db_path=self.db_path)
        exported["variables_manifest"] = str(var_txt)
        return exported
