#!/usr/bin/env python3
"""Convert GROBID TEI XML into JSONL chunks for RAG pipelines."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from tei_utils import metadata, parse_tei, sections, stable_id


def split_text(text: str, max_chars: int, overlap: int) -> list[str]:
    text = " ".join(text.split())
    if not text:
        return []
    if len(text) <= max_chars:
        return [text]

    chunks = []
    start = 0
    while start < len(text):
        end = min(start + max_chars, len(text))
        if end < len(text):
            split_at = max(text.rfind(". ", start, end), text.rfind("; ", start, end))
            if split_at > start + max_chars // 2:
                end = split_at + 1
        chunks.append(text[start:end].strip())
        if end >= len(text):
            break
        start = max(end - overlap, 0)
    return [chunk for chunk in chunks if chunk]


def paper_id_for(path: Path, explicit: str | None) -> str:
    return explicit or path.name.replace(".tei.xml", "").replace(".xml", "")


def chunks_for(path: Path, max_chars: int, overlap: int, explicit_paper_id: str | None) -> list[dict[str, Any]]:
    root = parse_tei(path)
    meta = metadata(root, str(path))
    paper_id = paper_id_for(path, explicit_paper_id)
    title = meta.get("title")
    records = []

    abstract = meta.get("abstract")
    if isinstance(abstract, str) and abstract.strip():
        records.append(
            {
                "id": stable_id(paper_id, "abstract", abstract[:80]),
                "paper_id": paper_id,
                "source": str(path),
                "type": "abstract",
                "section": "Abstract",
                "title": title,
                "text": abstract.strip(),
                "coords": None,
                "metadata": meta,
            }
        )

    for section_index, section in enumerate(sections(root), start=1):
        heading = section.get("heading") or f"Section {section_index}"
        text = str(section.get("text") or "")
        for chunk_index, chunk in enumerate(split_text(text, max_chars, overlap), start=1):
            records.append(
                {
                    "id": stable_id(paper_id, str(section.get("id")), str(chunk_index), chunk[:80]),
                    "paper_id": paper_id,
                    "source": str(path),
                    "type": "section",
                    "section": heading,
                    "section_id": section.get("id"),
                    "chunk_index": chunk_index,
                    "title": title,
                    "text": chunk,
                    "coords": section.get("coords"),
                    "metadata": meta,
                }
            )
    return records


def iter_tei(input_path: Path, recursive: bool) -> list[Path]:
    if input_path.is_file():
        return [input_path]
    pattern = "**/*.xml" if recursive else "*.xml"
    return sorted(input_path.glob(pattern))


def main() -> int:
    parser = argparse.ArgumentParser(description="Convert GROBID TEI XML to RAG JSONL chunks.")
    parser.add_argument("input", help="TEI XML file or directory.")
    parser.add_argument("--out", default="rag-chunks.jsonl", help="Output JSONL file.")
    parser.add_argument("--recursive", action="store_true", help="Recursively scan directories.")
    parser.add_argument("--paper-id", help="Paper id to use when input is a single file.")
    parser.add_argument("--max-chars", type=int, default=1800, help="Maximum characters per chunk.")
    parser.add_argument("--overlap", type=int, default=150, help="Character overlap between chunks.")
    args = parser.parse_args()

    if args.overlap >= args.max_chars:
        parser.error("--overlap must be smaller than --max-chars")

    paths = iter_tei(Path(args.input), args.recursive)
    if not paths:
        parser.error(f"No XML files found under {args.input}")

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with out_path.open("w", encoding="utf-8") as handle:
        for path in paths:
            explicit_id = args.paper_id if len(paths) == 1 else None
            for record in chunks_for(path, args.max_chars, args.overlap, explicit_id):
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
                count += 1

    print(f"Wrote {count} chunks to {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
