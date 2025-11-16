# Subdomain Technology Scanner - Feature Documentation

## Overview
This feature adds subdomain enumeration and technology detection capabilities to the Security Patch Monitoring & Reporting Tool. It allows you to discover subdomains for a target domain and detect the technologies and versions used on each subdomain with pagination support.

## Key Features

### 1. **Subdomain Enumeration**
- Discovers subdomains using multiple methods:
  - **crt.sh**: Certificate Transparency logs
  - **subfinder**: External tool (if installed)
  - **DNS Brute Force**: Common subdomain names
- Stores subdomains in database to avoid re-enumeration
- Smart caching: Only enumerates once per domain

### 2. **Technology Detection**
- Detects web technologies and their versions:
  - **Server software**: Apache, Nginx, IIS
  - **CMS**: WordPress, Drupal, Joomla
  - **Programming languages**: PHP versions
  - **JavaScript frameworks**: React, Angular, Vue.js, jQuery
  - **CSS frameworks**: Bootstrap
  - **Other**: Headers, meta tags, and content analysis
- Confidence levels for each detection
- Paginated scanning: Process 10 subdomains at a time

### 3. **Pagination System**
- View subdomains 10 per page
- Navigate between pages easily
- Detect technologies page-by-page to avoid overwhelming the system
- Each page is independent

## How It Works

### Database Schema
Three new tables were added:

1. **domains**: Stores target domains and enumeration status
   ```sql
   - id: Primary key
   - domain: Unique domain name
   - subdomains_enumerated: Boolean flag
   - enumeration_date: When enumeration was completed
   ```

2. **subdomains**: Stores discovered subdomains
   ```sql
   - id: Primary key
   - domain_id: Foreign key to domains table
   - subdomain: Unique subdomain name
   - status: Current status (pending/scanned/error)
   - last_scanned: Last technology detection time
   ```

3. **technologies**: Stores detected technologies
   ```sql
   - id: Primary key
   - subdomain_id: Foreign key to subdomains table
   - tech_name: Name of the technology
   - tech_version: Version detected
   - confidence: Detection confidence level
   ```

### Workflow

#### Step 1: Enumerate Subdomains
1. User enters a target domain (e.g., `example.com`)
2. System checks if domain is already enumerated
3. If not enumerated:
   - Query crt.sh API for certificate transparency data
   - Run subfinder (if available)
   - Perform DNS brute force with common names
   - Save all unique subdomains to database
   - Mark domain as enumerated
4. If already enumerated:
   - Skip enumeration, load existing subdomains

#### Step 2: View Subdomains (Paginated)
1. System loads 10 subdomains for current page
2. Displays subdomain name, status, and technology count
3. User can navigate to next/previous pages
4. Only loads subdomains for the current page (efficient)

#### Step 3: Detect Technologies
1. User clicks "Detect Technologies (Current Page)"
2. System processes only the 10 subdomains on current page
3. For each subdomain:
   - Makes HTTP request
   - Analyzes headers, HTML content, JavaScript
   - Identifies technologies and versions
   - Saves to database
   - Updates last_scanned timestamp
4. Results are immediately displayed

#### Step 4: View Results
1. Each subdomain card shows:
   - Subdomain name
   - Scan status
   - Number of technologies detected
   - Button to load full technology details
2. Click "Load Technologies" to see detailed list

## API Endpoints

### 1. `POST /enumerate`
Enumerate subdomains for a domain.

**Request:**
```
Form Data:
  domain: example.com
```

**Response:**
```json
{
  "status": "success",
  "message": "Found and saved 25 subdomains",
  "domain": "example.com",
  "subdomain_count": 25
}
```

### 2. `GET /subdomains/<domain>?page=1&per_page=10`
Get paginated list of subdomains.

**Response:**
```json
{
  "subdomains": [
    {
      "id": 1,
      "subdomain": "www.example.com",
      "status": "pending",
      "last_scanned": null,
      "tech_count": 0
    }
  ],
  "page": 1,
  "per_page": 10,
  "total": 25,
  "total_pages": 3
}
```

### 3. `POST /detect_tech`
Detect technologies for subdomains on current page.

**Request:**
```json
{
  "domain": "example.com",
  "page": 1,
  "per_page": 10
}
```

**Response:**
```json
{
  "status": "success",
  "message": "Technology detection completed for page 1",
  "results": [
    {
      "subdomain": "www.example.com",
      "status": 200,
      "technologies": [
        {
          "name": "WordPress",
          "version": "6.2.0",
          "confidence": "High"
        }
      ]
    }
  ],
  "page": 1,
  "total_pages": 3
}
```

### 4. `GET /subdomain/<subdomain_id>/technologies`
Get all technologies detected for a specific subdomain.

