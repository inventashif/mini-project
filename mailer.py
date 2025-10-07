# mailer.py
"""
Sends PDF report via Gmail SMTP.
"""
import smtplib
import os
from typing import Optional
from email.mime.multipart import MIMEMultipart
from email.mime.base import MIMEBase
from email.mime.text import MIMEText
from email import encoders

def send_report_via_gmail(
    pdf_path: str,
    recipient_email: str,
    sender_email: Optional[str] = None,
    sender_password: Optional[str] = None,
    subject: Optional[str] = None,
    body: Optional[str] = None,
):
    """
    Send PDF report via Gmail SMTP.
    sender_email and sender_password must be provided.
    """
    if not sender_email or not sender_password:
        raise ValueError("Sender email and password required for SMTP.")

    msg = MIMEMultipart()
    msg['From'] = sender_email
    msg['To'] = recipient_email
    msg['Subject'] = subject or 'Security Patch Report'
    body_text = body or 'Please find the attached security patch report.'
    msg.attach(MIMEText(body_text, 'plain'))

    # Attach PDF
    with open(pdf_path, 'rb') as f:
        part = MIMEBase('application', 'octet-stream')
        part.set_payload(f.read())
        encoders.encode_base64(part)
        filename = os.path.basename(pdf_path) or 'report.pdf'
        part.add_header('Content-Disposition', f'attachment; filename="{filename}"')
        msg.attach(part)

    try:
        server = smtplib.SMTP('smtp.gmail.com', 587, timeout=30)
        server.ehlo()
        server.starttls()
        server.ehlo()
        server.login(sender_email, sender_password)
        server.sendmail(sender_email, [recipient_email], msg.as_string())
        server.quit()
        return True
    except Exception as e:
        print(f"Error sending email: {e}")
        return False

def send_email_via_gmail(recipient_email: str, subject: str, body_text: str, sender_email: str, sender_password: str) -> bool:
    """
    Send a plain-text email via Gmail SMTP without attachments.
    """
    if not sender_email or not sender_password:
        raise ValueError("Sender email and password required for SMTP.")

    msg = MIMEMultipart()
    msg['From'] = sender_email
    msg['To'] = recipient_email
    msg['Subject'] = subject
    msg.attach(MIMEText(body_text, 'plain'))

    try:
        server = smtplib.SMTP('smtp.gmail.com', 587, timeout=30)
        server.ehlo()
        server.starttls()
        server.ehlo()
        server.login(sender_email, sender_password)
        server.sendmail(sender_email, [recipient_email], msg.as_string())
        server.quit()
        return True
    except Exception as e:
        print(f"Error sending email: {e}")
        return False
