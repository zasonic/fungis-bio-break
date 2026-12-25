# Contributing

Thank you for improving Fungi’s Bio Break. The central rule is **add reliable routing and evidence, not unsupported certainty**.

## Before adding a source

1. Check `registry/sources.yaml` and existing issues for the resource or an equivalent maintained service.
2. Prefer an official API, versioned download, DOI, or maintained client over screen scraping.
3. Record the homepage and official documentation, native identifiers, modalities, explicit organism groups, organism scope, access/authentication, and license status.
4. Mark license details unverified unless you inspected the upstream terms. Never infer openness from public accessibility.
5. Explain whether a connector is necessary. A well-maintained download plus a manifest may be better than a new live adapter.

## Connector requirements

A new executable connector must:

- use bounded HTTPS requests and respect upstream rate limits;
- retain exact response bytes and SHA-256 through `CollectionContext.capture_json`;
- preserve native identifiers and source record URLs;
- return `success` or `empty` accurately and raise `ConnectorError` for failures;
- set `ConnectorResult.complete=false` when a bounded operation has a detected pagination or fetch shortfall;
- never convert timeout/error/empty responses into biological absence;
- keep source-specific fields in `attributes` rather than forcing lossy normalization;
- avoid creating organism–compound, organism–literature, or taxon-equivalence links from search terms alone;
- preserve Bacteria and Archaea as distinct native domain assertions and keep strain records separate from species generalizations;
- include offline mocked-transport tests and registry consistency checks;
- document authentication and licensing constraints.

Live tests must be optional. A pull request cannot depend on a third-party service being available.

## Generated files

After editing models or the registry, run:

```bash
python scripts/generate_atlas.py
python scripts/export_schemas.py
```

Commit `docs/SOURCES.md` and `schemas/` together with their source changes.

## Validation

```bash
ruff check src tests scripts
pytest
fbb sources validate
```

For a small optional live check:

```bash
fbb resolve "Pleurotus ostreatus" --limit 2 --output-root smoke-runs
```

Review the output manifest before sharing it. Do not commit credentials, API keys, downloaded restricted data, or large run directories.

## Taxonomy changes

Automatic “accepted name” or cross-source equivalence logic requires especially strong evidence and reviewer scrutiny. Candidate matches must carry source, match method, score/confidence where available, query, retrieval time, and a relationship type. One-to-many and conflicting mappings must remain representable.

## Security and responsible access

Do not bypass paywalls, registration, robots directives, API quotas, embargoed genome access, or institutional restrictions. Report security concerns through [SECURITY.md](SECURITY.md), not a public issue.
