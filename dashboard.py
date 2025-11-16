# dashboard.py
"""
Flask web dashboard and REST API.
"""
from flask import Flask, render_template, request, send_file, jsonify, redirect, url_for, flash, session, send_from_directory
import threading
import subprocess
import json
import re
import time
import database
import os
from dotenv import load_dotenv
from apscheduler.schedulers.background import BackgroundScheduler
import datetime
import secrets
import requests
import base64
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
from typing import Optional, List
from werkzeug.utils import secure_filename
from PIL import Image, ImageFilter, ImageOps

app = Flask(__name__)
app.secret_key = os.getenv('FLASK_SECRET', 'dev-secret')
database.init_db()
load_dotenv()
# Sequential multi-key policy for Gemini (avoid spamming): try up to 3 keys in order
_AI_KEYS = [
    (os.getenv('GEMINI_API_KEY1') or '').strip(),
    (os.getenv('GEMINI_API_KEY2') or '').strip(),
    (os.getenv('GEMINI_API_KEY3') or '').strip(),
]
# Backward compatibility: fall back to legacy single key if new ones are absent
if not any(_AI_KEYS):
    legacy_key = (os.getenv('GEMINI_API_KEY') or '').strip()
    if legacy_key:
        _AI_KEYS[0] = legacy_key
# Sticky index for the last successful key
_AI_STICKY_IDX = None
# Session lifetime for "remember me" (defaults to 30 days)
try:
    days = int(os.getenv('SESSION_LIFETIME_DAYS', '30') or '30')
except Exception:
    days = 30
app.permanent_session_lifetime = datetime.timedelta(days=days)
JOBS = {}
# Global scheduler instance (initialized in __main__)
scheduler: Optional[BackgroundScheduler] = None

# Enable template auto-reload in dev mode
DEV_MODE = os.getenv('DEV', '0') == '1'
if DEV_MODE:
    app.config['TEMPLATES_AUTO_RELOAD'] = True
    # Jinja reload (extra safeguard)
    try:
        app.jinja_env.auto_reload = True
    except Exception:
        pass

# Global context: provide unread notifications count to all templates
@app.context_processor
def inject_unread():
    try:
        user = None
        uid = session.get('user_id')
        if uid:
            try:
                user = database.get_user_by_id(uid)
            except Exception:
                user = None
        return {"unread": database.count_unread_notifications(), "current_user": user}
    except Exception:
        return {"unread": 0, "current_user": None}

# -------- Auth helpers --------
def login_required(fn):
    @wraps(fn)
    def _wrapped(*args, **kwargs):
        if not session.get('user_id'):
            flash('Please sign in to continue.', 'warning')
            return redirect(url_for('login', next=request.path))
        return fn(*args, **kwargs)
    return _wrapped

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = (request.form.get('name') or '').strip()
        email = (request.form.get('email') or '').strip().lower()
        password = request.form.get('password') or ''
        confirm = request.form.get('confirm') or ''
        if not email or not password:
            flash('Email and password are required.', 'warning')
            return render_template('register.html', name=name, email=email)
        if password != confirm:
            flash('Passwords do not match.', 'warning')
            return render_template('register.html', name=name, email=email)
        # Prevent duplicate
        if database.get_user_by_email(email):
            flash('An account with that email already exists.', 'warning')
            return render_template('register.html', name=name, email=email)
        pw_hash = generate_password_hash(password)
        uid = database.create_user(email, name, pw_hash)
        session['user_id'] = uid
        flash('Welcome! Your account has been created.', 'success')
        return redirect(url_for('index'))
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = (request.form.get('email') or '').strip().lower()
        password = request.form.get('password') or ''
        user = database.get_user_by_email(email) if email else None
        if not user or not check_password_hash(user.get('password_hash', ''), password):
            flash('Invalid email or password.', 'danger')
            return render_template('login.html', email=email)
        session['user_id'] = user['id']
        # Remember me
        remember = (request.form.get('remember') == 'on')
        session.permanent = bool(remember)
        flash('Signed in successfully.', 'success')
        # Redirect back to 'next' if present and safe
        nxt = request.form.get('next') or request.args.get('next') or ''
        if nxt and isinstance(nxt, str) and nxt.startswith('/') and not nxt.startswith('//'):
            return redirect(nxt)
        return redirect(url_for('dashboard'))
    return render_template('login.html')

@app.route('/forgot', methods=['GET', 'POST'])
def forgot_password():
    """Request a password reset link."""
    if request.method == 'POST':
        email = (request.form.get('email') or '').strip().lower()
        user = database.get_user_by_email(email) if email else None
        if user:
            # Create token valid for 1 hour
            token = secrets.token_urlsafe(32)
            expires = (datetime.datetime.utcnow() + datetime.timedelta(hours=1)).isoformat()
            try:
                database.create_password_reset_token(user['id'], token, expires)
                reset_url = url_for('reset_password', token=token, _external=True)
                # Send email via Gmail SMTP if configured
                sender_email = os.getenv('MAIL_SENDER')
                sender_password = (os.getenv('MAIL_APP_PASSWORD') or '').replace(' ', '')
                if sender_email and sender_password:
                    try:
                        import mailer
                        subject = 'Password Reset Instructions'
                        body = (
                            'You requested to reset your password.\n\n'
                            f'Click the link below (valid for 1 hour):\n{reset_url}\n\n'
                            'If you did not request this, please ignore this email.'
                        )
                        ok = mailer.send_email_via_gmail(email, subject, body, sender_email, sender_password)
                        if ok:
                            flash('If that email exists, a reset link has been sent.', 'success')
                        else:
                            flash(f'Password reset link: {reset_url}', 'info')
                    except Exception:
                        # Fallback to showing the link if email fails
                        flash(f'Password reset link: {reset_url}', 'info')
                else:
                    # Fallback to showing the link if mailing is not configured
                    flash(f'Password reset link: {reset_url}', 'info')
            except Exception:
                pass
        # Always respond the same to avoid user enumeration
        flash('If that email exists, a reset link has been sent.', 'success')
        return redirect(url_for('login'))
    return render_template('forgot_password.html')

@app.route('/reset/<token>', methods=['GET', 'POST'])
def reset_password(token: str):
    rec = database.get_password_reset_by_token(token)
    if not rec:
        flash('Invalid or expired reset link.', 'danger')
        return redirect(url_for('login'))
    # Check used and expiry
    try:
        if int(rec.get('used') or 0) == 1:
            flash('This reset link has already been used.', 'warning')
            return redirect(url_for('login'))
        expires_at = rec.get('expires_at')
        if expires_at:
            exp = datetime.datetime.fromisoformat(expires_at)
            if datetime.datetime.utcnow() > (exp if exp.tzinfo is None else exp.replace(tzinfo=None)):
                flash('Reset link has expired.', 'danger')
                return redirect(url_for('login'))
    except Exception:
        pass

    if request.method == 'POST':
        pwd = request.form.get('password') or ''
        conf = request.form.get('confirm') or ''
        if not pwd or pwd != conf:
            flash('Passwords do not match.', 'warning')
            return render_template('reset_password.html')
        try:
            ph = generate_password_hash(pwd)
            database.update_user_password(int(rec['user_id']), ph)
            database.mark_password_reset_used(token)
            flash('Your password has been updated. Please sign in.', 'success')
            return redirect(url_for('login'))
        except Exception as e:
            flash(f'Failed to reset password: {e}', 'danger')
            return render_template('reset_password.html')

    return render_template('reset_password.html')

@app.route('/logout')
def logout():
    try:
        session.pop('user_id', None)
    except Exception:
        pass
    flash('You have been signed out.', 'info')
    return redirect(url_for('index'))

