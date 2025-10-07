import os
import re
from typing import Dict, List, Tuple

try:
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Pt, Inches
except Exception:
    raise SystemExit("python-docx is required. Please install with: pip install python-docx")

SRC_TXT = os.path.abspath("synopsis.txt")
OUT_DOCX = os.path.abspath("Mini Project Synopsis (Arranged from TXT).docx")

# Target section order per college format
TARGET_SECTIONS = [
    "Introduction",
    "Motivation",
    "Problem Statement",
    "Objectives",
    "Literature review",
    "Tools and Technology",
    "Methodology",
    "Applications",
    "Conclusion/ Expected Outcome",
    "References",
]

# Subheading size per guidelines
MAIN_HEADING_SIZE = 16
SUB_HEADING_SIZE = 14
CONTENT_SIZE = 12
FONT_NAME = "Times New Roman"

SECTION_KEYS = {
    "introduction": "Introduction",
    "motivation": "Motivation",
    "problem statement": "Problem Statement",
    "objectives": "Objectives",
    "literature review": "Literature review",
    "tools and technology": "Tools and Technology",
    "methodology": "Methodology",
    "applications": "Applications",
    "conclusion": "Conclusion/ Expected Outcome",
    "expected outcome": "Conclusion/ Expected Outcome",
    "references": "References",
    # Also map some synonyms from the provided TXT
    "system analysis and design": "Methodology",
}

SUBHEAD_RE = re.compile(r"^(\d+\.\d+)\s+(.+)$")


def read_txt(path: str) -> List[str]:
    if not os.path.exists(path):
        raise SystemExit(f"Source file not found: {path}")
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        return [line.rstrip("\n") for line in f]


def parse_sections(lines: List[str]) -> Tuple[Dict[str, List[Tuple[str, str]]], List[str]]:
    """Return mapping: section -> list of (subheading, paragraph text). Also return warnings."""
    current_section = None
    current_sub = None
    store: Dict[str, List[Tuple[str, str]]] = {}
    warnings: List[str] = []

    buffer: List[str] = []

    def flush_buffer():
        nonlocal buffer, current_section, current_sub
        if not buffer:
            return
        text = " ".join(x.strip() for x in buffer if x.strip())
        if not text:
            buffer = []
            return
        key = current_section or "Misc"
        store.setdefault(key, [])
        store[key].append((current_sub or "", text))
        buffer = []

    for raw in lines:
        line = raw.strip(" \t\u200b\ufeff")
        if not line:
            continue
        low = line.lower()
        # Detect top-level section
        if low in SECTION_KEYS:
            flush_buffer()
            current_section = SECTION_KEYS[low]
            current_sub = None
            continue
        # Detect subheading like `2.1 Background`
        m = SUBHEAD_RE.match(line)
        if m:
            flush_buffer()
            current_sub = m.group(2).strip()
            continue
        # Treat bullet prefixes as content
        buffer.append(line.lstrip("-•>\t "))

    flush_buffer()

    # Ensure all target sections exist
    for sec in TARGET_SECTIONS:
        store.setdefault(sec, [])

    return store, warnings


def add_main_heading(doc: Document, text: str):
    p = doc.add_paragraph()
    r = p.add_run(text)
    r.bold = True
    r.font.name = FONT_NAME
    r.font.size = Pt(MAIN_HEADING_SIZE)
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT


def add_sub_heading(doc: Document, text: str):
    p = doc.add_paragraph()
    r = p.add_run(text)
    r.bold = True
    r.font.name = FONT_NAME
    r.font.size = Pt(SUB_HEADING_SIZE)
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT


def add_paragraph(doc: Document, text: str):
    p = doc.add_paragraph(text)
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    for run in p.runs:
        run.font.name = FONT_NAME
        run.font.size = Pt(CONTENT_SIZE)


def build_doc(store: Dict[str, List[Tuple[str, str]]], out_path: str):
    doc = Document()

    # Page layout: slightly larger margins for readability
    sections = doc.sections
    for s in sections:
        s.top_margin = Inches(1.0)
        s.bottom_margin = Inches(1.0)
        s.left_margin = Inches(1.0)
        s.right_margin = Inches(1.0)

    # Compose by college order
    for sec in TARGET_SECTIONS:
        add_main_heading(doc, sec)
        items = store.get(sec) or []
        if not items:
            add_paragraph(doc, "[To be provided]")
            doc.add_paragraph("")
            continue
        # group by subheading
        for sub, text in items:
            if sub:
                add_sub_heading(doc, sub)
            # objectives normalization
            if sec == "Objectives":
                bullets = [x.strip() for x in re.split(r"[\.;]\s+|\n+", text) if x.strip()]
                for b in bullets:
                    t = b
                    if not t.lower().startswith("to "):
                        t = "To " + t.lstrip("-• ")
                    add_paragraph(doc, t)
            else:
                add_paragraph(doc, text)
            doc.add_paragraph("")

    doc.save(out_path)


def main():
    lines = read_txt(SRC_TXT)
    store, warnings = parse_sections(lines)
    build_doc(store, OUT_DOCX)
    print(f"Created: {OUT_DOCX}")
    if warnings:
        print("Warnings:\n - " + "\n - ".join(warnings))


if __name__ == "__main__":
    main()
