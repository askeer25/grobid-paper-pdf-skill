#!/usr/bin/env python3
"""Small standard-library client for a local GROBID service."""

from __future__ import annotations

import argparse
import json
import mimetypes
import sys
import time
import uuid
from pathlib import Path
from typing import Iterable
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET


SERVICE_PATHS = {
    "fulltext": "/api/processFulltextDocument",
    "header": "/api/processHeaderDocument",
    "references": "/api/processReferences",
}

DEFAULT_RETRY_WAIT = {
    "fulltext": 7.0,
    "header": 2.0,
    "references": 4.0,
}

TEI_NS = {"tei": "http://www.tei-c.org/ns/1.0"}


def build_multipart(pdf_path: Path, fields: list[tuple[str, str]]) -> tuple[bytes, str]:
    boundary = f"----grobid-paper-pdf-{uuid.uuid4().hex}"
    chunks: list[bytes] = []

    for name, value in fields:
        chunks.append(f"--{boundary}\r\n".encode())
        chunks.append(f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode())
        chunks.append(str(value).encode())
        chunks.append(b"\r\n")

    content_type = mimetypes.guess_type(pdf_path.name)[0] or "application/pdf"
    chunks.append(f"--{boundary}\r\n".encode())
    chunks.append(
        (
            f'Content-Disposition: form-data; name="input"; filename="{pdf_path.name}"\r\n'
            f"Content-Type: {content_type}\r\n\r\n"
        ).encode()
    )
    chunks.append(pdf_path.read_bytes())
    chunks.append(b"\r\n")
    chunks.append(f"--{boundary}--\r\n".encode())
    return b"".join(chunks), boundary


def request_grobid(
    server: str,
    service: str,
    pdf_path: Path,
    fields: list[tuple[str, str]],
    retries: int,
    retry_wait: float,
    timeout: int,
) -> bytes:
    body, boundary = build_multipart(pdf_path, fields)
    url = urljoin(server.rstrip("/") + "/", SERVICE_PATHS[service].lstrip("/"))
    headers = {
        "Accept": "application/xml",
        "Content-Type": f"multipart/form-data; boundary={boundary}",
    }

    for attempt in range(retries + 1):
        req = Request(url, data=body, headers=headers, method="POST")
        try:
            with urlopen(req, timeout=timeout) as response:
                if response.status == 204:
                    return b""
                return response.read()
        except HTTPError as exc:
            if exc.code == 503 and attempt < retries:
                time.sleep(retry_wait)
                continue
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"GROBID HTTP {exc.code} for {pdf_path}: {detail}") from exc
        except URLError as exc:
            raise RuntimeError(f"Could not reach GROBID at {server}: {exc.reason}") from exc

    raise RuntimeError(f"GROBID did not return a response for {pdf_path}")


def check_server(server: str, timeout: int) -> int:
    try:
        with urlopen(server.rstrip("/") + "/", timeout=timeout) as response:
            print(f"OK: {server} responded with HTTP {response.status}")
            return 0
    except Exception as exc:  # noqa: BLE001 - CLI should print the real connectivity error.
        print(f"ERROR: could not reach {server}: {exc}", file=sys.stderr)
        return 1


def iter_pdfs(input_path: Path, recursive: bool) -> Iterable[Path]:
    if input_path.is_file():
        if input_path.suffix.lower() != ".pdf":
            raise ValueError(f"Input file is not a PDF: {input_path}")
        yield input_path
        return

    if not input_path.is_dir():
        raise ValueError(f"Input path does not exist: {input_path}")

    pattern = "**/*.pdf" if recursive else "*.pdf"
    yield from sorted(input_path.glob(pattern))


def output_path_for(pdf_path: Path, out_dir: Path, service: str) -> Path:
    suffix = {
        "fulltext": ".fulltext.tei.xml",
        "header": ".header.tei.xml",
        "references": ".references.tei.xml",
    }[service]
    return out_dir / f"{pdf_path.stem}{suffix}"


def first_text(root: ET.Element, xpath: str) -> str | None:
    value = root.findtext(xpath, namespaces=TEI_NS)
    if value is None:
        return None
    value = " ".join(value.split())
    return value or None


def all_text(root: ET.Element, xpath: str) -> list[str]:
    values = []
    for element in root.findall(xpath, namespaces=TEI_NS):
        text = " ".join("".join(element.itertext()).split())
        if text:
            values.append(text)
    return values


