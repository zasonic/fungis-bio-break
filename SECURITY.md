# Security policy

## Supported versions

The `main` branch and the latest tagged release receive security fixes. Version 0.1.x is an alpha research interface; pin a release and review run manifests before production use.

## Reporting a vulnerability

Use GitHub's **Private vulnerability reporting / Security Advisories** feature for `zasonic/fungis-bio-break`. Do not open a public issue for exploitable vulnerabilities, credentials, private run data, or restricted upstream content.

Include the affected command/version, a minimal reproduction, expected and actual behavior, and whether upstream credentials or private data may be exposed. Remove secrets and sensitive record content from logs.

## Security boundaries

- Connectors make read-only requests to public upstream services; they do not submit jobs or modify remote records.
- API keys are read from environment variables, never written into source or committed examples.
- Run manifests retain request URLs. Review them before sharing because query terms or signed parameters can be sensitive.
- Download adapters must use HTTPS, size ceilings, checksums, and isolated output directories.
- No connector may bypass authentication, licensing, robots directives, embargoes, or rate limits.
