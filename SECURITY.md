# Security Policy

## Local Processing

This skill is designed for local PDF processing through a local GROBID service, normally at `http://localhost:8070`.

The included scripts do not upload PDFs to third-party services. They send PDF content only to the configured GROBID server URL.

## External Network Calls

GROBID consolidation can enrich metadata through external services such as Crossref or biblio-glutton. This skill keeps consolidation disabled by default. Enable consolidation only when you understand the privacy and rate-limit implications.

## Reporting Issues

Please report security issues through GitHub issues if the repository does not expose a private advisory workflow.

Include:

- affected script or workflow;
- reproduction steps;
- expected vs. actual behavior;
- whether sensitive PDFs or metadata could be exposed.
