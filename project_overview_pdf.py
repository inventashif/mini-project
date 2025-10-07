# project_overview_pdf.py
# Generates a high-quality, graphics-rich PDF overview of the Security Patch Monitor project.

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak
from reportlab.pdfgen import canvas
from reportlab.lib.units import cm
from reportlab.graphics.shapes import Drawing, Rect, String, Line, Polygon
from reportlab.graphics import renderPDF

TITLE = "Security Patch Monitor — Project Overview"
OUTPUT_PDF = "Security_Patch_Monitor_Overview.pdf"


def draw_header(c: canvas.Canvas, title: str):
    width, height = A4
    # Gradient-like header (simulate with two rectangles)
    c.setFillColor(colors.HexColor('#0d6efd'))
    c.rect(0, height - 3*cm, width, 3*cm, stroke=0, fill=1)
    c.setFillColor(colors.HexColor('#6610f2'))
    c.rect(width*0.6, height - 3*cm, width*0.4, 3*cm, stroke=0, fill=1)
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 20)
    c.drawString(2*cm, height - 1.6*cm, title)


def on_first_page(c: canvas.Canvas, doc):
    draw_header(c, TITLE)
    # footer
    width, _ = A4
    c.setFillColor(colors.grey)
    c.setFont("Helvetica", 9)
    c.drawRightString(width - 1.5*cm, 1.2*cm, "Security Patch Monitor • Overview")


def on_later_pages(c: canvas.Canvas, doc):
    draw_header(c, TITLE)
    width, _ = A4
    c.setFillColor(colors.grey)
    c.setFont("Helvetica", 9)
    c.drawRightString(width - 1.5*cm, 1.2*cm, f"Page {doc.page}")


def make_flowchart() -> Drawing:
    """Create a schematic flowchart drawing of the system."""
    d = Drawing(500, 420)

    # Colors
    bg = colors.whitesmoke
    primary = colors.HexColor('#0d6efd')
    secondary = colors.HexColor('#6610f2')
    accent = colors.HexColor('#20c997')
    dark = colors.HexColor('#212529')

    # Boxes positions (x, y, w, h)
    boxes = {
        'user': (20, 340, 160, 50, 'User/UI (Flask + Templates)')
    }

    boxes['dash'] = (20, 260, 200, 60, 'dashboard._run_scan_workflow()')
    boxes['scraper'] = (260, 300, 220, 50, 'scraper.scrape_vulnerabilities()')
    boxes['verifier'] = (260, 230, 220, 50, 'verifier.verify_patch_with_ai()\n(Gemini JSON + heuristics)')
    boxes['report'] = (20, 170, 200, 50, 'report.generate_pdf_report()')
    boxes['email'] = (260, 170, 220, 50, 'mailer.send_report_via_gmail()')
    boxes['db'] = (20, 90, 200, 50, 'database.save_scan_result()\n+ notifications')
    boxes['sched'] = (260, 90, 220, 50, 'APScheduler group-mode scans')

    # Draw boxes
    for key, (x, y, w, h, label) in boxes.items():
        color = primary if key in ('user','dash') else (secondary if key in ('scraper','verifier') else (accent if key in ('report','email') else dark))
        d.add(Rect(x, y, w, h, fillColor=color, strokeColor=color, strokeWidth=0))
        d.add(Rect(x, y, w, h, fillColor=None, strokeColor=colors.white, strokeWidth=2))
        d.add(String(x + 8, y + h/2 - 6, label, fontName='Helvetica', fontSize=10, fillColor=colors.white))

    # Arrows (Lines with triangles)
    def arrow(x1, y1, x2, y2):
        d.add(Line(x1, y1, x2, y2, strokeColor=colors.black, strokeWidth=1.5))
        # arrow head
        angle_dx = x2 - x1
        angle_dy = y2 - y1
        # simple right-facing default arrow; adjust ends roughly
        head = Polygon(points=[x2, y2, x2 - 8, y2 + 4, x2 - 8, y2 - 4], fillColor=colors.black, strokeColor=colors.black)
        d.add(head)

    # Connections
    ux, uy, uw, uh, _ = boxes['user']
    dx, dy, dw, dh, _ = boxes['dash']
    sx, sy, sw, sh, _ = boxes['scraper']
    vx, vy, vw, vh, _ = boxes['verifier']
    rx, ry, rw, rh, _ = boxes['report']
    ex, ey, ew, eh, _ = boxes['email']
    bx, by, bw, bh, _ = boxes['db']
    cx, cy, cw, ch, _ = boxes['sched']

    arrow(ux + uw/2, uy, ux + uw/2, dy + dh)  # user -> dashboard
    arrow(dx + dw, dy + dh - 5, sx, sy + sh - 5)  # dash -> scraper
    arrow(dx + dw, dy + 10, vx, vy + vh - 10)     # dash -> verifier
    arrow(dx + dw/2, dy, dx + dw/2, ry + rh)      # dash -> report
    arrow(dx + dw/2, dy, ex + ew/2, ey + eh)      # dash -> email
    arrow(dx + dw/2, dy, bx + bw/2, by + bh)      # dash -> db
    arrow(cx + cw/2, cy + ch, dx + dw/2, dy + dh) # scheduler -> dashboard

    return d


