#!/usr/bin/env python3
"""Batch-process a PDF library with GROBID and produce research indexes."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

from grobid_pdf import (
    DEFAULT_RETRY_WAIT,
    extract_metadata,
    output_path_for,
    parse_coordinate_fields,
    request_grobid,
)


def iter_pdfs(input_dir: Path, recursive: bool) -> list[Path]:
    pattern = "**/*.pdf" if recursive else "*.pdf"
    return sorted(input_dir.glob(pattern))


def build_fields(args: argparse.Namespace) -> list[tuple[str, str]]:
    fields: list[tuple[str, str]] = []
    if args.consolidate_header is not None:
        fields.append(("consolidateHeader", str(args.consolidate_header)))
    if args.consolidate_citations is not None:
        fields.append(("consolidateCitations", str(args.consolidate_citations)))
    if args.include_raw_citations:
        fields.append(("includeRawCitations", "1"))
    if args.include_raw_affiliations:
        fields.append(("includeRawAffiliations", "1"))
    if args.segment_sentences:
        fields.append(("segmentSentences", "1"))
    fields.extend(parse_coordinate_fields(args.coordinates))
    return fields


def write_catalog_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def write_catalog_csv(path: Path, records: list[dict[str, Any]]) -> None:
    fields = ["pdf", "tei", "title", "doi", "journal", "date", "reference_count", "status"]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for record in records:
            metadata = record.get("metadata") or {}
            writer.writerow(
                {
                    "pdf": record.get("pdf"),
                    "tei": record.get("tei"),
                    "title": metadata.get("title"),
                    "doi": metadata.get("doi"),
                    "journal": metadata.get("journal"),
                    "date": metadata.get("date"),
                    "reference_count": metadata.get("reference_count"),
                    "status": record.get("status"),
                }
            )


def main() -> int:
    parser = argparse.ArgumentParser(description="Batch-process PDFs with local GROBID.")
    parser.add_argument("input", help="Directory containing PDF files.")
    parser.add_argument("--out", default="grobid-library", help="Output directory.")
    parser.add_argument("--server", default="http://localhost:8070", help="GROBID server root URL.")
    parser.add_argument("--service", choices=["fulltext", "header", "references"], default="fulltext")
    parser.add_argument("--recursive", action="store_true", help="Recursively scan for PDFs.")
    parser.add_argument("--force", action="store_true", help="Reprocess PDFs even when TEI exists.")
    parser.add_argument("--retries", type=int, default=2, help="Retries for HTTP 503 responses.")
    parser.add_argument("--retry-wait", type=float, help="Seconds to wait between 503 retries.")
    parser.add_argument("--timeout", type=int, default=120, help="HTTP timeout in seconds.")
    parser.add_argument("--coordinates", help="Comma-separated teiCoordinates values.")
    parser.add_argument("--segment-sentences", action="store_true")
    parser.add_argument("--include-raw-citations", action="store_true")
    parser.add_argument("--include-raw-affiliations", action="store_true")
    parser.add_argument("--consolidate-header", choices=["0", "1", "2", "3"], default=None)
    parser.add_argument("--consolidate-citations", choices=["0", "1", "2"], default=None)
    args = parser.parse_args()

    input_dir = Path(args.input)
    if not input_dir.is_dir():
        parser.error(f"Input is not a directory: {input_dir}")

    out_dir = Path(args.out)
    tei_dir = out_dir / "tei"
    reports_dir = out_dir / "reports"
    tei_dir.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)

    pdfs = iter_pdfs(input_dir, args.recursive)
    if not pdfs:
        parser.error(f"No PDFs found under {input_dir}")

    records: list[dict[str, Any]] = []
    failures: list[dict[str, str]] = []
    fields = build_fields(args)
    retry_wait = args.retry_wait or DEFAULT_RETRY_WAIT[args.service]

    for pdf_path in pdfs:
        tei_path = output_path_for(pdf_path, tei_dir, args.service)
        record: dict[str, Any] = {
            "pdf": str(pdf_path),
            "tei": str(tei_path),
            "status": "skipped" if tei_path.exists() and not args.force else "processed",
        }
        try:
            if not tei_path.exists() or args.force:
                tei_bytes = request_grobid(
                    args.server,
                    args.service,
                    pdf_path,
                    fields,
                    args.retries,
                    retry_wait,
                    args.timeout,
                )
                tei_path.write_bytes(tei_bytes)
            else:
                tei_bytes = tei_path.read_bytes()
            record["metadata"] = extract_metadata(tei_bytes)
            print(f"{record['status']}: {pdf_path.name}")
        except Exception as exc:  # noqa: BLE001 - preserve batch progress.
            record["status"] = "failed"
            record["error"] = str(exc)
            failures.append({"pdf": str(pdf_path), "error": str(exc)})
            print(f"failed: {pdf_path.name}: {exc}")
        records.append(record)

    write_catalog_jsonl(reports_dir / "catalog.jsonl", records)
    write_catalog_csv(reports_dir / "catalog.csv", records)
    (reports_dir / "failures.json").write_text(
        json.dumps(failures, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Wrote reports to {reports_dir}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
