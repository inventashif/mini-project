# report.py
"""
Generates PDF report with vulnerability and patch details.
"""
def generate_pdf_report(scan_results: list, software_name: str, version: str, output_path: str):
    """
    Generate a structured and detailed PDF report with vulnerability details and AI verification.
    If scan_results is empty, create a dummy PDF.
    """
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from reportlab.lib import colors
    import datetime

    doc = SimpleDocTemplate(output_path, pagesize=letter)
    styles = getSampleStyleSheet()
    elements = []
    
    # Title
    title_style = styles['Heading1']
    title_style.alignment = 1  # Center
    elements.append(Paragraph(f"Security Patch Report", title_style))
    elements.append(Spacer(1, 20))
    
    # Report metadata
    elements.append(Paragraph(f"<b>Software:</b> {software_name}", styles['Normal']))
    elements.append(Paragraph(f"<b>Version:</b> {version}", styles['Normal']))
    elements.append(Paragraph(f"<b>Report Date:</b> {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", styles['Normal']))
    elements.append(Spacer(1, 20))
    
    # Summary
    elements.append(Paragraph("<b>Executive Summary</b>", styles['Heading2']))
    if not scan_results:
        elements.append(Paragraph("No vulnerabilities or patches were found for this software and version.", styles['Normal']))
    else:
        elements.append(Paragraph(f"Found <b>{len(scan_results)}</b> potential security issues for {software_name} {version}.", styles['Normal']))
        # Count by severity
        severity_counts = {}
        for item in scan_results:
            severity = item.get('severity', 'Unknown')
            severity_counts[severity] = severity_counts.get(severity, 0) + 1
        elements.append(Paragraph(f"Severity breakdown: {', '.join([f'{k}: {v}' for k, v in severity_counts.items()])}", styles['Normal']))
        elements.append(Spacer(1, 10))
    
    # Detailed findings
    if scan_results:
        elements.append(Paragraph("<b>Detailed Findings</b>", styles['Heading2']))
        elements.append(Spacer(1, 10))
        
        for i, result in enumerate(scan_results):
            elements.append(Paragraph(f"<b>Finding #{i+1}: {result.get('cve_id', 'Advisory')}</b>", styles['Heading3']))
            sev = result.get('severity') or 'Unknown'
            patch_link = result.get('patch_link') or 'Not available'
            desc = result.get('description') or 'No description available'
            cve_desc = result.get('cve_description') or ''
            ai_desc = result.get('ai_description') or ''
            elements.append(Paragraph(f"<b>Severity:</b> {sev}", styles['Normal']))
            elements.append(Paragraph(f"<b>Patch Link:</b> {patch_link}", styles['Normal']))
            elements.append(Paragraph("<b>Description:</b>", styles['Normal']))
            elements.append(Paragraph(f"{desc}", styles['Normal']))
            # If both are present, show them explicitly
            if cve_desc and ai_desc and cve_desc.strip() != ai_desc.strip():
                elements.append(Paragraph("<b>CVE Description:</b>", styles['Normal']))
                elements.append(Paragraph(f"{cve_desc}", styles['Normal']))
                elements.append(Paragraph("<b>AI Description:</b>", styles['Normal']))
                elements.append(Paragraph(f"{ai_desc}", styles['Normal']))
            
            # AI Analysis section
            elements.append(Paragraph("<b>AI Verification:</b>", styles['Normal']))
            ai_status = (result.get('ai_status') or 'unknown').upper()
            elements.append(Paragraph(f"<b>Affected:</b> {ai_status}", styles['Normal']))
            analysis = result.get('explanation') or 'No analysis available'
            rec = result.get('recommendation') or 'No recommendation available'
            elements.append(Paragraph(f"<b>Analysis:</b> {analysis}", styles['Normal']))
            elements.append(Paragraph(f"<b>Recommendation:</b> {rec}", styles['Normal']))
            
            elements.append(Spacer(1, 15))
    
    # Recommendations
    elements.append(Paragraph("<b>Recommendations</b>", styles['Heading2']))
    if not scan_results:
        elements.append(Paragraph("No action required at this time.", styles['Normal']))
    else:
        elements.append(Paragraph("Based on the findings above, consider the following actions:", styles['Normal']))
        recommendations = set()
        for result in scan_results:
            if result.get('recommendation'):
                recommendations.add(result.get('recommendation'))
        
        if recommendations:
            for i, rec in enumerate(recommendations):
                elements.append(Paragraph(f"{i+1}. {rec}", styles['Normal']))
        else:
            elements.append(Paragraph("1. Review and patch the vulnerabilities found.", styles['Normal']))
            elements.append(Paragraph("2. Consider upgrading to a newer version if available.", styles['Normal']))
    
    # Build and save the PDF
    doc.build(elements)