def extract_metadata(tei_bytes: bytes) -> dict[str, object]:
    if not tei_bytes.strip():
        return {}

    root = ET.fromstring(tei_bytes)
    source_desc = root.find(".//tei:sourceDesc", TEI_NS)

    def source_idno(id_type: str) -> str | None:
        if source_desc is None:
            return None
        for element in source_desc.findall(".//tei:idno", TEI_NS):
            if element.attrib.get("type", "").upper() == id_type and element.text:
                return element.text.strip()
        return None

    return {
        "title": first_text(root, ".//tei:titleStmt/tei:title"),
        "authors": all_text(root, ".//tei:sourceDesc//tei:analytic/tei:author/tei:persName"),
        "abstract": first_text(root, ".//tei:profileDesc/tei:abstract"),
        "doi": source_idno("DOI"),
        "arxiv": source_idno("ARXIV"),
        "journal": first_text(root, ".//tei:sourceDesc//tei:monogr/tei:title"),
        "date": first_text(root, ".//tei:sourceDesc//tei:date"),
        "reference_count": len(root.findall(".//tei:listBibl/tei:biblStruct", TEI_NS)),
    }


def write_metadata(path: Path, tei_bytes: bytes) -> None:
    metadata_path = path.with_suffix(path.suffix + ".metadata.json")
    metadata_path.write_text(
        json.dumps(extract_metadata(tei_bytes), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def parse_coordinate_fields(value: str | None) -> list[tuple[str, str]]:
    if not value:
        return []
    return [("teiCoordinates", item.strip()) for item in value.split(",") if item.strip()]


def process(args: argparse.Namespace) -> int:
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    fields: list[tuple[str, str]] = []
    if args.consolidate_header is not None:
        fields.append(("consolidateHeader", str(args.consolidate_header)))
    if args.consolidate_citations is not None:
        fields.append(("consolidateCitations", str(args.consolidate_citations)))
    if args.consolidate_funders is not None:
        fields.append(("consolidateFunders", str(args.consolidate_funders)))
    if args.include_raw_citations:
        fields.append(("includeRawCitations", "1"))
    if args.include_raw_affiliations:
        fields.append(("includeRawAffiliations", "1"))
    if args.segment_sentences:
        fields.append(("segmentSentences", "1"))
    if args.start is not None:
        fields.append(("start", str(args.start)))
    if args.end is not None:
        fields.append(("end", str(args.end)))
    fields.extend(parse_coordinate_fields(args.coordinates))

    retry_wait = args.retry_wait or DEFAULT_RETRY_WAIT[args.service]
    pdfs = list(iter_pdfs(Path(args.input), args.recursive))
    if not pdfs:
        print(f"No PDF files found under {args.input}", file=sys.stderr)
        return 1

    failures = 0
    for pdf_path in pdfs:
        output_path = output_path_for(pdf_path, out_dir, args.service)
        try:
            tei_bytes = request_grobid(
                args.server,
                args.service,
                pdf_path,
                fields,
                args.retries,
                retry_wait,
                args.timeout,
            )
            output_path.write_bytes(tei_bytes)
            if args.metadata:
                write_metadata(output_path, tei_bytes)
            print(f"Wrote {output_path}")
        except Exception as exc:  # noqa: BLE001 - keep batch processing going.
            failures += 1
            print(f"ERROR: {exc}", file=sys.stderr)

    return 1 if failures else 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Process scholarly PDFs with a local GROBID REST service."
    )
    parser.add_argument(
        "--server",
        default="http://localhost:8070",
        help="GROBID server root URL. Default: %(default)s",
    )
    parser.add_argument("--timeout", type=int, default=120, help="HTTP timeout in seconds.")

    subparsers = parser.add_subparsers(dest="command", required=True)

    check = subparsers.add_parser("check", help="Check whether the GROBID service is reachable.")
    check.set_defaults(func=lambda args: check_server(args.server, args.timeout))

    for service in SERVICE_PATHS:
        sub = subparsers.add_parser(service, help=f"Run {service} extraction.")
        sub.add_argument("input", help="PDF file or directory containing PDF files.")
        sub.add_argument("--out", default="grobid-output", help="Output directory.")
        sub.add_argument("--recursive", action="store_true", help="Recursively process PDFs.")
        sub.add_argument("--metadata", action="store_true", help="Write brief metadata JSON.")
        sub.add_argument("--retries", type=int, default=2, help="Retries for HTTP 503 responses.")
        sub.add_argument("--retry-wait", type=float, help="Seconds to wait between 503 retries.")
        sub.add_argument("--consolidate-header", choices=["0", "1", "2", "3"], default=None)
        sub.add_argument("--consolidate-citations", choices=["0", "1", "2"], default=None)
        sub.add_argument("--consolidate-funders", choices=["0", "1", "2"], default=None)
        sub.add_argument("--include-raw-citations", action="store_true")
        sub.add_argument("--include-raw-affiliations", action="store_true")
        sub.add_argument("--segment-sentences", action="store_true")
        sub.add_argument("--coordinates", help="Comma-separated teiCoordinates values.")
        sub.add_argument("--start", type=int, help="First page to process, starting at 1.")
        sub.add_argument("--end", type=int, help="Last page to process.")
        sub.set_defaults(service=service, func=process)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
