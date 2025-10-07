from pptx import Presentation
from pptx.util import Inches, Pt
from datetime import datetime
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN

def create_presentation():
    prs = Presentation()
    
    # Set slide dimensions (16:9 widescreen)
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    
    # Title Slide
    slide_layout = prs.slide_layouts[5]  # Blank layout
    slide = prs.slides.add_slide(slide_layout)
    
    # Add title
    left = Inches(1)
    top = Inches(1)
    width = Inches(11.333)
    height = Inches(1.5)
    title = slide.shapes.add_textbox(left, top, width, height).text_frame
    title.text = "Automated Subdomain Discovery & Technology Detection"
    title.paragraphs[0].font.size = Pt(44)
    title.paragraphs[0].font.bold = True
    title.paragraphs[0].font.color.rgb = RGBColor(59, 126, 161)  # Dark blue
    
    # Add subtitle
    subtitle = slide.shapes.add_textbox(left, top + Inches(2), width, height).text_frame
    subtitle.text = "A Comprehensive Security Solution"
    subtitle.paragraphs[0].font.size = Pt(32)
    
    # Add author and date
    author = slide.shapes.add_textbox(left, top + Inches(4), width, height).text_frame
    author.text = f"{datetime.now().strftime('%B %Y')}"
    author.paragraphs[0].font.size = Pt(20)
    author.paragraphs[0].font.italic = True
    
    # Add a rectangle for decoration
    line = slide.shapes.add_shape(
        1,  # MSO_SHAPE.RECTANGLE
        left, top + Inches(3.5), 
        width, Inches(0.2)
    )
    line.fill.solid()
    line.fill.fore_color.rgb = RGBColor(59, 126, 161)
    line.line.fill.background()

    def add_slide(title_text, content_list, layout=1):
        """Helper function to add a new slide with consistent styling"""
        slide = prs.slides.add_slide(prs.slide_layouts[5])  # Blank layout
        
        # Add title
        title = slide.shapes.add_textbox(left, top, width, height).text_frame
        title.text = title_text
        title.paragraphs[0].font.size = Pt(36)
        title.paragraphs[0].font.bold = True
        title.paragraphs[0].font.color.rgb = RGBColor(59, 126, 161)
        
        # Add content
        content = slide.shapes.add_textbox(
            left, 
            top + Inches(1.2), 
            width, 
            height * 3
        ).text_frame
        
        for item in content_list:
            p = content.add_paragraph()
            p.text = f"• {item}"
            p.font.size = Pt(24)
            p.space_after = Pt(12)
            p.level = 0
            
        # Add page number
        txBox = slide.shapes.add_textbox(
            prs.slide_width - Inches(1.5), 
            prs.slide_height - Inches(0.5), 
            Inches(1), 
            Inches(0.5)
        )
        tf = txBox.text_frame
        tf.text = str(len(prs.slides))
        tf.paragraphs[0].font.size = Pt(12)
        tf.paragraphs[0].alignment = PP_ALIGN.RIGHT
    
    # Table of Contents
    add_slide("Table of Contents", [
        "Introduction",
        "Problem Statement",
        "Objectives",
        "System Architecture",
        "Technologies Used",
        "Key Features",
        "Methodology",
        "Benefits",
        "Conclusion"
    ])
    
    # Introduction
    add_slide("Introduction", [
        "Web security starts with complete visibility",
        "Organizations need to track their digital assets",
        "Automated solution for subdomain discovery and technology detection",
        "Provides comprehensive security insights"
    ])
    
    # Problem Statement
    add_slide("Problem Statement", [
        "Growing attack surface due to cloud adoption",
        "Shadow IT creates unknown security risks",
        "Manual processes are time-consuming and error-prone",
        "Lack of real-time monitoring capabilities",
        "Difficulty in tracking technology stack changes"
    ])
    
    # Objectives
    add_slide("Objectives", [
        "Automate subdomain discovery process",
        "Identify and catalog technologies in use",
        "Detect potential vulnerabilities",
        "Provide centralized visibility",
        "Enable proactive security measures"
    ])
    
    # System Architecture
    add_slide("System Architecture", [
        "Web Interface: Flask-based dashboard",
        "Backend Services: Python with multi-threading",
        "Database: SQLite for data storage",
        "Scanning Engine: Subdomain enumeration & tech detection",
        "Reporting Module: PDF/HTML reports",
        "Notification System: Email alerts"
    ])
    
    # Technologies Used
    add_slide("Technologies Used", [
        "Backend: Python 3.x, Flask framework",
        "Frontend: HTML5, CSS3, JavaScript, Bootstrap 5",
        "Database: SQLite with SQLAlchemy ORM",
        "Security Tools: Nmap, HTTPX, Wappalyzer",
        "APIs: crt.sh, SecurityTrails",
        "Libraries: python-nmap, requests, beautifulsoup4"
    ])
    
    # Key Features
    add_slide("Key Features", [
        "Automated subdomain discovery",
        "Technology stack fingerprinting",
        "Vulnerability scanning integration",
        "Interactive web dashboard",
        "Scheduled scanning",
        "Detailed reporting"
    ])
    
    # Methodology
    add_slide("Methodology", [
        "1. Subdomain Enumeration",
        "   - Certificate transparency logs",
        "   - DNS enumeration",
        "   - Web crawling",
        "2. Technology Detection",
        "   - HTTP header analysis",
        "   - Web framework fingerprinting",
        "   - Service detection",
        "3. Data Analysis & Reporting"
    ])
    
    # Benefits
    add_slide("Benefits", [
        "Improved Security Posture",
        "   - Complete asset visibility",
        "   - Early threat detection",
        "Operational Efficiency",
        "   - Automated workflows",
        "   - Centralized management",
        "Compliance",
        "   - Asset tracking",
        "   - Audit trails"
    ])
    
    # Implementation Approach
    add_slide("Implementation Approach", [
        "1. Requirements Analysis",
        "2. System Design & Architecture",
        "3. Core Development",
        "4. Integration & Testing",
        "5. Deployment & Documentation",
        "6. Maintenance & Updates"
    ])
    
    # Demo Slide
    demo_slide = prs.slides.add_slide(prs.slide_layouts[5])
    title = demo_slide.shapes.add_textbox(left, top, width, height).text_frame
    title.text = "Live Demonstration"
    title.paragraphs[0].font.size = Pt(36)
    title.paragraphs[0].font.bold = True
    title.paragraphs[0].font.color.rgb = RGBColor(59, 126, 161)
    
    # Add demo slide content
    demo_content = demo_slide.shapes.add_textbox(
        left, 
        top + Inches(1.5), 
        width, 
        height * 3
    ).text_frame
    
    demo_text = [
        "Live Demo of the Application",
        "",
        "1. Subdomain Discovery",
        "2. Technology Detection",
        "3. Results Analysis",
        "4. Reporting"
    ]
    
    for item in demo_text:
        p = demo_content.add_paragraph()
        p.text = item
        p.font.size = Pt(24) if item.startswith("Live Demo") else Pt(20)
        p.space_after = Pt(8)
        if item.startswith("Live Demo"):
            p.font.bold = True
            p.font.color.rgb = RGBColor(59, 126, 161)
    
    # Future Enhancements
    add_slide("Future Enhancements", [
        "Cloud integration (AWS, Azure, GCP)",
        "API for automation and integration",
        "Advanced threat intelligence feeds",
        "Mobile application for monitoring",
        "Enhanced visualization dashboards",
        "Machine learning for anomaly detection"
    ])
    
    # Conclusion
    slide = prs.slides.add_slide(prs.slide_layouts[5])
    title = slide.shapes.add_textbox(left, top, width, height).text_frame
    title.text = "Conclusion"
    title.paragraphs[0].font.size = Pt(36)
    title.paragraphs[0].font.bold = True
    title.paragraphs[0].font.color.rgb = RGBColor(59, 126, 161)
    
    # Add conclusion content
    content = slide.shapes.add_textbox(
        left, 
        top + Inches(1.2), 
        width, 
        height * 3
    ).text_frame
    
    conclusion = [
        "Comprehensive solution for subdomain and technology detection",
        "Significantly improves security posture",
        "Reduces manual effort and human error",
        "Scalable architecture for growing needs",
        "Open for future enhancements and integrations"
    ]
    
    for item in conclusion:
        p = content.add_paragraph()
        p.text = f"• {item}"
        p.font.size = Pt(24)
        p.space_after = Pt(12)
    
    # Thank You Slide
    slide = prs.slides.add_slide(prs.slide_layouts[5])
    title = slide.shapes.add_textbox(left, top + 2, width, height).text_frame
    title.text = "Thank You!"
    title.paragraphs[0].font.size = Pt(48)
    title.paragraphs[0].font.bold = True
    title.paragraphs[0].font.color.rgb = RGBColor(59, 126, 161)
    
    # Add Q&A text
    qa = slide.shapes.add_textbox(left, top + 3.5, width, height).text_frame
    qa.text = "Questions & Answers"
    qa.paragraphs[0].font.size = Pt(32)
    qa.paragraphs[0].font.italic = True
    qa.paragraphs[0].font.color.rgb = RGBColor(100, 100, 100)
    
    # Save the presentation
    prs.save('Subdomain_Discovery_Presentation.pptx')
    
    content = slide.shapes.add_textbox(
        left, 
        top + Inches(1.5), 
        width, 
        height * 3
    ).text_frame
    
    conclusion_points = [
        "Successfully implemented automated security monitoring",
        "Demonstrated effectiveness in vulnerability detection",
        "Scalable and maintainable solution",
        "Significant improvement over manual processes",
        "Ready for deployment in enterprise environments"
    ]
    
    for point in conclusion_points:
        p = content.add_paragraph()
        p.text = f"• {point}"
        p.font.size = Pt(24)
        p.space_after = Pt(12)
    
    # Thank You slide
    slide = prs.slides.add_slide(prs.slide_layouts[5])
    title = slide.shapes.add_textbox(left, top + 2, width, height).text_frame
    title.text = "Thank You!"
    title.paragraphs[0].font.size = Pt(48)
    title.paragraphs[0].font.bold = True
    title.paragraphs[0].font.color.rgb = RGBColor(59, 126, 161)
    
    subtitle = slide.shapes.add_textbox(left, top + 3.5, width, height).text_frame
    subtitle.text = "Questions?"
    subtitle.paragraphs[0].font.size = Pt(36)
    
    contact = slide.shapes.add_textbox(left, top + 5, width, height).text_frame
    contact.text = "Contact: your.email@example.com"
    contact.paragraphs[0].font.size = Pt(20)
    contact.paragraphs[0].font.italic = True
    
    # Save the presentation
    prs.save('Security_Patch_Monitoring_Project.pptx')
    print("Presentation created successfully: Security_Patch_Monitoring_Project.pptx")

if __name__ == "__main__":
    create_presentation()
