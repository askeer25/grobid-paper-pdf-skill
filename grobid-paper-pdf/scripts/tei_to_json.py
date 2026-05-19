#!/usr/bin/env python3
"""Convert GROBID TEI XML into research-friendly JSON."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from tei_utils import parse_tei, slugify, tei_to_json


def iter_tei(input_path: Path, recursive: bool) -> list[Path]:
    if input_path.is_file():
        return [input_path]
    pattern = "**/*.xml" if recursive else "*.xml"
    return sorted(input_path.glob(pattern))


def output_path(path: Path, out_dir: Path) -> Path:
    stem = path.name
    for suffix in (".tei.xml", ".xml"):
        if stem.endswith(suffix):
            stem = stem[: -len(suffix)]
            break
    return out_dir / f"{slugify(stem)}.json"


def convert_one(path: Path, out_dir: Path, pretty: bool) -> Path:
    root = parse_tei(path)
    payload = tei_to_json(root, str(path))
    out_path = output_path(path, out_dir)
    out_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2 if pretty else None) + "\n",
        encoding="utf-8",
    )
    return out_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Convert GROBID TEI XML to JSON.")
    parser.add_argument("input", help="TEI XML file or directory.")
    parser.add_argument("--out", default="json-output", help="Output directory.")
    parser.add_argument("--recursive", action="store_true", help="Recursively scan directories.")
    parser.add_argument("--compact", action="store_true", help="Write compact JSON.")
    args = parser.parse_args()

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    paths = iter_tei(Path(args.input), args.recursive)
    if not paths:
        parser.error(f"No XML files found under {args.input}")

    for path in paths:
        out_path = convert_one(path, out_dir, pretty=not args.compact)
        print(f"Wrote {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
