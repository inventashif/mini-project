# Security Patch Monitoring & Reporting Tool

A Python tool to monitor security patches, verify vulnerabilities, generate PDF reports, and send them via Gmail. Includes a web dashboard and REST API.

## Features
- Scrapes MITRE CVE, NVD, and vendor advisories for vulnerabilities/patches
- AI verification of patch applicability
- PDF report generation
- Gmail API integration for sending reports
- Continuous monitoring (scheduler)
- SQLite history tracking
- Flask web dashboard + REST API

## Setup
1. Python 3.11+
2. Create a virtual environment:
   ```bash
   python3.11 -m venv venv
   source venv/bin/activate
   ```
3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
4. Configure Gmail API credentials (see Google docs)

## Usage
- CLI: `python main.py`
- Web: `python dashboard.py`

## Folder Structure
- scraper.py
- verifier.py
- report.py
- mailer.py
- database.py
- dashboard.py
- main.py
