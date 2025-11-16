# Auto-Discover Flow Diagram

## Complete Process Flow

```
┌─────────────────────────────────────────────────────────────────────┐
│                        USER INTERFACE                               │
│                     (Group Detail Page)                             │
└────────────────────────┬────────────────────────────────────────────┘
                         │
                         │ User clicks "Auto Discover" button
                         │
                         ↓
┌─────────────────────────────────────────────────────────────────────┐
│                   FLASK ENDPOINT: /group/<id>                       │
│                   Action: auto_discover                             │
├─────────────────────────────────────────────────────────────────────┤
│  1. Create job_id: g{group_id}-d{domain_id}-{timestamp}            │
│  2. Initialize JOBS[job_id] = {logs: [], done: False, errors: []}  │
│  3. Start background thread: _run_tech_detection_only_job()        │
│  4. Return page with job_id for polling                            │
└────────────────────────┬────────────────────────────────────────────┘
                         │
                         ↓
┌─────────────────────────────────────────────────────────────────────┐
│           BACKGROUND THREAD: _run_tech_detection_only_job()         │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│  STEP 1: GET EXISTING SUBDOMAINS                                   │
│  ┌────────────────────────────────────────────────────────────┐   │
│  │ • Query database.list_subdomains(domain_id)                │   │
│  │ • Example: [www.example.com, api.example.com, ...]        │   │
│  │ • Log: "Probing N subdomains and detecting technologies..." │   │
│  └────────────────────────────────────────────────────────────┘   │
│                         ↓                                          │
│  STEP 2: DETECT TECHNOLOGIES                                       │
│  ┌────────────────────────────────────────────────────────────┐   │
│  │ Call: subfind.detect_technologies(subs, tech_dir)          │   │
│  │                                                            │   │
│  │ • Run httpx to probe URLs                                  │   │
│  │ • Run Wappalyzer CLI (or Python fallback)                  │   │
│  │ • Run WhatWeb (if available)                               │   │
│  │ • Run nmap service detection                               │   │
│  │ • Merge results from all sources                           │   │
│  │ • Return: [{url, technologies: [{name, version, source}]}] │   │
│  └────────────────────────────────────────────────────────────┘   │
│                         ↓                                          │
│  STEP 3: SAVE TECHNOLOGIES TO DATABASE                             │
│  ┌────────────────────────────────────────────────────────────┐   │
│  │ For each detected technology:                              │   │
│  │   ├─ Match hostname to subdomain in database               │   │
│  │   ├─ Call: database.add_subdomain_tech()                   │   │
│  │   │   ├─ ensure_technology() - create/get tech_id          │   │
│  │   │   ├─ Check if detection already exists                 │   │
│  │   │   ├─ INSERT or UPDATE subdomain_tech table             │   │
│  │   │   └─ Return: subdomain_tech_id                         │   │
│  │   ├─ Store tech_id for vulnerability scanning              │   │
│  │   └─ Log progress every 25 technologies                    │   │
│  │                                                            │   │
│  │ Result: tech_records = [{id, name, version, subdomain}]   │   │
│  └────────────────────────────────────────────────────────────┘   │
│                         ↓                                          │
│  🆕 STEP 4: VULNERABILITY SCANNING (NEW!)                          │
│  ┌────────────────────────────────────────────────────────────┐   │
│  │ For each technology in tech_records:                       │   │
│  │   ├─ Log: "Scanning {name} {version} on {subdomain}..."    │   │
│  │   ├─ Call: _run_scan_workflow(name, version, tech_id)      │   │
│  │   │                                                         │   │
│  │   │   ┌──────────────────────────────────────────────┐     │   │
│  │   │   │  _run_scan_workflow() Process:               │     │   │
│  │   │   ├──────────────────────────────────────────────┤     │   │
│  │   │   │  1. Scrape CVE databases                     │     │   │
│  │   │   │     • nvd.nist.gov                          │     │   │
│  │   │   │     • cve.mitre.org                         │     │   │
│  │   │   │     • vulners.com                           │     │   │
│  │   │   │                                             │     │   │
│  │   │   │  2. Parse CVE results                       │     │   │
│  │   │   │     • Extract CVE IDs                       │     │   │
│  │   │   │     • Extract severity scores               │     │   │
│  │   │   │     • Extract descriptions                  │     │   │
│  │   │   │                                             │     │   │
│  │   │   │  3. AI Verification (Google Gemini)         │     │   │
│  │   │   │     • Send CVE + tech info to AI            │     │   │
│  │   │   │     • AI determines: Affected YES/NO        │     │   │
│  │   │   │     • Get explanation + recommendation      │     │   │
│  │   │   │                                             │     │   │
│  │   │   │  4. Filter Affected Results                 │     │   │
│  │   │   │     • Only keep "Affected: YES" results     │     │   │
│  │   │   │                                             │     │   │
│  │   │   │  5. Save to Database                        │     │   │
│  │   │   │     • Table: scans                          │     │   │
│  │   │   │     • Fields: software, version, cve_id,    │     │   │
│  │   │   │       severity, ai_status, description      │     │   │
│  │   │   │                                             │     │   │
│  │   │   │  6. Create Notifications                    │     │   │
│  │   │   │     • Table: notifications                  │     │   │
│  │   │   │     • One notification per vulnerability    │     │   │
│  │   │   │     • Link to subdomain_tech_id             │     │   │
│  │   │   │                                             │     │   │
│  │   │   │  7. Generate PDF Report (optional)          │     │   │
│  │   │   │                                             │     │   │
│  │   │   │  Return: {affected_results: [...]}          │     │   │
│  │   │   └──────────────────────────────────────────────┘     │   │
│  │   │                                                         │   │
│  │   ├─ Count affected vulnerabilities                        │   │
│  │   ├─ Log: "Found N potential vulnerabilities"              │   │
│  │   └─ Continue to next technology                           │   │
│  │                                                            │   │
│  │ Final Log: "Vulnerability scanning complete. Found N       │   │
│  │             potential vulnerabilities"                     │   │
│  └────────────────────────────────────────────────────────────┘   │
│                         ↓                                          │
│  STEP 5: CLEANUP & FINALIZE                                        │
│  ┌────────────────────────────────────────────────────────────┐   │
│  │ • Delete temporary files (shutil.rmtree)                   │   │
│  │ • Set JOBS[job_id]["done"] = True                          │   │
│  │ • Frontend can now show "Complete" status                  │   │
│  └────────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────┘
                         │
                         ↓
┌─────────────────────────────────────────────────────────────────────┐
│                      DATABASE STATE                                 │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│  Table: technologies                                                │
│  ┌──────────────────────────────────────────────────────────┐      │
│  │ id | name       | category | description | website | cpe │      │
│  ├──────────────────────────────────────────────────────────┤      │
│  │ 1  | WordPress  | CMS      | ...         | wp.org  | ... │      │
│  │ 2  | Nginx      | Server   | ...         | ...     | ... │      │
│  │ 3  | PHP        | Language | ...         | ...     | ... │      │
│  └──────────────────────────────────────────────────────────┘      │
│                                                                     │
│  Table: subdomain_tech                                              │
│  ┌───────────────────────────────────────────────────────────┐     │
│  │ id | subdomain_id | technology_id | version | is_vulnerable │   │
│  ├───────────────────────────────────────────────────────────┤     │
│  │ 1  | 1            | 1             | 6.2.0   | 1             │   │
│  │ 2  | 1            | 2             | 1.21.0  | 0             │   │
│  │ 3  | 2            | 3             | 8.0.2   | 1             │   │
│  └───────────────────────────────────────────────────────────┘     │
│                                                                     │
│  Table: scans                                                       │
│  ┌────────────────────────────────────────────────────────────┐    │
│  │ id | software  | version | cve_id      | severity | ... │      │
│  ├────────────────────────────────────────────────────────────┤    │
│  │ 1  | WordPress | 6.2.0   | CVE-2023-XX | High     | ... │      │
│  │ 2  | WordPress | 6.2.0   | CVE-2023-YY | Critical | ... │      │
│  └────────────────────────────────────────────────────────────┘    │
│                                                                     │
│  Table: notifications                                               │
│  ┌────────────────────────────────────────────────────────────┐    │
│  │ id | software  | cve_id | severity | subdomain_tech_id │ ... │  │
│  ├────────────────────────────────────────────────────────────┤    │
│  │ 1  | WordPress | CVE-XX | High     | 1                 │ ... │  │
│  │ 2  | WordPress | CVE-YY | Critical | 1                 │ ... │  │
│  └────────────────────────────────────────────────────────────┘    │
└─────────────────────────────────────────────────────────────────────┘
                         │
                         ↓
┌─────────────────────────────────────────────────────────────────────┐
│                    USER INTERFACE (Updated)                         │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│  Group Detail Page:                                                 │
│  • Shows all subdomains                                             │
│  • Shows detected technologies with versions                        │
│  • Shows vulnerability indicators (is_vulnerable flag)              │
│                                                                     │
│  Notifications Page:                                                │
│  • Lists all vulnerabilities found                                  │
│  • Shows CVE IDs, severity, and recommendations                     │
│  • Allows marking as read/unread                                    │
│                                                                     │
│  Job Status (Polling):                                              │
│  • Shows real-time logs from background job                         │
│  • Updates every few seconds until done                             │
│  • Shows final summary when complete                                │
└─────────────────────────────────────────────────────────────────────┘
```