def build_pdf(path: str = OUTPUT_PDF):
    doc = SimpleDocTemplate(path, pagesize=A4, leftMargin=2*cm, rightMargin=2*cm, topMargin=4*cm, bottomMargin=2*cm)
    styles = getSampleStyleSheet()

    h1 = ParagraphStyle(name='H1', parent=styles['Heading1'], textColor=colors.HexColor('#0d6efd'))
    h2 = ParagraphStyle(name='H2', parent=styles['Heading2'], textColor=colors.HexColor('#6610f2'))
    p = styles['BodyText']
    p.textColor = colors.HexColor('#212529')

    story = []

    story.append(Spacer(1, 0.5*cm))
    story.append(Paragraph("Project Description", h1))
    story.append(Paragraph(
        "Security Patch Monitor is a Flask-based app that scans software versions for known CVEs, "
        "verifies impact with AI (Gemini), generates a PDF report, and optionally emails it. "
        "It supports group inventories (domains → subdomains → technologies), async scans, notifications, and a scheduler.", p))

    story.append(Spacer(1, 0.4*cm))
    story.append(Paragraph("Tech Stack & Tools", h1))
    tech_data = [
        ["Category", "Technologies"],
        ["Web", "Flask, Jinja2"],
        ["DB", "SQLite (via database.py)"],
        ["Scraping", "requests, beautifulsoup4"],
        ["AI Verification", "Google Gemini API (JSON, temp=0, heuristics)"],
        ["Reports", "ReportLab PDF"],
        ["Email", "Gmail SMTP (TLS)"],
        ["Background", "threading, APScheduler"],
        ["Config", ".env via python-dotenv"],
    ]
    tbl = Table(tech_data, colWidths=[4.5*cm, 10*cm])
    tbl.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#0d6efd')),
        ('TEXTCOLOR', (0,0), (-1,0), colors.white),
        ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
        ('FONTSIZE', (0,0), (-1,0), 11),
        ('BACKGROUND', (0,1), (-1,-1), colors.whitesmoke),
        ('TEXTCOLOR', (0,1), (-1,-1), colors.HexColor('#212529')),
        ('INNERGRID', (0,0), (-1,-1), 0.25, colors.lightgrey),
        ('BOX', (0,0), (-1,-1), 0.75, colors.lightgrey),
        ('ALIGN', (0,0), (-1,-1), 'LEFT'),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
    ]))
    story.append(tbl)

    story.append(Spacer(1, 0.6*cm))
    story.append(Paragraph("System Workflow (Overview)", h1))
    story.append(Paragraph(
        "1) Scrape CVEs (NVD/MITRE/Advisories) → 2) Verify impact with Gemini (JSON, temp=0, with deterministic "
        "heuristics) → 3) Filter affected → 4) Generate PDF → 5) Email (optional) → 6) Persist to DB + Notifications.", p))

    story.append(Spacer(1, 0.4*cm))
    story.append(Paragraph("Flowchart", h2))
    drawing = make_flowchart()
    story.append(drawing)

    story.append(PageBreak())

    story.append(Paragraph("Key Endpoints & Features", h1))
    bullets = [
        "Home + Quick Scan: /, /scan (sync), /scan_async (async) with /scan_status polling.",
        "Groups & Inventory: /groups, /group/<id> with auto-discovery and per-tech async verification.",
        "History & Reports: /history (grouped), /scan_details?id=, /report?id=.",
        "Notifications: /notifications.",
        "Scheduler: /settings (enable group-mode scans; interval stored in DB).",
        "Email policy: send on affected; opt-in to always send via EMAIL_SEND_ON_NO_AFFECTED=1.",
    ]
    for b in bullets:
        story.append(Paragraph(f"• {b}", p))
    story.append(Spacer(1, 0.4*cm))

    story.append(Paragraph("Environment Variables", h1))
    env_tbl = Table([
        ["MAIL_SENDER", "Gmail sender address"],
        ["MAIL_APP_PASSWORD", "Gmail App Password (spaces tolerated)"],
        ["EMAIL_SEND_ON_NO_AFFECTED", "1 to send email even if no affected results"],
        ["GEMINI_API_KEY", "API key for Gemini"],
        ["GEMINI_API_URL", "(optional) override model endpoint"],
        ["SCHEDULER_ENABLED", "1 to enable APScheduler on app start"],
        ["DEV", "1 enables template auto-reload"],
    ], colWidths=[6*cm, 8.5*cm])
    env_tbl.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.whitesmoke),
        ('BOX', (0,0), (-1,-1), 0.75, colors.lightgrey),
        ('INNERGRID', (0,0), (-1,-1), 0.25, colors.lightgrey),
        ('TEXTCOLOR', (0,0), (-1,-1), colors.HexColor('#212529')),
    ]))
    story.append(env_tbl)

    story.append(Spacer(1, 0.6*cm))
    story.append(Paragraph("Limitations & Next Steps", h1))
    for b in [
        "Scraper could be improved via CPE matching to reduce unrelated CVEs.",
        "Add more deterministic overrides for your key tech stacks.",
        "Enhance UI filters/export; consider auth if multi-user.",
    ]:
        story.append(Paragraph(f"• {b}", p))

    doc.build(story, onFirstPage=on_first_page, onLaterPages=on_later_pages)
    print(f"[OK] Wrote {path}")


if __name__ == "__main__":
    build_pdf()
