"""Commercial-reuse rights evaluation across sources, recipes, models, and records.

Implements a fail-closed `--commercial-safe` policy inspired by BioMCP's source
exclusion controls: unverified licenses, non-commercial clauses, commercial-contact
requirements, and record-level `all-rights-reserved` / `CC-BY-NC` items are excluded.
"""

from __future__ import annotations

from fungis_bio_break.fetch import DownloadRecipe
from fungis_bio_break.models import AssertionRecord, SourceSpec

RECORD_FILTERABLE_SOURCES = frozenset({"gbif", "inaturalist", "huggingface-hub"})

UNIFORM_EXCLUSION_PHRASES = (
    "noncommercial",
    "non-commercial",
    "academic",
    "contact dsmz",
    "benefit-sharing",
    "substantial",
    "differ; inspect",
    "rights vary",
    "record-specific",
    "repository-specific",
    "individual ontologies",
)

PERMISSIVE_LICENSE_PHRASES = (
    "cc0",
    "cc by 4.0",
    "cc-by-4.0",
    "cc by 3.0",
    "cc-by-3.0",
    "creative commons attribution 4.0",
    "cc by-sa",
    "cc-by-sa",
    "mit",
    "apache-2.0",
    "apache 2.0",
    "bsd",
    "public domain",
)

COMMERCIAL_INAT_CODES = frozenset({"cc0", "cc-by", "cc-by-sa"})


def is_gbif_license_commercial_safe(license_value: object) -> bool:
    if not isinstance(license_value, str) or not license_value.strip():
        return False
    lower = license_value.strip().lower()
    if "by-nc" in lower or "by-nd" in lower or "noncommercial" in lower:
        return False
    return (
        "publicdomain/zero" in lower
        or "cc0" in lower
        or "/licenses/by/" in lower
        or "cc_by_" in lower
        or lower.startswith("cc by")
    )


def assess_source_commercial_safety(spec: SourceSpec) -> tuple[bool, str]:
    """Check whether a source is uniformly commercial-safe without per-record filtering."""

    if not spec.license_verified:
        return False, f"Source '{spec.id}' has license_verified=False in registry/sources.yaml"

    lower = spec.license.lower()
    # AlphaFold DB notes that out-of-scope AlphaFold Kinome is CC BY-NC 4.0 while standard models are CC BY 4.0.
    if spec.id == "alphafold-db" and "standard structure predictions returned by this connector are cc by 4.0" in lower:
        return True, "Standard AlphaFold DB predictions are CC BY 4.0"

    if "by-nc" in lower:
        return False, f"Source '{spec.id}' carries a non-commercial restriction ({spec.license})"

    for phrase in UNIFORM_EXCLUSION_PHRASES:
        if phrase in lower:
            return False, f"Source '{spec.id}' requires commercial/per-record clearance ({spec.license})"

    if any(phrase in lower for phrase in PERMISSIVE_LICENSE_PHRASES):
        return True, f"Verified permissive open license ({spec.license})"

    return False, f"Source '{spec.id}' lacks an explicitly recognized commercial-safe license ({spec.license})"


def supports_commercial_safe_execution(spec: SourceSpec) -> tuple[bool, str]:
    """Check whether an executable connector can run under `--commercial-safe`."""

    uniform_ok, reason = assess_source_commercial_safety(spec)
    if uniform_ok:
        return True, reason
    if spec.id in RECORD_FILTERABLE_SOURCES and spec.license_verified:
        return True, f"Source '{spec.id}' enforces per-record commercial-safe license filtering at query time"
    return False, reason


def assess_recipe_commercial_safety(recipe: DownloadRecipe) -> tuple[bool, str]:
    if not recipe.license_verified:
        return False, f"Recipe '{recipe.id}' has license_verified=False"
    lower = recipe.license.lower()
    if "by-nc" in lower or "noncommercial" in lower or "non-commercial" in lower:
        return False, f"Recipe '{recipe.id}' carries a non-commercial restriction ({recipe.license})"
    if any(phrase in lower for phrase in PERMISSIVE_LICENSE_PHRASES):
        return True, f"Verified permissive recipe license ({recipe.license})"
    return False, f"Recipe '{recipe.id}' license is not confirmed commercial-safe ({recipe.license})"


def assess_record_commercial_safety(
    record: AssertionRecord,
    spec: SourceSpec | None,
) -> tuple[bool, str]:
    """Audit an individual persisted AssertionRecord for commercial-reuse safety."""

    if spec is None:
        return False, f"Record '{record.record_id}' references unregistered source '{record.source}'"
    if not spec.license_verified:
        return False, f"Record '{record.record_id}' comes from unverified-license source '{record.source}'"

    if record.source == "gbif":
        if record.record_type == "taxon_match":
            return True, "GBIF Backbone checklist match (CC BY 4.0)"
        occ_lic = record.attributes.get("license")
        if not is_gbif_license_commercial_safe(occ_lic):
            return False, f"GBIF record '{record.record_id}' has non-commercial or missing license '{occ_lic}'"
        for medium in record.attributes.get("media") or []:
            if isinstance(medium, dict) and "license" in medium:
                if not is_gbif_license_commercial_safe(medium.get("license")):
                    return (
                        False,
                        f"GBIF record '{record.record_id}' includes non-commercial media ({medium.get('license')})",
                    )
        return True, f"GBIF occurrence license verified ({occ_lic})"

    if record.source == "inaturalist":
        obs_code = str(record.attributes.get("license_code") or "").strip().lower()
        if obs_code not in COMMERCIAL_INAT_CODES:
            return (
                False,
                f"iNaturalist record '{record.record_id}' has non-commercial observation license_code='{obs_code}'",
            )
        for photo in record.attributes.get("photos") or []:
            if isinstance(photo, dict):
                pcode = str(photo.get("license_code") or "").strip().lower()
                if pcode not in COMMERCIAL_INAT_CODES:
                    return (
                        False,
                        f"iNaturalist record '{record.record_id}' contains photo with license_code='{pcode}'",
                    )
        return True, f"iNaturalist observation and photo licenses verified ({obs_code})"

    if record.source == "huggingface-hub":
        if record.attributes.get("commercial_safe") is True:
            return True, f"Hugging Face checkpoint license verified ({record.attributes.get('licenses')})"
        return (
            False,
            f"Hugging Face record '{record.record_id}' is not commercial-safe "
            f"(licenses={record.attributes.get('licenses')}, gated={record.attributes.get('gated')})",
        )

    return assess_source_commercial_safety(spec)