## Key Changes Made

### Before Fix ❌
```
Auto Discover Button
    ↓
Detect Technologies
    ↓
Save to Database
    ↓
DONE ← Missing vulnerability scanning!
```

### After Fix ✅
```
Auto Discover Button
    ↓
Detect Technologies
    ↓
Save to Database
    ↓
🆕 Run Vulnerability Scans ← NEW!
    ↓
🆕 Create Notifications ← NEW!
    ↓
DONE (with complete results)
```

## Data Flow

```
Subdomain
    ↓
httpx/wappalyzer/whatweb/nmap
    ↓
Technology Detection
    ↓
┌─────────────────┐
│  technologies   │ ← ensure_technology()
│  (name, cpe)    │
└────────┬────────┘
         │
         ↓
┌─────────────────┐
│ subdomain_tech  │ ← add_subdomain_tech()
│ (subdomain_id,  │
│  technology_id, │
│  version)       │
└────────┬────────┘
         │
         ↓
_run_scan_workflow()
         │
         ├→ Scrape CVE databases
         ├→ AI Verification
         ├→ Filter affected results
         │
         ↓
┌─────────────────┐     ┌──────────────────┐
│     scans       │ ←── │  notifications   │
│  (CVE results)  │     │  (user alerts)   │
└─────────────────┘     └──────────────────┘
```

## Error Handling

```
Try to save technology
    ↓
    ├─ Success → Add to tech_records
    │              Continue to next
    │
    └─ Error → Log error
               Skip to next
               (Don't crash entire job)

Try to scan technology
    ↓
    ├─ Success → Count vulnerabilities
    │              Log results
    │
    └─ Error → Log error
               Continue to next
               (Don't crash entire job)
```

## Performance Considerations

- **Sequential Scanning:** Technologies are scanned one by one to avoid rate limiting
- **Progress Logging:** Status updates every 25 technologies saved
- **Background Processing:** All work happens in a daemon thread (non-blocking)
- **Cleanup:** Temporary files deleted after job completes
- **Error Resilience:** Individual failures don't crash the entire job

---

**Result:** Auto-discover now provides COMPLETE automation:
1. ✅ Detect technologies
2. ✅ Save to database
3. ✅ Scan for vulnerabilities
4. ✅ Create notifications
5. ✅ All in one click!
