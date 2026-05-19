# GROBID Paper PDF Skill

[![skills.sh](https://skills.sh/b/askeer25/grobid-paper-pdf-skill)](https://skills.sh/askeer25/grobid-paper-pdf-skill/grobid-paper-pdf)

An Agent Skill for processing scholarly PDF papers with a local Docker GROBID service.

This skill helps AI coding agents such as Codex, Claude Code, Cursor, and other tools that support the `SKILL.md` format:

- start, check, and troubleshoot local GROBID;
- convert academic PDFs to GROBID TEI XML;
- extract titles, authors, abstracts, sections, figures, references, DOI, arXiv IDs, and PDF coordinates;
- batch-process paper libraries;
- convert TEI into research-friendly JSON and RAG-ready JSONL chunks.

## Install

With the skills.sh CLI:

```bash
npx skills add https://github.com/askeer25/grobid-paper-pdf-skill --skill grobid-paper-pdf
```

Copy the `grobid-paper-pdf/` folder into your agent's skills directory.

For Codex on Windows, that is commonly:

```powershell
Copy-Item -Recurse .\grobid-paper-pdf "$env:USERPROFILE\.codex\skills\grobid-paper-pdf"
```

For Unix-like systems:

```bash
cp -R grobid-paper-pdf ~/.codex/skills/grobid-paper-pdf
```

Restart your agent if it only discovers skills at startup.

## Start GROBID

Lightweight CPU image:

```bash
docker run --rm --init --ulimit core=0 -p 8070:8070 grobid/grobid:0.9.0-crf
```

Accuracy-first full image:

```bash
docker run --rm --gpus all --init --ulimit core=0 -p 8070:8070 grobid/grobid:0.9.0-full
```

Check the local service:

```bash
python grobid-paper-pdf/scripts/grobid_pdf.py check
```

## Use

Process a PDF:

```bash
python grobid-paper-pdf/scripts/grobid_pdf.py fulltext paper.pdf --out out
```

Batch-process a folder:

```bash
python grobid-paper-pdf/scripts/batch_pipeline.py papers --out grobid-library --recursive
```

Convert TEI to JSON:

```bash
python grobid-paper-pdf/scripts/tei_to_json.py grobid-library/tei --out json --recursive
```

Create RAG chunks:

```bash
python grobid-paper-pdf/scripts/tei_to_rag_chunks.py grobid-library/tei --out rag-chunks.jsonl --recursive
```

## Privacy and Network Behavior

PDFs are processed locally by default through `http://localhost:8070`.

The skill does not upload PDFs to external services. GROBID metadata consolidation can call external services such as Crossref or biblio-glutton, so the skill keeps consolidation disabled unless explicitly requested.

## Requirements

- Docker
- Python 3.10+
- A running GROBID container

The included helper scripts use only the Python standard library.

## License

MIT