**Response:**
```json
{
  "technologies": [
    {
      "tech_name": "WordPress",
      "tech_version": "6.2.0",
      "confidence": "High",
      "detected_at": "2025-01-08 12:30:45"
    }
  ]
}
```

## Usage Example

### Via Web Interface
1. Navigate to `http://127.0.0.1:5002/subdomain_scanner`
2. Enter domain name (e.g., `example.com`)
3. Click "Enumerate Subdomains"
4. Wait for enumeration to complete
5. View first page of subdomains (10 items)
6. Click "Detect Technologies (Current Page)"
7. View detected technologies
8. Navigate to next page and repeat technology detection

### Via API
```python
import requests

# Step 1: Enumerate subdomains
response = requests.post('http://127.0.0.1:5002/enumerate', 
                        data={'domain': 'example.com'})
print(response.json())

# Step 2: Get first page of subdomains
response = requests.get('http://127.0.0.1:5002/subdomains/example.com?page=1')
print(response.json())

# Step 3: Detect technologies for page 1
response = requests.post('http://127.0.0.1:5002/detect_tech',
                        json={'domain': 'example.com', 'page': 1, 'per_page': 10})
print(response.json())

# Step 4: Get technologies for specific subdomain
response = requests.get('http://127.0.0.1:5002/subdomain/1/technologies')
print(response.json())
```

## Module Documentation

### subdomain_enum.py
Contains functions for subdomain enumeration:
- `enumerate_subdomains_crtsh(domain)`: Uses crt.sh API
- `enumerate_subdomains_subfinder(domain)`: Uses subfinder tool
- `enumerate_subdomains_dns_brute(domain)`: DNS brute force
- `enumerate_all_subdomains(domain)`: Combines all methods

### tech_detect.py
Contains functions for technology detection:
- `detect_technologies(url)`: Main detection function
- `detect_wordpress_version()`: WordPress-specific detection
- `detect_drupal_version()`: Drupal-specific detection
- `detect_joomla_version()`: Joomla-specific detection

### database.py (New Functions)
Database helper functions:
- `save_domain(domain)`: Save or get domain
- `is_domain_enumerated(domain)`: Check enumeration status
- `mark_domain_enumerated(domain)`: Mark as enumerated
- `save_subdomain(domain_id, subdomain, status)`: Save subdomain
- `get_subdomains_paginated(domain, page, per_page)`: Get page of subdomains
- `save_technology(subdomain_id, tech_name, tech_version, confidence)`: Save technology
- `get_technologies_for_subdomain(subdomain_id)`: Get technologies
- `update_subdomain_scan_time(subdomain_id)`: Update scan timestamp

## Advantages

1. **Efficiency**: Only enumerate subdomains once
2. **Pagination**: Handle large numbers of subdomains gracefully
3. **Incremental**: Scan technologies page-by-page
4. **Persistent**: All data stored in database
5. **Flexible**: Can re-scan technologies at any time
6. **Comprehensive**: Multiple enumeration and detection methods

## Future Enhancements

1. Add more technology detection patterns
2. Integration with Wappalyzer API
3. Vulnerability scanning for detected technologies
4. Automatic version comparison with CVE database
5. Export results to CSV/JSON
6. Scheduled re-scanning of technologies
7. Notification system for outdated versions

## Troubleshooting

### No subdomains found
- Check if domain exists and is accessible
- Try installing subfinder: `go install -v github.com/projectdiscovery/subfinder/v2/cmd/subfinder@latest`
- Verify internet connection for crt.sh API

### Technology detection timeout
- Some websites may block automated requests
- Increase timeout in tech_detect.py
- Add delays between requests

### Database errors
- Run `python database.py` to reinitialize database
- Check file permissions on scan_history.db

## Dependencies

- dnspython: DNS resolution
- beautifulsoup4: HTML parsing
- requests: HTTP requests
- sqlite3: Database (built-in)

## Integration with Main Tool

This feature is designed to complement the existing vulnerability scanning:

1. Enumerate subdomains for a target domain
2. Detect technologies and versions on each subdomain
3. For each detected technology+version, run vulnerability scan
4. Generate comprehensive security reports

Example workflow:
```
Domain: example.com
  ├─ www.example.com (WordPress 5.8)
  │   └─ Scan for WordPress 5.8 vulnerabilities
  ├─ api.example.com (Node.js 14.17.0)
  │   └─ Scan for Node.js 14.17.0 vulnerabilities
  └─ admin.example.com (PHP 7.4.3)
      └─ Scan for PHP 7.4.3 vulnerabilities
```

This creates a comprehensive security assessment of the entire web infrastructure.
