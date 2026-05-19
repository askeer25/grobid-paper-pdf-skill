#!/usr/bin/env python3
"""Utilities for reading GROBID TEI XML with only the Python standard library."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET


TEI_NS = {"tei": "http://www.tei-c.org/ns/1.0"}
XML_NS = "{http://www.w3.org/XML/1998/namespace}"


def parse_tei(path: Path) -> ET.Element:
    return ET.parse(path).getroot()


def normalize_space(value: str | None) -> str:
    return " ".join((value or "").split())


def element_text(element: ET.Element | None) -> str:
    if element is None:
        return ""
    return normalize_space("".join(element.itertext()))


def first_text(root: ET.Element, xpath: str) -> str | None:
    text = normalize_space(root.findtext(xpath, namespaces=TEI_NS))
    return text or None


def attr_xml_id(element: ET.Element | None) -> str | None:
    if element is None:
        return None
    return element.attrib.get(f"{XML_NS}id") or element.attrib.get("xml:id")


def coords(element: ET.Element | None) -> str | None:
    if element is None:
        return None
    return element.attrib.get("coords")


def stable_id(*parts: str) -> str:
    source = "|".join(parts)
    return hashlib.sha1(source.encode("utf-8")).hexdigest()[:16]


def person_name(author: ET.Element) -> str:
    pers_name = author.find(".//tei:persName", TEI_NS)
    if pers_name is None:
        return element_text(author)

    parts: list[str] = []
    forename = " ".join(
        element_text(node) for node in pers_name.findall("tei:forename", TEI_NS) if element_text(node)
    )
    surname = element_text(pers_name.find("tei:surname", TEI_NS))
    if forename:
        parts.append(forename)
    if surname:
        parts.append(surname)
    return normalize_space(" ".join(parts)) or element_text(pers_name)


def authors(root: ET.Element) -> list[dict[str, Any]]:
    values = []
    for author in root.findall(".//tei:sourceDesc//tei:analytic/tei:author", TEI_NS):
        name = person_name(author)
        if not name:
            continue
        affiliations = [
            element_text(node)
            for node in author.findall(".//tei:affiliation", TEI_NS)
            if element_text(node)
        ]
        values.append({"name": name, "affiliations": affiliations})
    return values


def source_idno(root: ET.Element, id_type: str) -> str | None:
    expected = id_type.upper()
    source_desc = root.find(".//tei:sourceDesc", TEI_NS)
    if source_desc is None:
        return None
    for element in source_desc.findall(".//tei:idno", TEI_NS):
        if element.attrib.get("type", "").upper() == expected:
            text = element_text(element)
            if text:
                return text
    return None


def abstract(root: ET.Element) -> str | None:
    text = element_text(root.find(".//tei:profileDesc/tei:abstract", TEI_NS))
    return text or None


def publication_date(root: ET.Element) -> str | None:
    date = root.find(".//tei:sourceDesc//tei:monogr/tei:imprint/tei:date", TEI_NS)
    if date is None:
        return first_text(root, ".//tei:sourceDesc//tei:date")
    return date.attrib.get("when") or element_text(date) or None


def metadata(root: ET.Element, source: str | None = None) -> dict[str, Any]:
    return {
        "source": source,
        "title": first_text(root, ".//tei:titleStmt/tei:title")
        or first_text(root, ".//tei:sourceDesc//tei:analytic/tei:title"),
        "authors": authors(root),
        "abstract": abstract(root),
        "doi": source_idno(root, "DOI"),
        "arxiv": source_idno(root, "arXiv"),
        "journal": first_text(root, ".//tei:sourceDesc//tei:monogr/tei:title"),
        "date": publication_date(root),
    }


def section_heading(div: ET.Element) -> str | None:
    return first_text(div, "tei:head")


def section_number(div: ET.Element) -> str | None:
    head = div.find("tei:head", TEI_NS)
    if head is None:
        return None
    return head.attrib.get("n")


def paragraphs(root: ET.Element) -> list[dict[str, Any]]:
    values = []
    for index, paragraph in enumerate(root.findall(".//tei:text/tei:body//tei:p", TEI_NS), start=1):
        text = element_text(paragraph)
        if not text:
            continue
        div = paragraph
        section = None
        # ElementTree has no parent pointer; infer section by walking divs below.
        for candidate in root.findall(".//tei:text/tei:body//tei:div", TEI_NS):
            if paragraph in list(candidate.iter()):
                section = section_heading(candidate)
                break
        values.append(
            {
                "id": attr_xml_id(paragraph) or f"p{index}",
                "section": section,
                "text": text,
                "coords": coords(paragraph),
            }
        )
    return values


def sections(root: ET.Element) -> list[dict[str, Any]]:
    values = []
    for index, div in enumerate(root.findall(".//tei:text/tei:body//tei:div", TEI_NS), start=1):
        heading = section_heading(div)
        paras = [element_text(p) for p in div.findall(".//tei:p", TEI_NS) if element_text(p)]
        if not heading and not paras:
            continue
        values.append(
            {
                "id": attr_xml_id(div) or f"sec{index}",
                "number": section_number(div),
                "heading": heading,
                "text": "\n\n".join(paras),
                "paragraphs": paras,
                "coords": coords(div.find("tei:head", TEI_NS)),
            }
        )
    return values


def figures(root: ET.Element) -> list[dict[str, Any]]:
    values = []
    for index, figure in enumerate(root.findall(".//tei:figure", TEI_NS), start=1):
        head = element_text(figure.find("tei:head", TEI_NS))
        label = element_text(figure.find("tei:label", TEI_NS))
        fig_desc = element_text(figure.find("tei:figDesc", TEI_NS))
        if not (head or label or fig_desc):
            continue
        values.append(
            {
                "id": attr_xml_id(figure) or f"fig{index}",
                "label": label or None,
                "heading": head or None,
                "caption": fig_desc or None,
                "coords": coords(figure),
            }
        )
    return values


def references(root: ET.Element) -> list[dict[str, Any]]:
    values = []
    for index, ref in enumerate(root.findall(".//tei:listBibl/tei:biblStruct", TEI_NS), start=1):
        analytic = ref.find("tei:analytic", TEI_NS)
        monogr = ref.find("tei:monogr", TEI_NS)
        title = None
        if analytic is not None:
            title = first_text(analytic, "tei:title")
        if not title and monogr is not None:
            title = first_text(monogr, "tei:title")
        values.append(
            {
                "id": attr_xml_id(ref) or f"b{index}",
                "title": title,
                "authors": [person_name(a) for a in ref.findall(".//tei:author", TEI_NS) if person_name(a)],
                "doi": next(
                    (
                        element_text(node)
                        for node in ref.findall(".//tei:idno", TEI_NS)
                        if node.attrib.get("type", "").upper() == "DOI" and element_text(node)
                    ),
                    None,
                ),
                "raw": element_text(ref),
                "coords": coords(ref),
            }
        )
    return values


def tei_to_json(root: ET.Element, source: str | None = None) -> dict[str, Any]:
    return {
        "metadata": metadata(root, source),
        "abstract": abstract(root),
        "sections": sections(root),
        "paragraphs": paragraphs(root),
        "figures": figures(root),
        "references": references(root),
    }


def slugify(value: str) -> str:
    value = re.sub(r"[^A-Za-z0-9._-]+", "-", value.strip())
    return value.strip("-") or "paper"