def _run_scan_workflow(software: str, version: str, recipient_email: Optional[str] = None, subdomain_tech_id: Optional[int] = None) -> dict:
    """Run the full scan workflow and return a result dict."""
    import scraper, verifier, report, mailer

    # 1. Scrape vulnerabilities
    cve_list = scraper.scrape_vulnerabilities(software, version)

    scan_results = []
    for cve in cve_list:
        # 2. AI verification
        ai_result = verifier.verify_patch_with_ai(cve, software, version)
        scan_result = {
            'software_name': software,
            'version': version,
            'scan_date': datetime.datetime.now().strftime('%Y-%m-%d'),
            'cve_id': cve.get('cve_id', ''),
            # Prefer CVE severity if AI returns unknown/empty
            'severity': (
                ai_result.get('severity') if ai_result.get('severity') and str(ai_result.get('severity')).strip().lower() not in ('unknown', '')
                else cve.get('severity', 'Unknown')
            ),
            'patch_link': cve.get('patch_link', ''),
            # Description fields for PDF: keep base CVE description and optional AI description
            'description': (ai_result.get('description') or cve.get('description', '')),
            'cve_description': cve.get('description', ''),
            # If AI didn't provide a dedicated description, fall back to its explanation for AI description
            'ai_description': (ai_result.get('description') or ai_result.get('explanation', '')),
            # verifier returns 'status' for affected decision; keep fallback to old 'affected'
            'ai_status': (ai_result.get('status') or ai_result.get('affected') or 'unknown'),
            # Pass through AI explanation and recommendation for the PDF
            'explanation': ai_result.get('explanation', ''),
            'recommendation': ai_result.get('recommendation', ''),
        }
        if subdomain_tech_id is not None:
            scan_result['subdomain_tech_id'] = subdomain_tech_id
        scan_results.append(scan_result)

    # 3. Filter affected-only for PDF (keep all in DB/history)
    affected_results = [r for r in scan_results if str(r.get('ai_status', '')).lower() == 'yes']

    # 4. Generate PDF report
    pdf_path = f"{software}_{version}_report.pdf"
    report.generate_pdf_report(affected_results, software, version, pdf_path)

    # 5. Send report via Gmail SMTP (optional)
    sender_email = os.getenv('MAIL_SENDER')
    # Normalize Gmail app password: users often paste with spaces, remove them
    sender_password = (os.getenv('MAIL_APP_PASSWORD') or '').replace(' ', '')
    send_on_none = os.getenv('EMAIL_SEND_ON_NO_AFFECTED', '0') == '1'
    email_sent = False
    if (affected_results or send_on_none) and recipient_email and sender_email and sender_password:
        try:
            # Add subdomain context to email body if applicable
            if affected_results:
                body = f"Please find the attached report for {software} {version}. Affected findings are included."
            else:
                body = f"Scan completed for {software} {version}. No affected findings were detected, but the report is attached for your records."
            if subdomain_tech_id is not None:
                info = database.get_subdomain_by_tech_id(subdomain_tech_id)
                if info:
                    if affected_results:
                        body = f"{info['subdomain']} ({info['domain']}) appears affected. Attached: report for {software} {version}."
                    else:
                        body = f"Scan for {info['subdomain']} ({info['domain']}) found no affected findings. Attached: report for {software} {version}."
            subject = f"Security Patch Report: {software} {version}"
            email_sent = bool(mailer.send_report_via_gmail(pdf_path, recipient_email, sender_email, sender_password, subject=subject, body=body))
        except Exception as e:
            print(f"[MAILER] Failed to send email: {e}")
    else:
        # Provide precise reason without leaking secrets
        reasons = []
        if not affected_results and not send_on_none:
            reasons.append('no affected results (EMAIL_SEND_ON_NO_AFFECTED=0)')
        if not recipient_email:
            reasons.append('recipient missing')
        if not sender_email:
            reasons.append('MAIL_SENDER missing')
        if not sender_password:
            reasons.append('MAIL_APP_PASSWORD missing')
        print('[MAILER] Skipping email: ' + ', '.join(reasons) if reasons else '[MAILER] Skipping email')

    # 6. Save to database (all results)
    for result in scan_results:
        result['report_path'] = pdf_path
        database.save_scan_result(result)

    # 7. Create notifications
    if subdomain_tech_id is not None and affected_results:
        # Per-affected finding notification tied to subdomain
        info = database.get_subdomain_by_tech_id(subdomain_tech_id)
        sub_label = info['subdomain'] if info else ''
        for a in affected_results:
            title = f"New patch found: {a.get('software_name')} {a.get('version')}"
            msg = f"{sub_label} affected by {a.get('cve_id')} (severity: {a.get('severity')})."
            database.create_notification(
                title,
                msg,
                cve_id=a.get('cve_id',''),
                patch_link=a.get('patch_link',''),
                software=a.get('software_name',''),
                version=a.get('version',''),
                subdomain_id=(info['subdomain_id'] if info else None)
            )

    # Always create a summary notification for the scan (standalone or subdomain)
    cves = ', '.join([r.get('cve_id') for r in affected_results if r.get('cve_id')][:5])
    more = ''
    if len(affected_results) > 5:
        more = f" and {len(affected_results)-5} more"
    summary_title = ("Security patches found — secure your app" if affected_results else "Scan completed — no affected findings")
    summary_msg = (
        f"{software} {version}: {len(affected_results)} affected finding(s). "
        + (f"CVEs: {cves}{more}. " if affected_results else "")
        + "Download the report to review details."
    )
    database.create_notification(
        summary_title,
        summary_msg,
        software=software,
        version=version,
        patch_link=f"/report/{pdf_path}"
    )

    return {
        'status': 'scan complete',
        'results': scan_results,
        'affected_results': affected_results,
        'pdf': pdf_path,
        'email_sent': email_sent
    }

@app.route('/')
def index():
    """Landing page: show login panel if not authenticated, otherwise go to dashboard."""
    if session.get('user_id'):
        return redirect(url_for('dashboard'))
    return render_template('login.html')

@app.route('/dashboard')
@login_required
def dashboard():
    # Unread notifications count for navbar badge
    try:
        unread = database.count_unread_notifications()
    except Exception:
        unread = 0
    # Recent notifications (latest 5)
    try:
        recent_notifications = database.list_notifications(include_read=True)[:5]
    except Exception:
        recent_notifications = []
    # Recent scans (grouped) latest 5
    try:
        scans = database.get_grouped_history()[:5]
    except Exception:
        scans = []
    # Scheduler status
    sched_enabled = os.getenv('SCHEDULER_ENABLED', '0') == '1'
    next_run = None
    if scheduler is not None:
        try:
            job = next((j for j in scheduler.get_jobs() if j.id == 'group-scan'), None)
            if job and job.next_run_time:
                next_run = job.next_run_time
        except Exception:
            pass
    return render_template('index.html', unread=unread, recent_notifications=recent_notifications, recent_scans=scans, sched_enabled=sched_enabled, sched_next=next_run)

@app.route('/history')
@login_required
def history():
    groups = database.get_grouped_history()
    return render_template('history.html', groups=groups)

@app.route('/subdomain_scanner')
def subdomain_scanner():
    """Subdomain enumeration and technology detection interface"""
    return render_template('subdomain_scanner.html')

# ========== Image Uploads & AI Variations ==========
# Configure uploads directory
UPLOAD_FOLDER = os.path.abspath(os.getenv('UPLOAD_FOLDER', 'uploads'))
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = int(os.getenv('MAX_UPLOAD_MB', '10')) * 1024 * 1024

ALLOWED_IMAGE_EXTS = {'.png', '.jpg', '.jpeg', '.webp', '.bmp'}

def _allowed_image(filename: str) -> bool:
    fn = (filename or '').lower()
    return any(fn.endswith(ext) for ext in ALLOWED_IMAGE_EXTS)

@app.route('/uploads/<path:filename>')
def serve_upload(filename: str):
    # Only serve from configured upload folder
    try:
        return send_from_directory(app.config['UPLOAD_FOLDER'], filename)
    except Exception as e:
        return jsonify({'error': str(e)}), 404

