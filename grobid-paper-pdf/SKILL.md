---
name: grobid-paper-pdf
description: Process scholarly and technical PDF papers with a local Docker GROBID service. Use when Codex needs to deploy, check, or troubleshoot GROBID locally; convert academic PDFs to TEI XML; extract paper metadata, authors, abstracts, body structure, references, DOI, journal data, or PDF coordinates; batch-process PDF directories; or prepare GROBID TEI output for downstream Markdown, JSON, search, citation, or LLM workflows.
---

# GROBID Paper PDF

## Core Workflow

Use GROBID as a local HTTP service, normally at `http://localhost:8070`. Prefer the REST API or Python client over GROBID batch mode, because upstream documents batch mode as deprecated.

Before processing PDFs:

1. Check whether the service is reachable.
2. If unavailable, help the user start Docker:
   - Lightweight CPU default: `docker run --rm --init --ulimit core=0 -p 8070:8070 grobid/grobid:0.9.0-crf`
   - Accuracy-first full image: `docker run --rm --gpus all --init --ulimit core=0 -p 8070:8070 grobid/grobid:0.9.0-full`
3. Explain that full image is larger and more accurate; CRF image is smaller, CPU-only, faster, and usually enough for local batch extraction.

For official endpoint details, Docker notes, coordinate options, and troubleshooting, read `references/grobid-official.md`.

## Processing PDFs

Use `scripts/grobid_pdf.py` for repeatable local extraction when a simple REST workflow is enough:

```bash
python scripts/grobid_pdf.py fulltext paper.pdf --out out
python scripts/grobid_pdf.py header papers/ --out headers --metadata
python scripts/grobid_pdf.py references papers/ --out refs --consolidate-citations 0
python scripts/grobid_pdf.py fulltext paper.pdf --coordinates figure,biblStruct,ref,head,p
```

Default to TEI XML output. Treat TEI as the canonical source format. If the user asks for Markdown or JSON, either convert from TEI in a separate step or use the Python GROBID client, noting that those formats are lossy client-side projections.

## Research Outputs

Use these scripts after TEI exists:

```bash
python scripts/tei_to_json.py out/paper.fulltext.tei.xml --out json
python scripts/tei_to_json.py out/ --out json --recursive
python scripts/tei_to_rag_chunks.py out/ --out chunks.jsonl --recursive
python scripts/tei_to_rag_chunks.py out/paper.fulltext.tei.xml --paper-id paper-001
```

- `tei_to_json.py` produces research-friendly JSON with metadata, abstract, sections, paragraphs, figures, and references.
- `tei_to_rag_chunks.py` produces JSONL chunks keyed by paper id, section, chunk text, optional coordinates, and paper metadata.
- Prefer section-aware chunks for RAG over fixed-size chunks from raw PDF text.

For full directory workflows, use `scripts/batch_pipeline.py`:

```bash
python scripts/batch_pipeline.py papers --out grobid-library --recursive
python scripts/batch_pipeline.py papers --out grobid-library --coordinates figure,biblStruct,ref,head,p
python scripts/batch_pipeline.py papers --out grobid-library --force
```

The pipeline writes TEI files under `tei/` and reports under `reports/`, including `catalog.jsonl`, `catalog.csv`, and `failures.json`. It skips existing TEI unless `--force` is set.

## API Choices

- Use `processFulltextDocument` for complete scholarly PDF structuring: header, abstract, body, figures/tables, citations, and bibliography.
- Use `processHeaderDocument` for title, authors, affiliations, abstract-level metadata, DOI, journal, volume, issue, and publication date.
- Use `processReferences` for bibliography extraction from a PDF.
- Use `processCitation` or `processCitationList` for raw reference strings.
- Use `referenceAnnotations` when the user needs JSON annotation coordinates for references over a PDF viewer.

Only enable consolidation when the user explicitly needs external metadata enrichment. It can call Crossref or biblio-glutton and has meaningful latency and rate-limit implications. Use `0` by default, `2` for DOI-only enrichment, and `1` for full metadata enrichment.

## Coordinates

When the user needs layout grounding, add `teiCoordinates` values to fulltext processing. Common structures include `figure`, `biblStruct`, `ref`, `head`, `p`, `s`, `persName`, `title`, `affiliation`, `formula`, and `note`.

Use `segmentSentences=1` when sentence-level `s` coordinates are required. Remind the user that GROBID coordinates refer to the original PDF page coordinate system and may need conversion before use with libraries such as PyMuPDF or pdfplumber.

## Failure Handling

If GROBID returns `503`, wait and retry; fulltext and annotation requests often need 5-10 seconds before retrying. If Docker exits or the container is killed, suspect memory first: fulltext generally needs about 4 GB RAM, references about 3 GB, and heavier parallel processing 6-8 GB.

If extraction quality is poor, compare CRF and full images, disable or enable consolidation deliberately, and inspect the TEI rather than relying only on lossy Markdown or JSON projections.
