import os
import re
from typing import Dict, List, Tuple, Optional

try:
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Pt
except Exception:
    raise SystemExit("python-docx is required. Please install with: pip install python-docx")

SRC_DOCX = os.path.abspath("Mini project synopsis.docx")
OUT_DOCX = os.path.abspath("Mini Project Synopsis (Arranged).docx")

# Target section order per provided college format
TARGET_SECTIONS = [
    "Title",  # optional, rendered as big centered title page heading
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

# Map alternative headings in the source to the canonical TARGET_SECTIONS keys
HEADING_SYNONYMS: List[Tuple[str, str]] = [
    (r"^title$", "Title"),
    (r"^(introduction|overview)$", "Introduction"),
    (r"^(motivation|rationale)$", "Motivation"),
    (r"^(problem\s*statement|problem)$", "Problem Statement"),
    (r"^(objective|objectives)$", "Objectives"),
    (r"^(literature\s*(review|survey)|related\s*work|background)$", "Literature review"),
    (r"^(tools?\s*(and|&)\s*technolog(ies|y)|software\s*and\s*hardware|requirements)$", "Tools and Technology"),
    (r"^(methodology|approach|design)$", "Methodology"),
    (r"^(applications?|use\s*cases|beneficiaries)$", "Applications"),
    (r"^(conclusion(\/)?\s*expected\s*outcomes?|expected\s*outcomes?)$", "Conclusion/ Expected Outcome"),
    (r"^(references|bibliography)$", "References"),
]

HEADING_RE = re.compile(r"^\s*([A-Za-z][\w &/()-]{0,120})\s*$")


def normalize_heading(text: str) -> str:
    t = (text or "").strip()
    m = HEADING_RE.match(t)
    if not m:
        return ""
    candidate = m.group(1).strip().lower()
    for pattern, canon in HEADING_SYNONYMS:
        if re.match(pattern, candidate, flags=re.IGNORECASE):
            return canon
    return ""


def parse_source(doc_path: str) -> Tuple[Dict[str, List[str]], str]:
    """Parse the source DOCX into sections. Return (sections, inferred_title)."""
    doc = Document(doc_path)
    sections: Dict[str, List[str]] = {}
    current_key: Optional[str] = None
    inferred_title = ""

    # Gather plain paragraphs and simple heading detection
    for p in doc.paragraphs:
        text = (p.text or "").strip()
        if not text:
            continue
        # Try to identify headings by synonyms or if the paragraph is bold and short
        key = normalize_heading(text)
        if not key:
            # Heuristic: treat a short bold paragraph as heading
            try:
                if len(text) <= 60 and any(r.bold for r in p.runs if r.text.strip()):
                    key = normalize_heading(text.split(":")[0]) or normalize_heading(text.split("-")[0])
            except Exception:
                pass
        if key:
            current_key = key
            if current_key not in sections:
                sections[current_key] = []
            continue
        # Not a heading: append to current section or buffer initial title
        if current_key:
            sections.setdefault(current_key, []).append(text)
        else:
            # Use the first non-empty paragraph as a possible project title if no explicit Title section later
            if not inferred_title and 4 <= len(text) <= 120:
                inferred_title = text
    return sections, inferred_title


def add_heading(doc: Document, text: str):
    h = doc.add_paragraph()
    run = h.add_run(text)
    run.bold = True
    run.font.name = 'Times New Roman'
    run.font.size = Pt(16)  # Main heading 16 pt
    h.alignment = WD_ALIGN_PARAGRAPH.LEFT


def add_para(doc: Document, text: str):
    p = doc.add_paragraph(text)
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    for r in p.runs:
        r.font.name = 'Times New Roman'
        r.font.size = Pt(12)  # Content 12 pt
    p_format = p.paragraph_format
    p_format.space_after = Pt(6)


def build_output(sections: Dict[str, List[str]], inferred_title: str, out_path: str):
    doc = Document()

    title_text = sections.get("Title", [inferred_title])[0] if (sections.get("Title") or inferred_title) else "Mini Project Synopsis"

    # Title block centered
    title = doc.add_paragraph()
    title_run = title.add_run(title_text)
    title_run.bold = True
    title_run.font.name = 'Times New Roman'
    title_run.font.size = Pt(16)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER

    doc.add_paragraph("")

    # Compose each target section in order
    for key in TARGET_SECTIONS:
        if key == "Title":
            # Already displayed as big title; optionally place the title as plain under section too if content existed
            continue
        add_heading(doc, key)
        content = sections.get(key) or []
        if not content:
            # Insert a gentle placeholder to complete the format
            add_para(doc, "[To be provided]")
        else:
            # For Objectives, ensure each item starts with 'To' as per guidelines if user provided bullet-like lines
            if key == 'Objectives':
                norm_lines = []
                for line in content:
                    lt = line.strip()
                    if lt and not lt.lower().startswith('to '):
                        lt = 'To ' + lt.lstrip('-• ').strip()
                    norm_lines.append(lt)
                content = norm_lines
            for line in content:
                add_para(doc, line)
        doc.add_paragraph("")

    # Save
    doc.save(out_path)


def main():
    if not os.path.exists(SRC_DOCX):
        raise SystemExit(f"Source file not found: {SRC_DOCX}")
    sections, inferred_title = parse_source(SRC_DOCX)
    build_output(sections, inferred_title, OUT_DOCX)
    print(f"Arranged synopsis saved to: {OUT_DOCX}")


if __name__ == "__main__":
    main()