@app.route('/upload_image', methods=['POST'])
def upload_image():
    try:
        if 'image' not in request.files:
            return jsonify({'error': 'No image file part'}), 400
        f = request.files['image']
        if not f or not f.filename:
            return jsonify({'error': 'No selected file'}), 400
        if not _allowed_image(f.filename):
            return jsonify({'error': 'Unsupported file type'}), 400
        base = os.path.splitext(secure_filename(f.filename))[0]
        ext = os.path.splitext(f.filename)[1].lower()
        fname = f"{base}_{int(time.time()*1000)}{ext}"
        dest = os.path.join(app.config['UPLOAD_FOLDER'], fname)
        f.save(dest)
        url = url_for('serve_upload', filename=fname)
        return jsonify({'filename': fname, 'url': url})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/ai_image_variation', methods=['POST'])
def ai_image_variation():
    """Create an AI-powered variation of an uploaded image.
    Primary: Hugging Face Inference API (image-to-image) with instruct-pix2pix.
    Fallback: Local Pillow stylization if API is not configured or fails.
    """
    try:
        data = request.get_json(silent=True) or {}
        filename = (data.get('filename') or '').strip()
        prompt = (data.get('prompt') or 'Create a high-quality artistic variation of this image').strip()
        if not filename:
            return jsonify({'error': 'filename is required'}), 400
        src_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        if not os.path.exists(src_path):
            return jsonify({'error': 'source image not found'}), 404

        # Try Hugging Face Inference API first
        HF_API_KEY = os.getenv('HUGGINGFACE_API_KEY') or os.getenv('HF_API_KEY') or ''
        HF_MODEL = os.getenv('HF_IMG2IMG_MODEL', 'timbrooks/instruct-pix2pix')
        if HF_API_KEY:
            try:
                # Read and base64-encode source image
                with open(src_path, 'rb') as f:
                    b64_img = base64.b64encode(f.read()).decode('utf-8')
                url_api = f"https://api-inference.huggingface.co/models/{HF_MODEL}"
                headers = {
                    'Authorization': f'Bearer {HF_API_KEY}',
                    'Content-Type': 'application/json'
                }
                payload = {
                    'inputs': prompt,
                    'image': b64_img
                }
                # Some models support extra params; include lightly
                params = {}
                if data.get('guidance_scale') is not None:
                    params['guidance_scale'] = float(data.get('guidance_scale'))
                if params:
                    payload['parameters'] = params

                resp = requests.post(url_api, headers=headers, json=payload, timeout=120)
                ctype = resp.headers.get('content-type','')
                if resp.status_code == 200 and ctype.startswith('image/'):
                    out_name = f"ai_{int(time.time()*1000)}.png"
                    out_path = os.path.join(app.config['UPLOAD_FOLDER'], out_name)
                    with open(out_path, 'wb') as f:
                        f.write(resp.content)
                    url = url_for('serve_upload', filename=out_name)
                    return jsonify({'filename': out_name, 'url': url, 'provider': 'huggingface', 'model': HF_MODEL})
                else:
                    # Try to parse JSON error
                    try:
                        errj = resp.json()
                        err_msg = errj.get('error') or errj
                    except Exception:
                        err_msg = resp.text
                    # Fall through to local fallback
                    print(f"[HF] API returned non-image ({resp.status_code}): {err_msg}")
            except Exception as api_e:
                print(f"[HF] API call failed: {api_e}")

        # Local fallback with Pillow stylization
        with Image.open(src_path) as img:
            img = img.convert('RGB')
            stylized = ImageOps.autocontrast(img)
            stylized = stylized.filter(ImageFilter.EDGE_ENHANCE_MORE)
            stylized = ImageOps.colorize(ImageOps.grayscale(stylized), black="#0b0f14", white="#9ad0ff")
            stylized = Image.blend(img, stylized, alpha=0.35)
            out_name = f"ai_{int(time.time()*1000)}.jpg"
            out_path = os.path.join(app.config['UPLOAD_FOLDER'], out_name)
            stylized.save(out_path, format='JPEG', quality=92)
        url = url_for('serve_upload', filename=out_name)
        return jsonify({'filename': out_name, 'url': url, 'provider': 'local'})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

# ========== Groups & Inventory ==========
@app.route('/groups', methods=['GET', 'POST'])
@login_required
def groups():
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        if name:
            database.create_group(name)
    groups = database.list_groups()
    settings = database.get_settings()
    unread = database.count_unread_notifications()
    return render_template('groups.html', groups=groups, settings=settings, unread=unread)

