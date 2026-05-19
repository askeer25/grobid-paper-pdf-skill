# GROBID Official Usage Notes

Sources checked:

- Getting started: https://grobid.readthedocs.io/en/latest/getting_started/
- Docker: https://grobid.readthedocs.io/en/latest/Grobid-docker/
- REST API: https://grobid.readthedocs.io/en/latest/Grobid-service/
- TEI output: https://grobid.readthedocs.io/en/latest/TEI-encoding-of-results/
- PDF coordinates: https://grobid.readthedocs.io/en/latest/Coordinates-in-PDF/

## Docker

GROBID's standard local deployment is Docker. The service listens on container port `8070`; examples usually map it to host `8070`.

Use the CRF image for lightweight CPU processing:

```bash
docker run --rm --init --ulimit core=0 -p 8070:8070 grobid/grobid:0.9.0-crf
```

Use the full image when accuracy matters and the machine can afford the larger image and memory use:

```bash
docker run --rm --gpus all --init --ulimit core=0 -p 8070:8070 grobid/grobid:0.9.0-full
```

The full image includes Deep Learning resources and can use Linux GPU automatically. On Windows and macOS, Docker GPU support for this image is not generally available, so CPU fallback is expected.

To mount a custom config, bind an absolute host path to `/opt/grobid/grobid-home/config/grobid.yaml`.

## Service Defaults

Root URL: `http://localhost:8070`

Main services:

- `POST /api/processFulltextDocument`: full PDF to TEI XML.
- `POST /api/processHeaderDocument`: header metadata to TEI XML, or BibTeX via `Accept: application/x-bibtex`.
- `POST /api/processReferences`: PDF bibliography to TEI XML.
- `POST /api/processCitation`: one raw citation string to TEI XML or BibTeX.
- `POST /api/processCitationList`: multiple raw citation strings.
- `POST /api/referenceAnnotations`: JSON reference annotations with PDF coordinates.
- `POST /api/annotatePDF`: annotated PDF, documented as experimental and modifying the PDF output.

Use TEI XML as the canonical output. The GROBID REST service returns TEI; Markdown and JSON are client-side conversions available in the Python client and are lossy.

## Parameters

Common file upload field:

- `input`: required PDF file for PDF services.

Consolidation:

- `consolidateHeader`: `0` none, `1` full metadata enrichment, `2` DOI only, `3` header DOI-only if DOI was extracted.
- `consolidateCitations`: `0` none, `1` full metadata enrichment, `2` DOI only.
- `consolidateFunders`: `0` none, `1` full metadata enrichment, `2` DOI only.

Default skill behavior should avoid consolidation unless the user requests external metadata enrichment, because it can call Crossref or biblio-glutton and slow processing substantially.

Useful fulltext parameters:

- `teiCoordinates`: repeatable structure name, for example `figure`, `biblStruct`, `ref`, `head`, `p`, `s`, `persName`, `title`, `affiliation`, `formula`, `note`.
- `segmentSentences`: `1` to add sentence segmentation, needed when requesting `s` coordinates.
- `includeRawCitations`: `1` to keep raw reference strings.
- `includeRawAffiliations`: `1` to include raw affiliation strings.
- `start`, `end`: page range, first page is `1`.

## Coordinates

Coordinates are available for full text TEI processing and PDF annotation JSON. Known coordinate-capable structures include bibliographic/figure/table/formula reference markers (`ref`), bibliography entries (`biblStruct`), author names (`persName`), figures/tables (`figure`), formulas (`formula`), section headings (`head`), sentences (`s`), paragraphs (`p`), footnotes (`note`), titles (`title`), and affiliations (`affiliation`).

Coordinates are tied to the original PDF coordinate system. When combining GROBID output with other PDF libraries, check origin, page boxes, scaling, and page numbering.

## Status Codes and Retry

Common status codes:

- `200`: success.
- `204`: completed but no extractable structured content.
- `400`: bad request or missing parameters.
- `500`: service error.
- `503`: service unavailable, often all threads are busy.

Suggested waits for `503`:

- Header: about 2 seconds.
- Fulltext: 5-10 seconds.
- References: 3-6 seconds.
- Citation parsing: about 1 second.
- Annotation: 5-10 seconds.

## Memory and Quality Notes

Docker memory guidance from official docs:

- Header-only extraction: about 2 GB.
- References: about 3 GB.
- Fulltext: about 4 GB.
- Intensive or parallel processing: 6-8 GB.

GROBID guarantees well-formed XML in normal operation, but schema validation can still fail on difficult PDFs. Treat validation failure as a signal to inspect or filter problematic documents.