@app.route('/group/<int:group_id>', methods=['GET', 'POST'])
@login_required
def group_detail(group_id: int):
    import subfind
    # Actions: add domain, discover subdomains, add subdomain tech
    action = request.form.get('action') if request.method == 'POST' else None
    if action == 'add_domain':
        domain = request.form.get('domain', '').strip()
        if domain:
            database.add_domain(group_id, domain)
    elif action == 'discover_subdomains':
        domain_id = request.form.get('domain_id')
        if domain_id and domain_id.isdigit():
            # Find domain string
            domains = database.list_domains(group_id)
            drow = next((d for d in domains if d['id'] == int(domain_id)), None)
            if drow:
                subs = subfind.gather_subdomains(drow['domain'])
                for sub in subs:
                    database.add_subdomain(drow['id'], sub)
    elif action == 'auto_discover':
        # Start background job to detect technologies/versions for existing subdomains only
        domain_id = request.form.get('domain_id')
        if domain_id and domain_id.isdigit():
            job_id = f"g{group_id}-d{domain_id}-{int(time.time())}"
            JOBS[job_id] = {"logs": ["Job queued"], "done": False, "errors": []}
            t = threading.Thread(target=_run_tech_detection_only_job, args=(job_id, group_id, int(domain_id)))
            t.daemon = True
            t.start()
            # Render same page but with job id to allow polling
            domains = database.list_domains(group_id)
            for d in domains:
                subs = database.list_subdomains(d['id'])
                for s in subs:
                    s['tech'] = database.list_subdomain_tech(s['id'])
                d['subdomains'] = subs
            return render_template('group_detail.html', group_id=group_id, domains=domains, job_id=job_id)
    elif action == 'add_tech':
        # Manual add technology and auto-verify vulnerabilities
        subdomain_id = request.form.get('subdomain_id')
        tech = request.form.get('tech', '').strip()
        version = request.form.get('version', '').strip()
        if subdomain_id and subdomain_id.isdigit() and tech:
            subdomain_id_i = int(subdomain_id)
            subtech_id = database.add_subdomain_tech(subdomain_id_i, tech, version or '', source='manual')
            # Auto-verify asynchronously (non-blocking)
            def _bg_verify(stid, sname, ver):
                try:
                    _run_scan_workflow(sname, ver or '', recipient_email=None, subdomain_tech_id=stid)
                except Exception as e:
                    print(f"[AUTO-VERIFY] Failed: {e}")
            threading.Thread(target=_bg_verify, args=(subtech_id, tech, version), daemon=True).start()

    domains = database.list_domains(group_id)
    # Attach subdomains and techs, and paginate 10 per page per domain
    for d in domains:
        subs = database.list_subdomains(d['id'])
        for s in subs:
            s['tech'] = database.list_subdomain_tech(s['id'])
        # Pagination
        page_param = f"page_{d['id']}"
        try:
            page = int(request.args.get(page_param, '1'))
        except Exception:
            page = 1
        page = max(page, 1)
        per_page = 10
        total = len(subs)
        total_pages = max(1, (total + per_page - 1) // per_page)
        start = (page - 1) * per_page
        end = start + per_page
        d['subdomains_paged'] = subs[start:end]
        d['page'] = page
        d['total_pages'] = total_pages
        d['per_page'] = per_page
        d['total_subdomains'] = total
    return render_template('group_detail.html', group_id=group_id, domains=domains)

def _append_log(job_id: str, msg: str):
    JOBS[job_id]["logs"].append(msg)

def _run(cmd: str):
    try:
        return subprocess.check_output(cmd, shell=True, stderr=subprocess.DEVNULL, text=True)
    except subprocess.CalledProcessError:
        return ""

def _httpx_detect(subdomains: List[str]):
    # Use httpx tech-detect if available
    lines = []
    try:
        # Feed via stdin to avoid temp files
        p = subprocess.Popen(['bash','-lc','httpx -silent -tech-detect -json -no-color'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        p.stdin.write("\n".join(subdomains))
        p.stdin.close()
        stdout = p.stdout.read()
        p.wait(timeout=120)
        lines = stdout.splitlines() if stdout else []
    except Exception:
        return []
    results = []
    for ln in lines:
        try:
            obj = json.loads(ln)
        except Exception:
            continue
        host = obj.get('host') or obj.get('url') or ''
        techs = obj.get('tech') or []
        # Attempt to split name and version heuristically
        parsed = []
        for t in techs:
            m = re.match(r"^(.+?)\s+(\d+[\w\.-]*)$", t)
            if m:
                parsed.append({"name": m.group(1), "version": m.group(2)})
            else:
                parsed.append({"name": t, "version": ''})
        results.append({"host": host, "tech": parsed})
    return results

def _nmap_detect(hosts: List[str]):
    # Best-effort service detection
    out = _run(f"nmap -Pn -sV --version-light --host-timeout 30s {' '.join(hosts[:20])}") if hosts else ''
    tech_map = {}
    for line in out.splitlines():
        # Example: 80/tcp open  http    Apache httpd 2.4.57 ((Debian))
        m = re.search(r"\b([A-Za-z][A-Za-z0-9\- ]+)\s(\d+[^\s]*)", line)
        if m:
            name = m.group(1).strip()
            version = m.group(2).strip()
            tech_map.setdefault('nmap', []).append({"name": name, "version": version})
    return tech_map

def _run_group_mode_scheduled_scan():
    settings = database.get_settings()
    if int(settings.get('group_mode_enabled', 0)) != 1:
        print('[SCHEDULER] Group mode disabled; skipping')
        return
    # Iterate all subdomain tech and run scans (no email)
    all_items = database.list_all_subdomain_tech()
    print(f"[SCHEDULER] Running group-mode scan over {len(all_items)} subdomain-tech entries")
    for item in all_items:
        software = item.get('technology')
        version = item.get('version') or ''
        subtech_id = item.get('id')
        try:
            _run_scan_workflow(software, version, recipient_email=None, subdomain_tech_id=subtech_id)
        except Exception as e:
            print(f"[SCHEDULER] Scan failed for {software} {version} ({item.get('subdomain')}): {e}")

def _reschedule_scheduler():
    global scheduler
    if scheduler is None:
        return
    # Clear existing jobs
    for job in list(scheduler.get_jobs()):
        scheduler.remove_job(job.id)
    s = database.get_settings()
    unit = (s.get('schedule_unit') or 'day').lower()
    every = int(s.get('schedule_every') or 1)
    trigger_args = {}
    if unit in ['minute', 'minutes']:
        trigger_args['minutes'] = every
    elif unit in ['hour', 'hours']:
        trigger_args['hours'] = every
    elif unit in ['week', 'weeks']:
        trigger_args['weeks'] = every
    else:
        trigger_args['days'] = every
    scheduler.add_job(_run_group_mode_scheduled_scan, 'interval', id='group-scan', **trigger_args)

def _run_auto_discovery_job(job_id: str, group_id: int, domain_id: int):
    """Run automated discovery of subdomains, technologies, and vulnerabilities."""
    import tempfile
    import shutil
    
    # Create a temporary directory for scan results
    temp_dir = os.path.join(tempfile.gettempdir(), f'scan_{job_id}')
    os.makedirs(temp_dir, exist_ok=True)
    
    try:
        # Get domain information
        domains = database.list_domains(group_id)
        drow = next((d for d in domains if d['id'] == domain_id), None)
        if not drow:
            _append_log(job_id, "Error: Domain not found")
            return
            
        domain_name = drow['domain']
        _append_log(job_id, f"Starting discovery for domain: {domain_name}")
        
        # Step 1: Gather subdomains
        _append_log(job_id, f"[1/4] Discovering subdomains for {domain_name}...")
        import subfind
        try:
            subs = subfind.gather_subdomains(domain_name)
            _append_log(job_id, f"✓ Found {len(subs)} unique subdomains")
            
            # Save subdomains to the database
            for sub in subs:
                database.add_subdomain(domain_id, sub)
                
        except Exception as e:
            _append_log(job_id, f"✗ Subdomain discovery failed: {str(e)}")
            raise
        
        # Step 2: Detect technologies
        _append_log(job_id, "[2/4] Detecting technologies...")
        try:
            # Create a subdirectory for tech detection results
            tech_dir = os.path.join(temp_dir, 'tech_detection')
            os.makedirs(tech_dir, exist_ok=True)
            
            # Run technology detection
            tech_results = subfind.detect_technologies(subs, tech_dir)
            _append_log(job_id, f"✓ Technology detection completed for {len(tech_results)} active hosts")
            
            # Process and save technology results
            tech_count = 0
            for result in tech_results:
                host = urlparse(result.get('url', '')).hostname or ''
                if not host:
                    continue
                    
                # Find the subdomain in the database
                sd_rows = database.list_subdomains(domain_id)
                sd = next((s for s in sd_rows if s['subdomain'].lower() == host.lower()), None)
                if not sd:
                    continue
                    
                # Save technologies
                for tech in result.get('technologies', []):
                    name = tech.get('name', '')
                    version = str(tech.get('version', '') or '')
                    source = tech.get('source', 'unknown')
                    
                    if name:  # Only add if we have a name
                        database.add_subdomain_tech(
                            sd['id'], 
                            name, 
                            version, 
                            source=source
                        )
                        tech_count += 1
                        
                        # Log every 10 technologies to avoid flooding
                        if tech_count % 10 == 0:
                            _append_log(job_id, f"  - Processed {tech_count} technologies...")
            
            _append_log(job_id, f"✓ Saved {tech_count} technology entries")
            
        except Exception as e:
            _append_log(job_id, f"✗ Technology detection failed: {str(e)}")
            import traceback
            _append_log(job_id, f"Error details: {traceback.format_exc()}")
            # Continue with vulnerability scanning even if tech detection partially failed
        
        # Step 3: Run vulnerability scans
        _append_log(job_id, "[3/4] Starting vulnerability verification...")
        try:
            sd_rows = database.list_subdomains(domain_id)
            total_tech = 0
            affected_counter = 0
            
            for i, sd in enumerate(sd_rows, 1):
                tech_list = database.list_subdomain_tech(sd['id'])
                if not tech_list:
                    continue
                    
                _append_log(job_id, f"  - Scanning {sd['subdomain']} ({i}/{len(sd_rows)}): {len(tech_list)} technologies")
                
                for t in tech_list:
                    total_tech += 1
                    software = t['technology']
                    version = t.get('version', '')
                    
                    try:
                        res = _run_scan_workflow(
                            software, 
                            version, 
                            recipient_email=None, 
                            subdomain_tech_id=t.get('id')
                        )
                        
                        affected = len(res.get('affected_results', []))
                        affected_counter += affected
                        
                        if affected > 0:
                            _append_log(job_id, f"    ! Found {affected} potential vulnerabilities in {software} {version}")
                            
                    except Exception as e:
                        _append_log(job_id, f"    ✗ Scan failed for {software} {version}: {str(e)}")
            
            _append_log(job_id, 
                f"✓ Vulnerability scan completed. "
                f"Technologies scanned: {total_tech}, "
                f"Total findings: {affected_counter}"
            )
            
        except Exception as e:
            _append_log(job_id, f"✗ Vulnerability scanning failed: {str(e)}")
            import traceback
            _append_log(job_id, f"Error details: {traceback.format_exc()}")
        
        # Step 4: Generate summary report
        _append_log(job_id, "[4/4] Generating summary report...")
        try:
            # Count results for summary
            sd_count = len(database.list_subdomains(domain_id))
            tech_count = sum(
                len(database.list_subdomain_tech(sd['id'])) 
                for sd in database.list_subdomains(domain_id)
            )
            
            summary = (
                f"=== Discovery Complete ===\n"
                f"• Domain: {domain_name}\n"
                f"• Subdomains found: {sd_count}\n"
                f"• Technologies detected: {tech_count}\n"
                f"• Potential vulnerabilities: {affected_counter}\n"
                f"\nDetailed results are available in the web interface."
            )
            
            _append_log(job_id, summary)
            _append_log(job_id, "✓ Discovery process completed successfully!")
            
        except Exception as e:
            _append_log(job_id, f"✗ Failed to generate summary: {str(e)}")
        
    except Exception as e:
        _append_log(job_id, f"✗ Discovery job failed: {str(e)}")
        import traceback
        _append_log(job_id, f"Error details: {traceback.format_exc()}")
        JOBS[job_id]["errors"].append(str(e))
    finally:
        # Clean up temporary files
        try:
            shutil.rmtree(temp_dir, ignore_errors=True)
        except Exception as e:
            _append_log(job_id, f"Warning: Failed to clean up temporary files: {str(e)}")
            
        # Mark job as complete
        JOBS[job_id]["done"] = True

def _run_tech_detection_only_job(job_id: str, group_id: int, domain_id: int):
    """Run only technology detection (and save to DB) for existing subdomains under a domain.
    This does NOT enumerate subdomains and does NOT run vulnerability verification.
    """
    import tempfile
    import shutil
    from urllib.parse import urlparse

    temp_dir = os.path.join(tempfile.gettempdir(), f'scan_tech_{job_id}')
    os.makedirs(temp_dir, exist_ok=True)

    try:
        # Get domain and subdomains
        domains = database.list_domains(group_id)
        drow = next((d for d in domains if d['id'] == domain_id), None)
        if not drow:
            _append_log(job_id, "Error: Domain not found")
            return
        domain_name = drow['domain']
        _append_log(job_id, f"Starting technology detection for domain: {domain_name}")

        sub_rows = database.list_subdomains(domain_id)
        if not sub_rows:
            _append_log(job_id, "No subdomains found for this domain. Use 'Discover Subdomains' first.")
            return

        subs = [r['subdomain'] for r in sub_rows]
        _append_log(job_id, f"[1/2] Probing {len(subs)} subdomains and detecting technologies...")

        # Detect technologies via subfind (httpx + wappalyzer/whatweb/nmap as available)
        import subfind
        tech_dir = os.path.join(temp_dir, 'tech_detection')
        os.makedirs(tech_dir, exist_ok=True)
        results = subfind.detect_technologies(subs, tech_dir)
        _append_log(job_id, f"✓ Technology detection completed for {len(results)} active hosts")

        # Save technologies
        saved = 0
        tech_records = []  # Store tech records for vulnerability scanning
        for result in results:
            host = urlparse(result.get('url', '')).hostname or ''
            if not host:
                continue
            sd = next((s for s in sub_rows if s['subdomain'].lower() == host.lower()), None)
            if not sd:
                continue
            for tech in result.get('technologies', []):
                name = tech.get('name') or ''
                version = str(tech.get('version') or '')
                source = tech.get('source') or 'unknown'
                if name:
                    try:
                        tech_id = database.add_subdomain_tech(
                            sd['id'], name, version, source=source
                        )
                        if tech_id:
                            tech_records.append({
                                'id': tech_id,
                                'name': name,
                                'version': version,
                                'subdomain': sd['subdomain']
                            })
                        saved += 1
                        if saved % 25 == 0:
                            _append_log(job_id, f"  - Saved {saved} technologies so far...")
                    except Exception as e:
                        _append_log(job_id, f"  ✗ Failed to save {name} {version}: {str(e)}")

        _append_log(job_id, f"✓ Saved {saved} technology entries")
        
        # Step 2: Run vulnerability scans for detected technologies
        if tech_records:
            _append_log(job_id, f"[2/2] Scanning {len(tech_records)} technologies for vulnerabilities...")
            vuln_count = 0
            for idx, tech in enumerate(tech_records, 1):
                try:
                    _append_log(job_id, f"  [{idx}/{len(tech_records)}] Scanning {tech['name']} {tech['version']} on {tech['subdomain']}...")
                    result = _run_scan_workflow(
                        tech['name'],
                        tech['version'],
                        recipient_email=None,
                        subdomain_tech_id=tech['id']
                    )
                    affected = len(result.get('affected_results', []))
                    if affected > 0:
                        vuln_count += affected
                        _append_log(job_id, f"    ! Found {affected} potential vulnerabilities")
                except Exception as e:
                    _append_log(job_id, f"    ✗ Scan failed: {str(e)}")
            
            _append_log(job_id, f"✓ Vulnerability scanning complete. Found {vuln_count} potential vulnerabilities")
        else:
            _append_log(job_id, "No technologies detected to scan for vulnerabilities")
    except Exception as e:
        _append_log(job_id, f"✗ Technology detection job failed: {e}")
        JOBS[job_id]["errors"].append(str(e))
    finally:
        try:
            shutil.rmtree(temp_dir, ignore_errors=True)
        except Exception:
            pass
        JOBS[job_id]["done"] = True

@app.route('/group/<int:group_id>/job_status')
@login_required
def group_job_status(group_id: int):
    job_id = request.args.get('job')
    job = JOBS.get(job_id)
    if not job:
        return jsonify({"error": "job not found"}), 404
    return jsonify(job)

@app.route('/recent_scans')
@login_required
def recent_scans():
    # In-memory jobs (active this runtime)
    items = []
    try:
        for jid, j in JOBS.items():
            items.append({
                "id": jid,
                "software": j.get("software", ""),
                "version": j.get("version", ""),
                "created": j.get("created", 0),
                "done": bool(j.get("done")),
                "errors": j.get("errors", []),
                "logs": j.get("logs", []),
            })
        items.sort(key=lambda x: x.get("created", 0), reverse=True)
    except Exception:
        pass
    # Persisted history (survives restarts)
    q_sw = (request.args.get('software') or '').strip().lower()
    q_ver = (request.args.get('version') or '').strip().lower()
    q_from = (request.args.get('from') or '').strip()
    q_to = (request.args.get('to') or '').strip()
    try:
        page = max(1, int(request.args.get('page', '1')))
    except Exception:
        page = 1
    try:
        per_page = max(1, min(50, int(request.args.get('per_page', '10'))))
    except Exception:
        per_page = 10

    history_groups_all = []
    try:
        history_groups_all = database.get_grouped_history()
    except Exception:
        history_groups_all = []

    # Apply filters in Python (dataset is small)
    def _date_ok(d: str) -> bool:
        if (not q_from) and (not q_to):
            return True
        try:
            # Expecting YYYY-MM-DD format in scan_date
            dt = datetime.datetime.strptime(d, '%Y-%m-%d') if d else None
        except Exception:
            return False
        if q_from:
            try:
                dt_from = datetime.datetime.strptime(q_from, '%Y-%m-%d')
                if dt and dt < dt_from:
                    return False
            except Exception:
                pass
        if q_to:
            try:
                dt_to = datetime.datetime.strptime(q_to, '%Y-%m-%d')
                if dt and dt > dt_to:
                    return False
            except Exception:
                pass
        return True

    filtered = []
    for g in history_groups_all:
        sw = (g.get('software_name') or '').lower()
        ver = (g.get('version') or '').lower()
        if q_sw and q_sw not in sw:
            continue
        if q_ver and q_ver not in ver:
            continue
        if not _date_ok(g.get('scan_date') or ''):
            continue
        filtered.append(g)

    total = len(filtered)
    total_pages = max(1, (total + per_page - 1) // per_page)
    page = min(page, total_pages)
    start = (page - 1) * per_page
    end = start + per_page
    history_groups_page = filtered[start:end]

    return render_template(
        'recent_scans.html',
        jobs=items,
        history_groups=history_groups_page,
        page=page,
        total_pages=total_pages,
        per_page=per_page,
        q_software=(request.args.get('software') or ''),
        q_version=(request.args.get('version') or ''),
        q_from=q_from,
        q_to=q_to,
        total_filtered=total
    )

@app.route('/jobs_json')
@login_required
def jobs_json():
    """Lightweight JSON feed for recent scans page to poll status without blocking UI."""
    items = []
    try:
        for jid, j in JOBS.items():
            items.append({
                "id": jid,
                "software": j.get("software", ""),
                "version": j.get("version", ""),
                "created": j.get("created", 0),
                "done": bool(j.get("done")),
                "errors": j.get("errors", []),
                "last_log": (j.get("logs") or [None])[-1],
            })
        items.sort(key=lambda x: x.get("created", 0), reverse=True)
    except Exception:
        pass
    return jsonify({"jobs": items})

@app.route('/settings', methods=['GET', 'POST'])
@login_required
def settings():
    if request.method == 'POST':
        group_mode_enabled = 1 if request.form.get('group_mode_enabled') == 'on' else 0
        schedule_unit = request.form.get('schedule_unit', 'day')
        schedule_every = int(request.form.get('schedule_every', '1') or '1')
        database.update_settings(group_mode_enabled, schedule_unit, schedule_every)
        # Reschedule background job if scheduler is running
        _reschedule_scheduler()
    settings = database.get_settings()
    return render_template('settings.html', settings=settings)

@app.route('/notifications')
@login_required
def notifications():
    items = database.list_notifications(include_read=True)
    return render_template('notifications.html', items=items)

@app.route('/notifications/backfill_latest')
@login_required
def notifications_backfill_latest():
    """Create a summary notification for the most recent scan group and redirect to notifications.
    Useful to backfill a notification when scans were executed before the notification feature existed.
    """
    try:
        groups = database.get_grouped_history() or []
        if not groups:
            return redirect(url_for('notifications'))
        latest = groups[0]
        software = latest.get('software_name') or ''
        version = latest.get('version') or ''
        pdf_path = latest.get('report_path') or ''
        affected = int(latest.get('affected_count') or 0)
        title = "Security patches found — secure your app" if affected > 0 else "Scan completed — no affected findings"
        msg = f"{software} {version}: {affected} affected finding(s). Download the report to review details."
        database.create_notification(
            title,
            msg,
            software=software,
            version=version,
            patch_link=(f"/report/{pdf_path}" if pdf_path else '')
        )
    except Exception as e:
        print(f"[NOTIF] backfill_latest failed: {e}")
    else:
        flash('Created summary notification for latest scan.', 'success')
    return redirect(url_for('notifications'))

@app.route('/notifications/mark_read/<int:nid>', methods=['POST'])
def notifications_mark_read(nid: int):
    try:
        database.mark_notification_read(nid)
    except Exception as e:
        print(f"[NOTIF] mark_read failed: {e}")
    else:
        flash('Notification marked as read.', 'success')
    return redirect(url_for('notifications'))

@app.route('/notifications/mark_all_read', methods=['POST'])
def notifications_mark_all_read():
    try:
        items = database.list_notifications(include_read=True)
        for n in items:
            if not n.get('read'):
                database.mark_notification_read(n.get('id'))
    except Exception as e:
        print(f"[NOTIF] mark_all_read failed: {e}")
    else:
        flash('All notifications marked as read.', 'success')
    return redirect(url_for('notifications'))

@app.route('/notifications/mark_unread/<int:nid>', methods=['POST'])
def notifications_mark_unread(nid: int):
    try:
        database.mark_notification_unread(nid)
    except Exception as e:
        print(f"[NOTIF] mark_unread failed: {e}")
    else:
        flash('Notification marked as unread.', 'info')
    return redirect(url_for('notifications'))

@app.route('/notifications/open/<int:nid>')
def notifications_open(nid: int):
    """Mark notification as read and redirect to its report/patch link if available."""
    try:
        n = database.get_notification_by_id(nid)
        if n:
            try:
                database.mark_notification_read(nid)
            except Exception:
                pass
            link = n.get('patch_link') or ''
            if not link:
                sw = (n.get('software') or '').strip()
                ver = (n.get('version') or '').strip()
                if sw and ver:
                    link = f"/report/{sw}_{ver}_report.pdf"
            if link:
                return redirect(link)
    except Exception as e:
        print(f"[NOTIF] open failed: {e}")
    return redirect(url_for('notifications'))

# Debug: list all routes
@app.route('/debug_routes')
def debug_routes():
    rules = []
    for r in app.url_map.iter_rules():
        rules.append({
            'rule': str(r),
            'endpoint': r.endpoint,
            'methods': sorted([m for m in r.methods if m not in ['HEAD','OPTIONS']])
        })
    rules.sort(key=lambda x: x['rule'])
    return jsonify({'routes': rules})

# ========== AI Fix chatbot ==========
@app.route('/ai_fix', methods=['GET'])
def ai_fix_page():
    return render_template('ai_fix.html')

@app.route('/ai_fix_chat', methods=['POST'])
def ai_fix_chat():
    try:
        payload = request.get_json(force=True)
        message = (payload.get('message') or '').strip()
        if not message:
            return jsonify({'error': 'Missing message'}), 400
        # Build key list (sequential, non-spam policy)
        keys = [k for k in _AI_KEYS if k]
        if not keys:
            return jsonify({'error': 'No GEMINI_API_KEY1/2/3 (or GEMINI_API_KEY) configured'}), 500
        # Resolve primary and fallback API endpoints
        env_url = os.getenv('GEMINI_API_URL')
        # Prefer explicit URL from env, otherwise build from model name
        model = os.getenv('GEMINI_MODEL') or 'gemini-1.5-pro'
        def _build_url(m: str) -> str:
            # Prefer GA v1 endpoint if model seems GA; otherwise keep v1beta default
            if m.startswith('gemini-1.5-'):
                return f'https://generativelanguage.googleapis.com/v1/models/{m}:generateContent'
            return f'https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent'
        api_url = env_url or _build_url(model)
        # Fallback to a lighter/cheaper model on quota errors
        fallback_url = _build_url('gemini-1.5-flash')

        prompt = (
            "You are a senior application security engineer. The user may provide either a natural-language request or a direct code snippet. "
            "Infer intent accordingly: if a snippet is present, operate on that snippet; otherwise, propose minimal safe changes. "
            "Return ONLY strict JSON (no markdown, no fences) with the schema: "
            '{"changes":[{"file":"path","find_b64":"base64 of exact code to find","replace_b64":"base64 of replacement code","rationale":"short why"}],"summary":"high-level summary"}. ' \
            "Rules: (1) Prefer base64 for find/replace. (2) If base64 is not possible, provide plain 'find' and 'replace' strings. "
            "(3) Keep patches minimal and compiling. (4) Use exact matches for 'find'. (5) If unsure, return an empty 'changes' array.\n" \
            f"USER_PROMPT: {message}"
        )

        headers = {"Content-Type": "application/json"}
        data = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0, "topP": 0.0}
        }
        def _call(url: str, key: str):
            return requests.post(f"{url}?key={key}", headers=headers, json=data, timeout=60)

        # Try sticky key first if available, then others; only one attempt per key
        ordered_indices = [i for i, _k in enumerate(_AI_KEYS) if _k]
        global _AI_STICKY_IDX
        if _AI_STICKY_IDX in ordered_indices:
            ordered_indices.remove(_AI_STICKY_IDX)
            ordered_indices.insert(0, _AI_STICKY_IDX)

        resp = None
        last_err = None
        for idx in ordered_indices[:3]:
            key = _AI_KEYS[idx]
            try:
                print(f"[AI] ai_fix_chat: attempting with KEY{idx+1} -> {api_url}")
                # Primary call
                resp = _call(api_url, key)
                # Optional: single fallback to lighter model on 429 if no explicit env URL
                if resp.status_code == 429 and (not env_url):
                    try:
                        time.sleep(0.8)
                    except Exception:
                        pass
                    print(f"[AI] ai_fix_chat: 429 received, trying fallback model with KEY{idx+1}")
                    resp = _call(fallback_url, key)
                if resp.status_code < 400:
                    _AI_STICKY_IDX = idx
                    print(f"[AI] ai_fix_chat: success with KEY{idx+1}; sticking to this key for future calls")
                    break
                else:
                    last_err = f"Gemini HTTP {resp.status_code}: {resp.text[:200]}"
                    print(f"[AI] ai_fix_chat: failure with KEY{idx+1}: {last_err}")
            except Exception as e:
                last_err = str(e)
                print(f"[AI] ai_fix_chat: exception with KEY{idx+1}: {last_err}")
                continue
        if resp is None or resp.status_code >= 400:
            payload = {'error': 'Gemini request failed', 'details': (last_err or 'Unknown error')}
            return jsonify(payload), 502

        # Try to parse JSON from model output
        changes = []
        summary = ''
        raw_text = ''
        try:
            out = resp.json()
            text = ''
            cands = (out.get('candidates') or [])
            if cands:
                parts = (((cands[0] or {}).get('content') or {}).get('parts') or [])
                if parts and isinstance(parts[0], dict):
                    text = parts[0].get('text') or ''
            text = text.strip()
            raw_text = text
            # Strip code fences if any
            if text.startswith('```'):
                text = text.split('\n', 1)[1] if '\n' in text else text
                if text.startswith('json'):
                    text = text[4:]
                if text.endswith('```'):
                    text = text[:-3]
            # Extract likely JSON object even if noise surrounds
            def _extract_json(t: str) -> str:
                i = t.find('{')
                j = t.rfind('}')
                if i != -1 and j != -1 and j > i:
                    return t[i:j+1]
                return t
            text = _extract_json(text)
            obj = json.loads(text)
            summary = obj.get('summary') or ''
            raw_changes = obj.get('changes') or []
            normalized = []
            for ch in raw_changes:
                f = (ch.get('file') or '').strip()
                rationale = ch.get('rationale') or ''
                find_text = ch.get('find') or ''
                repl_text = ch.get('replace') or ''
                fb64 = ch.get('find_b64') or ''
                rb64 = ch.get('replace_b64') or ''
                if fb64:
                    try:
                        find_text = base64.b64decode(fb64).decode('utf-8', 'ignore')
                    except Exception:
                        pass
                if rb64:
                    try:
                        repl_text = base64.b64decode(rb64).decode('utf-8', 'ignore')
                    except Exception:
                        pass
                if f and (find_text or fb64):
                    normalized.append({
                        'file': f,
                        'find': find_text,
                        'replace': repl_text,
                        'rationale': rationale
                    })
            changes = normalized
        except Exception:
            # Surface parsing issues to help debugging
            if raw_text:
                return jsonify({'error': 'model_output_not_json', 'raw': raw_text[:1200]}), 502
            return jsonify({'error': 'empty_model_output'}), 502

        return jsonify({
            'changes': changes,
            'summary': summary
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/ai_apply_fix', methods=['POST'])
def ai_apply_fix():
    try:
        payload = request.get_json(force=True)
        changes = payload.get('changes') or []
        base_dir = os.path.abspath('.')
        results = []
        for ch in changes:
            fpath = (ch.get('file') or '').strip()
            find = ch.get('find') or ''
            repl = ch.get('replace') or ''
            if not fpath or not find:
                results.append({'file': fpath or '?', 'status': 'skipped', 'reason': 'missing file or find'})
                continue
            abs_target = os.path.abspath(fpath)
            # Prevent path traversal: must be inside base_dir
            if not abs_target.startswith(base_dir + os.sep) and abs_target != base_dir:
                results.append({'file': fpath, 'status': 'skipped', 'reason': 'invalid path'})
                continue
            if not os.path.exists(abs_target) or not os.path.isfile(abs_target):
                results.append({'file': fpath, 'status': 'skipped', 'reason': 'file not found'})
                continue
            try:
                with open(abs_target, 'r', encoding='utf-8', errors='ignore') as fh:
                    content = fh.read()
                if find not in content:
                    results.append({'file': fpath, 'status': 'skipped', 'reason': 'snippet not found'})
                    continue
                backup_path = abs_target + '.bak'
                if not os.path.exists(backup_path):
                    with open(backup_path, 'w', encoding='utf-8') as bf:
                        bf.write(content)
                new_content = content.replace(find, repl, 1)
                with open(abs_target, 'w', encoding='utf-8') as fh:
                    fh.write(new_content)
                results.append({'file': fpath, 'status': 'applied'})
            except Exception as e:
                results.append({'file': fpath, 'status': 'error', 'reason': str(e)})

        return jsonify({'results': results})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

# ========== Imports (stubs) ==========
@app.route('/imports', methods=['GET'])
@login_required
def imports_page():
    return render_template('imports.html')

@app.route('/imports/nmap', methods=['POST'])
def import_nmap_stub():
    f = request.files.get('file')
    saved_as = None
    if f and f.filename:
        os.makedirs('uploads', exist_ok=True)
        saved_as = os.path.join('uploads', f.filename)
        f.save(saved_as)
    # Stub: parsing not implemented yet
    return render_template('imports.html', message=f"Nmap file uploaded: {saved_as or 'no file'} (parsing stub)")

@app.route('/imports/nessus', methods=['POST'])
def import_nessus_stub():
    f = request.files.get('file')
    saved_as = None
    if f and f.filename:
        os.makedirs('uploads', exist_ok=True)
        saved_as = os.path.join('uploads', f.filename)
        f.save(saved_as)
    # Stub: parsing not implemented yet
    return render_template('imports.html', message=f"Nessus file uploaded: {saved_as or 'no file'} (parsing stub)")

@app.route('/scan', methods=['POST'])
@login_required
def scan():
    try:
        # Browser form submits here; prefer rendering HTML page. Keep JSON for API clients.
        is_api = (
            request.is_json
            or 'application/json' in (request.headers.get('Accept') or '')
            or (request.headers.get('X-Requested-With') == 'XMLHttpRequest')
            or (request.args.get('format') == 'json')
        )

        data = request.get_json(silent=True) if request.is_json else request.form
        software = (data.get('software') or '').strip()
        version = (data.get('version') or '').strip()
        recipient_email = (data.get('recipient_email') or '').strip()
        if not software or not version or not recipient_email:
            msg = {'error': 'Missing required fields'}
            return (jsonify(msg), 400) if is_api else render_template('scan_complete.html', error=msg['error'])

        result = _run_scan_workflow(software, version, recipient_email)

        if is_api:
            return jsonify(result)
        # Render friendly confirmation page for human users
        return render_template(
            'scan_complete.html',
            software=software,
            version=version,
            pdf_path=result.get('pdf'),
            affected_count=len(result.get('affected_results') or []),
            total_count=len(result.get('results') or []),
            email_sent=bool(result.get('email_sent')),
        )
    except Exception as e:
        # Return HTML error page for browsers, JSON for API
        if request.is_json or 'application/json' in (request.headers.get('Accept') or ''):
            return jsonify({'error': str(e)}), 500
        return render_template('scan_complete.html', error=str(e)), 500

@app.route('/report/<path:filename>')
def download_report(filename: str):
    # Securely send generated PDF files from app root; restrict to .pdf
    try:
        if not filename.lower().endswith('.pdf'):
            return jsonify({'error': 'Invalid report type'}), 400
        abs_path = os.path.abspath(filename)
        base_dir = os.path.abspath('.')
        if not abs_path.startswith(base_dir + os.sep):
            return jsonify({'error': 'Invalid path'}), 400
        if not os.path.exists(abs_path):
            return jsonify({'error': 'Report not found'}), 404
        return send_file(abs_path, as_attachment=True)
    except Exception as e:
        return jsonify({'error': str(e)}), 500

# ========== Async scan endpoints ==========
@app.route('/ai_scan_via_chat', methods=['POST'])
def ai_scan_via_chat():
    try:
        data = request.get_json(force=True)
        software = (data.get('software') or '').strip()
        version = (data.get('version') or '').strip()
        recipient_email = ((data.get('recipient_email') or '').strip() or None)
        if not software or not version:
            return jsonify({'error': 'software and version are required'}), 400
        res = _run_scan_workflow(software, version, recipient_email=recipient_email)
        return jsonify(res)
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/scan_async', methods=['POST'])
@login_required
def scan_async():
    data = request.get_json(silent=True) or request.form
    software = (data.get('software') or '').strip()
    version = (data.get('version') or '').strip()
    recipient_email = (data.get('recipient_email') or '').strip()
    if not software or not version or not recipient_email:
        return jsonify({'error': 'Missing required fields'}), 400
    job_id = f"scan_{int(time.time()*1000)}"
    JOBS[job_id] = {
        "logs": [f"Starting scan for {software} {version}..."],
        "done": False,
        "errors": [],
        "result": None,
        "software": software,
        "version": version,
        "recipient": recipient_email,
        "created": time.time(),
    }
    def _bg():
        try:
            res = _run_scan_workflow(software, version, recipient_email)
            JOBS[job_id]["result"] = res
            JOBS[job_id]["logs"].append("Scan complete")
        except Exception as e:
            JOBS[job_id]["errors"].append(str(e))
        finally:
            JOBS[job_id]["done"] = True
    threading.Thread(target=_bg, daemon=True).start()
    return jsonify({"job": job_id})

@app.route('/scan_status')
def scan_status():
    job_id = request.args.get('job')
    job = JOBS.get(job_id)
    if not job:
        return jsonify({"error": "job not found"}), 404
    return jsonify(job)

@app.route('/report')
def report():
    # Download a report by scan id
    scan_id = request.args.get('id')
    if not scan_id or not scan_id.isdigit():
        return jsonify({'error': 'Invalid or missing id parameter'}), 400
    row = database.get_scan_by_id(int(scan_id))
    if not row:
        return jsonify({'error': 'Report not found'}), 404
    pdf_path = row.get('report_path')
    if not pdf_path or not os.path.exists(pdf_path):
        return jsonify({'error': 'Report file missing'}), 404
    return send_file(pdf_path, as_attachment=True)

@app.route('/scan_details')
def scan_details():
    # Show all results belonging to the same scan/report
    scan_id = request.args.get('id')
    if not scan_id or not scan_id.isdigit():
        return jsonify({'error': 'Invalid or missing id parameter'}), 400
    group = database.get_scan_group_by_id(int(scan_id))
    if not group:
        return jsonify({'error': 'Scan not found'}), 404
    # Use the first row for header/meta
    head = group[0]
    return render_template('scan_details.html', head=head, results=group)

# ===== SUBDOMAIN ENUMERATION AND TECHNOLOGY DETECTION ROUTES =====

@app.route('/enumerate', methods=['POST'])
def enumerate_domain():
    """Enumerate subdomains for a domain"""
    try:
        data = request.form
        domain = data.get('domain')
        
        if not domain:
            return jsonify({'error': 'Domain is required'}), 400
        
        # Check if already enumerated
        if database.is_domain_enumerated(domain):
            return jsonify({
                'status': 'already_enumerated',
                'message': 'Subdomains already enumerated for this domain. Showing existing results.',
                'domain': domain
            })
        
        # Enumerate subdomains
        import subdomain_enum
        print(f"[ENUMERATE] Starting enumeration for {domain}")
        subdomains = subdomain_enum.enumerate_all_subdomains(domain)
        
        # Save to database
        domain_id = database.save_domain(domain)
        for subdomain in subdomains:
            database.save_subdomain(domain_id, subdomain, status='pending')
        
        # Mark as enumerated
        database.mark_domain_enumerated(domain)
        
        print(f"[ENUMERATE] Saved {len(subdomains)} subdomains for {domain}")
        
        return jsonify({
            'status': 'success',
            'message': f'Found and saved {len(subdomains)} subdomains',
            'domain': domain,
            'subdomain_count': len(subdomains)
        })
        
    except Exception as e:
        import traceback
        print(f"[ENUMERATE] Error: {e}")
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

@app.route('/subdomains/<domain>')
def get_subdomains(domain):
    """Get paginated list of subdomains for a domain"""
    try:
        page = int(request.args.get('page', 1))
        per_page = int(request.args.get('per_page', 10))
        
        result = database.get_subdomains_paginated(domain, page, per_page)
        
        return jsonify(result)
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/detect_tech', methods=['POST'])
def detect_technologies():
    """Detect technologies for subdomains on the current page"""
    try:
        data = request.json or request.form
        domain = data.get('domain')
        page = int(data.get('page', 1))
        per_page = int(data.get('per_page', 10))
        
        if not domain:
            return jsonify({'error': 'Domain is required'}), 400
        
        # Get subdomains for this page
        result = database.get_subdomains_paginated(domain, page, per_page)
        subdomains = result['subdomains']
        
        # Detect technologies for each subdomain
        import tech_detect
        import datetime
        
        detected_results = []
        for sub_info in subdomains:
            subdomain = sub_info['subdomain']
            subdomain_id = sub_info['id']
            
            print(f"[TECH] Detecting technologies for {subdomain}")
            tech_result = tech_detect.detect_technologies(subdomain)
            
            # Save detected technologies
            for tech in tech_result.get('technologies', []):
                database.save_technology(
                    subdomain_id,
                    tech['name'],
                    tech['version'],
                    tech['confidence']
                )
            
            # Update scan time
            database.update_subdomain_scan_time(subdomain_id)
            
            detected_results.append({
                'subdomain': subdomain,
                'status': tech_result['status'],
                'technologies': tech_result['technologies']
            })
        
        return jsonify({
            'status': 'success',
            'message': f'Technology detection completed for page {page}',
            'results': detected_results,
            'page': page,
            'total_pages': result['total_pages']
        })
        
    except Exception as e:
        import traceback
        print(f"[TECH] Error: {e}")
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

@app.route('/subdomain/<int:subdomain_id>/technologies')
def get_subdomain_technologies(subdomain_id):
    """Get all technologies detected for a specific subdomain"""
    try:
        technologies = database.get_technologies_for_subdomain(subdomain_id)
        return jsonify({'technologies': technologies})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

if __name__ == '__main__':
    # Optional scheduler for continuous monitoring
    enable_scheduler = os.getenv('SCHEDULER_ENABLED', '0') == '1'
    scheduler = None
    if enable_scheduler:
        scheduler = BackgroundScheduler()
        _reschedule_scheduler()
        scheduler.start()

    # Print routes at startup for debugging
    try:
        print('Registered routes:')
        for r in app.url_map.iter_rules():
            print(f" - {r} -> {r.endpoint} [{','.join(sorted([m for m in r.methods if m not in ['HEAD','OPTIONS']]))}]")
    except Exception as _e:
        pass

    app.run(debug=DEV_MODE, port=5002)
