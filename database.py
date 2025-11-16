# database.py
"""
Handles SQLite database for scan history and technology detection.
"""
import sqlite3
import json
from typing import Optional, List, Dict, Any, Union

def get_db_connection(db_path: str = 'scan_history.db') -> sqlite3.Connection:
    """Get a database connection with proper configuration."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys = ON')
    return conn

def init_db(db_path: str = 'scan_history.db') -> None:
    """Initialize the database with the latest schema."""
    with get_db_connection(db_path) as conn:
        c = conn.cursor()
        
        # Create tables
        c.execute('''
        CREATE TABLE IF NOT EXISTS groups (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )''')

        # Scans table to store scan results used by dashboard history/notifications
        c.execute('''
        CREATE TABLE IF NOT EXISTS scans (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            software_name TEXT,
            version TEXT,
            scan_date TEXT,
            cve_id TEXT,
            severity TEXT,
            patch_link TEXT,
            description TEXT,
            cve_description TEXT,
            ai_description TEXT,
            ai_status TEXT,
            explanation TEXT,
            recommendation TEXT,
            report_path TEXT,
            subdomain_tech_id INTEGER,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )''')
        
        # Target domains table for subdomain enumeration (separate from group domains)
        c.execute('''
        CREATE TABLE IF NOT EXISTS target_domains (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            domain TEXT UNIQUE NOT NULL,
            subdomains_enumerated INTEGER DEFAULT 0,
            enumeration_date TIMESTAMP,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )''')
        
        # Enum subdomains table to store enumerated subdomains
        c.execute('''
        CREATE TABLE IF NOT EXISTS enum_subdomains (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            domain_id INTEGER NOT NULL,
            subdomain TEXT UNIQUE NOT NULL,
            status TEXT,
            last_scanned TIMESTAMP,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (domain_id) REFERENCES target_domains(id) ON DELETE CASCADE
        )''')
        
        # Enum technologies table to store detected technologies
        c.execute('''
        CREATE TABLE IF NOT EXISTS enum_technologies (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            subdomain_id INTEGER NOT NULL,
            tech_name TEXT NOT NULL,
            tech_version TEXT,
            confidence TEXT,
            detected_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (subdomain_id) REFERENCES enum_subdomains(id) ON DELETE CASCADE
        )''')

        # Create users table if it does not exist (auth support)
        c.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE NOT NULL,
            name TEXT,
            password_hash TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )''')

        # Password reset tokens table
        c.execute('''
        CREATE TABLE IF NOT EXISTS password_resets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            token TEXT UNIQUE NOT NULL,
            expires_at TIMESTAMP NOT NULL,
            used INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
        )''')
        
        c.execute('''
        CREATE TABLE IF NOT EXISTS domains (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            group_id INTEGER NOT NULL,
            domain TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(group_id) REFERENCES groups(id) ON DELETE CASCADE
        )''')
        
        c.execute('''
        CREATE TABLE IF NOT EXISTS subdomains (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            domain_id INTEGER NOT NULL,
            subdomain TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(domain_id, subdomain),
            FOREIGN KEY(domain_id) REFERENCES domains(id) ON DELETE CASCADE
        )''')
        
        c.execute('''
        CREATE TABLE IF NOT EXISTS technologies (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL,
            category TEXT,
            description TEXT,
            website TEXT,
            cpe TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )''')
        
        c.execute('''
        CREATE TABLE IF NOT EXISTS subdomain_tech (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            subdomain_id INTEGER NOT NULL,
            technology_id INTEGER NOT NULL,
            version TEXT,
            confidence FLOAT,
            is_vulnerable BOOLEAN DEFAULT 0,
            metadata TEXT,
            last_seen TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            first_seen TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(subdomain_id) REFERENCES subdomains(id) ON DELETE CASCADE,
            FOREIGN KEY(technology_id) REFERENCES technologies(id) ON DELETE CASCADE,
            UNIQUE(subdomain_id, technology_id, version)
        )''')
        
        c.execute('''
        CREATE TABLE IF NOT EXISTS notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            message TEXT NOT NULL,
            severity TEXT,
            read INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            subdomain_tech_id INTEGER,
            FOREIGN KEY(subdomain_tech_id) REFERENCES subdomain_tech(id) ON DELETE SET NULL
        )''')
        
        c.execute('''
        CREATE TABLE IF NOT EXISTS settings (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            enable_notifications INTEGER DEFAULT 1,
            notification_email TEXT,
            retention_days INTEGER DEFAULT 90,
            dark_mode INTEGER DEFAULT 0,
            auto_refresh_interval INTEGER DEFAULT 300,
            group_mode_enabled INTEGER DEFAULT 0,
            schedule_unit TEXT DEFAULT 'day',
            schedule_every INTEGER DEFAULT 1
        )''')
        
        # Insert default settings if not exists
        c.execute('''
        INSERT OR IGNORE INTO settings (id) VALUES (1)
        ''')
        
        # --- Lightweight migrations for older databases ---
        def _ensure_column(table: str, col: str, decl: str):
            try:
                c.execute(f"PRAGMA table_info({table})")
                cols = [r[1] for r in c.fetchall()]
                if col not in cols:
                    c.execute(f"ALTER TABLE {table} ADD COLUMN {col} {decl}")
            except Exception:
                pass

        # Notifications: ensure 'read' column exists
        _ensure_column('notifications', 'read', 'INTEGER DEFAULT 0')

        # Technologies: ensure helpful metadata columns
        _ensure_column('technologies', 'category', 'TEXT')
        _ensure_column('technologies', 'website', 'TEXT')
        _ensure_column('technologies', 'cpe', 'TEXT')

        # Settings: ensure scheduler fields
        _ensure_column('settings', 'group_mode_enabled', 'INTEGER DEFAULT 0')
        _ensure_column('settings', 'schedule_unit', "TEXT DEFAULT 'day'")
        _ensure_column('settings', 'schedule_every', 'INTEGER DEFAULT 1')

        # Notifications: ensure fields used by UI
        _ensure_column('notifications', 'severity', 'TEXT')
        _ensure_column('notifications', 'cve_id', 'TEXT')
        _ensure_column('notifications', 'patch_link', 'TEXT')
        _ensure_column('notifications', 'software', 'TEXT')
        _ensure_column('notifications', 'version', 'TEXT')
        _ensure_column('notifications', 'subdomain_id', 'INTEGER')
        _ensure_column('notifications', 'subdomain_tech_id', 'INTEGER')

        # subdomain_tech: ensure extended columns used by detection
        _ensure_column('subdomain_tech', 'is_vulnerable', 'INTEGER DEFAULT 0')
        _ensure_column('subdomain_tech', 'version_confidence', 'TEXT')
        _ensure_column('subdomain_tech', 'vulnerability_details', 'TEXT')
        _ensure_column('subdomain_tech', 'last_detected_at', "TIMESTAMP DEFAULT (datetime('now'))")
        _ensure_column('subdomain_tech', 'first_detected_at', "TIMESTAMP DEFAULT (datetime('now'))")
        _ensure_column('subdomain_tech', 'detection_source', 'TEXT')
        _ensure_column('subdomain_tech', 'http_headers', 'TEXT')
        _ensure_column('subdomain_tech', 'http_status', 'INTEGER')
        _ensure_column('subdomain_tech', 'port', 'INTEGER')
        _ensure_column('subdomain_tech', 'protocol', 'TEXT')
        _ensure_column('subdomain_tech', 'cpe', 'TEXT')
        _ensure_column('subdomain_tech', 'confidence', 'INTEGER')
        _ensure_column('subdomain_tech', 'metadata', 'TEXT')

        # Technologies: ensure all expected columns exist
        _ensure_column('technologies', 'category', 'TEXT')
        _ensure_column('technologies', 'description', 'TEXT')
        _ensure_column('technologies', 'website', 'TEXT')
        _ensure_column('technologies', 'cpe', 'TEXT')
        _ensure_column('technologies', 'created_at', "TIMESTAMP DEFAULT CURRENT_TIMESTAMP")

        # Scans: ensure all expected columns exist
        _ensure_column('scans', 'software_name', 'TEXT')
        _ensure_column('scans', 'version', 'TEXT')
        _ensure_column('scans', 'scan_date', 'TEXT')
        _ensure_column('scans', 'cve_id', 'TEXT')
        _ensure_column('scans', 'severity', 'TEXT')
        _ensure_column('scans', 'patch_link', 'TEXT')
        _ensure_column('scans', 'description', 'TEXT')
        _ensure_column('scans', 'cve_description', 'TEXT')
        _ensure_column('scans', 'ai_description', 'TEXT')
        _ensure_column('scans', 'ai_status', 'TEXT')
        _ensure_column('scans', 'explanation', 'TEXT')
        _ensure_column('scans', 'recommendation', 'TEXT')
        _ensure_column('scans', 'report_path', 'TEXT')
        _ensure_column('scans', 'subdomain_tech_id', 'INTEGER')

        conn.commit()

def save_scan_result(scan_data: Dict[str, Any], db_path: str = 'scan_history.db') -> Optional[int]:
    """Save one scan finding row into scans table used by history/notifications."""
    try:
        with get_db_connection(db_path) as conn:
            c = conn.cursor()
            fields = [
                'software_name','version','scan_date','cve_id','severity','patch_link',
                'description','cve_description','ai_description','ai_status','explanation',
                'recommendation','report_path','subdomain_tech_id'
            ]
            values = [scan_data.get(k) for k in fields]
            c.execute('''
                INSERT INTO scans (
                    software_name, version, scan_date, cve_id, severity, patch_link,
                    description, cve_description, ai_description, ai_status, explanation,
                    recommendation, report_path, subdomain_tech_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', values)
            conn.commit()
            return c.lastrowid
    except Exception as e:
        print(f"Error saving scan result: {e}")
        return None

def get_settings(db_path='scan_history.db') -> dict:
    """
    Return the single settings row as a dict. Ensures defaults exist.
    """
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        c = conn.cursor()
        # Ensure row exists
        c.execute('INSERT OR IGNORE INTO settings (id) VALUES (1)')
        conn.commit()
        c.execute('SELECT * FROM settings WHERE id = 1')
        row = c.fetchone()
        return dict(row) if row else {}
    finally:
        conn.close()

def update_settings(group_mode_enabled: int, schedule_unit: str, schedule_every: int, db_path='scan_history.db') -> bool:
    """
    Update scheduler-related settings.
    """
    conn = sqlite3.connect(db_path)
    try:
        c = conn.cursor()
        c.execute(
            'UPDATE settings SET group_mode_enabled = ?, schedule_unit = ?, schedule_every = ? WHERE id = 1',
            (int(group_mode_enabled or 0), schedule_unit or 'day', int(schedule_every or 1))
        )
        conn.commit()
        return c.rowcount > 0
    finally:
        conn.close()

def update_user_password(user_id: int, new_password_hash: str, db_path='scan_history.db') -> bool:
    conn = sqlite3.connect(db_path)
    try:
        c = conn.cursor()
        c.execute('UPDATE users SET password_hash = ? WHERE id = ?', (new_password_hash, user_id))
        conn.commit()
        return c.rowcount > 0
    finally:
        conn.close()

def create_password_reset_token(user_id: int, token: str, expires_at_iso: str, db_path='scan_history.db') -> bool:
    conn = sqlite3.connect(db_path)
    try:
        c = conn.cursor()
        c.execute('INSERT INTO password_resets (user_id, token, expires_at, used, created_at) VALUES (?, ?, ?, 0, datetime("now"))', (user_id, token, expires_at_iso))
        conn.commit()
        return True
    except Exception:
        conn.rollback()
        return False
    finally:
        conn.close()

def get_password_reset_by_token(token: str, db_path='scan_history.db') -> Optional[dict]:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        c = conn.cursor()
        c.execute('SELECT * FROM password_resets WHERE token = ?', (token,))
        row = c.fetchone()
        return dict(row) if row else None
    finally:
        conn.close()

def mark_password_reset_used(token: str, db_path='scan_history.db') -> bool:
    conn = sqlite3.connect(db_path)
    try:
        c = conn.cursor()
        c.execute('UPDATE password_resets SET used = 1 WHERE token = ?', (token,))
        conn.commit()
        return c.rowcount > 0
    finally:
        conn.close()

def get_user_by_email(email: str, db_path='scan_history.db'):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        c = conn.cursor()
        c.execute('SELECT * FROM users WHERE email = ?', (email,))
        row = c.fetchone()
        return dict(row) if row else None
    finally:
        conn.close()

def get_user_by_id(user_id: int, db_path='scan_history.db'):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        c = conn.cursor()
        c.execute('SELECT * FROM users WHERE id = ?', (user_id,))
        row = c.fetchone()
        return dict(row) if row else None
    finally:
        conn.close()

def create_user(email: str, name: str, password_hash: str, db_path='scan_history.db'):
    conn = sqlite3.connect(db_path)
    try:
        c = conn.cursor()
        c.execute('INSERT INTO users (email, name, password_hash, created_at) VALUES (?, ?, ?, datetime("now"))', (email, name, password_hash))
        conn.commit()
        return c.lastrowid
    finally:
        conn.close()

def get_notification_by_id(notification_id: int, db_path='scan_history.db'):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        c = conn.cursor()
        c.execute('SELECT * FROM notifications WHERE id = ?', (notification_id,))
        row = c.fetchone()
        return dict(row) if row else None
    finally:
        conn.close()

def mark_notification_unread(notification_id: int, db_path='scan_history.db'):
    conn = sqlite3.connect(db_path)
    try:
        c = conn.cursor()
        c.execute('UPDATE notifications SET read = 0 WHERE id = ?', (notification_id,))
        conn.commit()
        return True
    finally:
        conn.close()

def list_all_subdomain_tech(db_path='scan_history.db'):
    """List all subdomain tech entries with joined labels."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        c = conn.cursor()
        c.execute('''
            SELECT st.id AS id,
                   t.name AS technology,
                   st.version AS version,
                   s.subdomain AS subdomain,
                   s.id AS subdomain_id,
                   d.domain AS domain,
                   d.group_id AS group_id
            FROM subdomain_tech st
            JOIN technologies t ON t.id = st.technology_id
            JOIN subdomains s ON s.id = st.subdomain_id
            JOIN domains d ON d.id = s.domain_id
            ORDER BY st.id DESC
        ''')
        return [dict(r) for r in c.fetchall()]
    finally:
        conn.close()

def count_unread_notifications(db_path='scan_history.db'):
    conn = sqlite3.connect(db_path)
    try:
        c = conn.cursor()
        c.execute('SELECT COUNT(*) FROM notifications WHERE read = 0')
        row = c.fetchone()
        return row[0] if row else 0
    finally:
        conn.close()

def get_subdomain_by_tech_id(subdomain_tech_id: int, db_path='scan_history.db'):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        c = conn.cursor()
        c.execute('''SELECT s.id AS subdomain_id, s.subdomain, d.domain, d.group_id
                     FROM subdomain_tech st
                     JOIN subdomains s ON s.id = st.subdomain_id
                     JOIN domains d ON d.id = s.domain_id
                     WHERE st.id = ?''', (subdomain_tech_id,))
        row = c.fetchone()
        return dict(row) if row else None
    finally:
        conn.close()

# Group CRUD and helpers
def create_group(name: str, db_path='scan_history.db'):
    conn = sqlite3.connect(db_path)
    try:
        c = conn.cursor()
        c.execute('INSERT INTO groups (name, created_at) VALUES (?, datetime("now"))', (name,))
        conn.commit()
        return c.lastrowid
    finally:
        conn.close()

def list_groups(db_path='scan_history.db'):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        c = conn.cursor()
        c.execute('SELECT * FROM groups ORDER BY id DESC')
        return [dict(r) for r in c.fetchall()]
    finally:
        conn.close()

def add_domain(group_id: int, domain: str, db_path='scan_history.db'):
    conn = sqlite3.connect(db_path)
    try:
        c = conn.cursor()
        c.execute('INSERT INTO domains (group_id, domain, created_at) VALUES (?, ?, datetime("now"))', (group_id, domain))
        conn.commit()
        return c.lastrowid
    finally:
        conn.close()

def list_domains(group_id: int, db_path='scan_history.db'):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        c = conn.cursor()
        c.execute('SELECT * FROM domains WHERE group_id = ? ORDER BY id DESC', (group_id,))
        return [dict(r) for r in c.fetchall()]
    finally:
        conn.close()

def add_subdomain(domain_id: int, subdomain: str, db_path='scan_history.db'):
    conn = sqlite3.connect(db_path)
    try:
        c = conn.cursor()
        c.execute('INSERT OR IGNORE INTO subdomains (domain_id, subdomain, created_at) VALUES (?, ?, datetime("now"))', (domain_id, subdomain))
        conn.commit()
        return c.lastrowid
    finally:
        conn.close()

def list_subdomains(domain_id: int, db_path='scan_history.db'):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        c = conn.cursor()
        c.execute('SELECT * FROM subdomains WHERE domain_id = ? ORDER BY id DESC', (domain_id,))
        return [dict(r) for r in c.fetchall()]
    finally:
        conn.close()

def ensure_technology(
    name: str, 
    category: str = None, 
    description: str = None,
    confidence: str = None,
    website: str = None,
    cpe: str = None,
    db_path='scan_history.db'
):
    """Ensure a technology exists in the database and return its ID with metadata."""
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    
    # Check if technology exists
    c.execute("SELECT id FROM technologies WHERE name = ?", (name,))
    existing = c.fetchone()
    
    if existing:
        tech_id = existing[0]
        # Update existing technology with any new metadata
        # First check which columns exist
        c.execute("PRAGMA table_info(technologies)")
        columns = [col[1] for col in c.fetchall()]
        
        update_fields = []
        params = []
        
        if 'category' in columns and category is not None:
            update_fields.append("category = ?")
            params.append(category)
        if 'description' in columns and description is not None:
            update_fields.append("description = ?")
            params.append(description)
        if 'confidence' in columns and confidence is not None:
            update_fields.append("confidence = ?")
            params.append(confidence)
        if 'website' in columns and website is not None:
            update_fields.append("website = ?")
            params.append(website)
        if 'cpe' in columns and cpe is not None:
            update_fields.append("cpe = ?")
            params.append(cpe)
            
        if update_fields:
            update_sql = f"UPDATE technologies SET {', '.join(update_fields)} WHERE id = ?"
            params.append(tech_id)
            c.execute(update_sql, params)
    else:
        # Insert new technology
        # Check which columns exist in the technologies table
        c.execute("PRAGMA table_info(technologies)")
        columns = [col[1] for col in c.fetchall()]
        
        # Build INSERT statement based on available columns
        insert_cols = ['name']
        insert_vals = [name]
        
        if 'category' in columns and category is not None:
            insert_cols.append('category')
            insert_vals.append(category)
        if 'description' in columns and description is not None:
            insert_cols.append('description')
            insert_vals.append(description)
        if 'confidence' in columns and confidence is not None:
            insert_cols.append('confidence')
            insert_vals.append(confidence)
        if 'website' in columns and website is not None:
            insert_cols.append('website')
            insert_vals.append(website)
        if 'cpe' in columns and cpe is not None:
            insert_cols.append('cpe')
            insert_vals.append(cpe)
        if 'created_at' in columns:
            insert_cols.append('created_at')
            insert_vals.append(None)  # Will use DEFAULT
        
        placeholders = ', '.join(['?' if col != 'created_at' else "datetime('now')" for col in insert_cols])
        insert_vals = [v for i, v in enumerate(insert_vals) if insert_cols[i] != 'created_at']
        
        insert_sql = f'''
            INSERT INTO technologies ({', '.join(insert_cols)})
            VALUES ({placeholders})
        '''
        
        c.execute(insert_sql, insert_vals)
        tech_id = c.lastrowid
    
    conn.commit()
    conn.close()
    return tech_id

def add_subdomain_tech(
    subdomain_id: int, 
    tech_name: str, 
    version: str = None,
    source: str = 'automated',
    version_confidence: str = None,
    is_vulnerable: bool = False,
    vulnerability_details: str = None,
    http_headers: dict = None,
    http_status: int = None,
    port: int = None,
    protocol: str = None,
    cpe: str = None,
    confidence: int = None,
    metadata: dict = None,
    db_path='scan_history.db'
):
    """
    Add or update a technology detection for a subdomain with detailed metadata.
    
    Args:
        subdomain_id: ID of the subdomain
        tech_name: Name of the technology
        version: Version of the technology (optional)
        source: Source of the detection (e.g., 'httpx', 'nmap', 'wappalyzer')
        version_confidence: Confidence level of the version detection
        is_vulnerable: Whether the technology is vulnerable
        vulnerability_details: JSON string with vulnerability details
        http_headers: Dictionary of HTTP headers from the detection
        http_status: HTTP status code from the detection
        port: Port number where the technology was detected
        protocol: Protocol used (e.g., 'http', 'https', 'tcp')
        cpe: CPE identifier if available
        confidence: Confidence score (0-100)
        metadata: Additional metadata as a dictionary
        
    Returns:
        ID of the subdomain_tech record, or None if failed
    """
    # Ensure the technology exists and get its ID
    tech_id = ensure_technology(
        name=tech_name,
        db_path=db_path
    )
    
    # Prepare metadata
    headers_json = json.dumps(http_headers) if http_headers else None
    metadata_json = json.dumps(metadata) if metadata else None
    
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    
    try:
        # Check if this exact detection already exists
        query = '''
            SELECT id FROM subdomain_tech 
            WHERE subdomain_id = ? 
            AND technology_id = ? 
            AND (version IS ? OR version = ?)
            AND (port IS ? OR port = ?)
            AND (protocol IS ? OR protocol = ?)
        '''
        c.execute(query, (
            subdomain_id, tech_id, 
            version, version,
            port, port,
            protocol, protocol
        ))
        existing = c.fetchone()
        
        if existing:
            # Update existing record
            query = '''
                UPDATE subdomain_tech SET
                    version = COALESCE(?, version),
                    version_confidence = COALESCE(?, version_confidence),
                    is_vulnerable = COALESCE(?, is_vulnerable),
                    vulnerability_details = COALESCE(?, vulnerability_details),
                    last_detected_at = datetime('now'),
                    detection_source = ?,
                    http_headers = COALESCE(?, http_headers),
                    http_status = COALESCE(?, http_status),
                    port = COALESCE(?, port),
                    protocol = COALESCE(?, protocol),
                    cpe = COALESCE(?, cpe),
                    confidence = COALESCE(?, confidence),
                    metadata = COALESCE(?, metadata)
                WHERE id = ?
            '''
            c.execute(query, (
                version,
                version_confidence,
                1 if is_vulnerable else 0,
                vulnerability_details,
                source,
                headers_json,
                http_status,
                port,
                protocol,
                cpe,
                confidence,
                metadata_json,
                existing[0]
            ))
            tech_id = existing[0]
        else:
            # Insert new record
            query = '''
                INSERT INTO subdomain_tech (
                    subdomain_id, technology_id, version, version_confidence,
                    is_vulnerable, vulnerability_details, last_detected_at,
                    first_detected_at, detection_source, http_headers, http_status,
                    port, protocol, cpe, confidence, metadata
                ) VALUES (?, ?, ?, ?, ?, ?, datetime('now'), datetime('now'), ?, ?, ?, ?, ?, ?, ?, ?)
            '''
            c.execute(query, (
                subdomain_id, tech_id, version, version_confidence,
                1 if is_vulnerable else 0, vulnerability_details,
                source, headers_json, http_status,
                port, protocol, cpe, confidence, metadata_json
            ))
            tech_id = c.lastrowid
        
        conn.commit()
        return tech_id
    except Exception as e:
        print(f"Error in add_subdomain_tech: {str(e)}")
        conn.rollback()
        return None
    finally:
        conn.close()

def list_subdomain_tech(subdomain_id: int, db_path='scan_history.db'):
    """
    List all technologies detected for a subdomain with detailed information.
    
    Args:
        subdomain_id: ID of the subdomain
        db_path: Path to the database file
        
    Returns:
        List of dictionaries containing technology details
    """
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        c = conn.cursor()
        c.execute('''
            SELECT 
                st.id,
                st.subdomain_id,
                st.technology_id,
                t.name as technology,
                t.category as technology_category,
                st.version,
                st.version_confidence,
                st.is_vulnerable,
                st.vulnerability_details,
                st.last_detected_at,
                st.first_detected_at,
                st.detection_source,
                st.http_headers,
                st.http_status,
                st.port,
                st.protocol,
                st.cpe,
                st.confidence,
                st.metadata,
                d.domain as parent_domain,
                s.subdomain
            FROM subdomain_tech st
            JOIN technologies t ON st.technology_id = t.id
            JOIN subdomains s ON st.subdomain_id = s.id
            JOIN domains d ON s.domain_id = d.id
            WHERE st.subdomain_id = ?
            ORDER BY st.last_detected_at DESC, t.name, st.version
        ''', (subdomain_id,))
        
        results = []
        for row in c.fetchall():
            row_dict = dict(row)
            # Parse JSON fields
            if row_dict.get('http_headers'):
                try:
                    row_dict['http_headers'] = json.loads(row_dict['http_headers'])
                except (json.JSONDecodeError, TypeError):
                    pass
            if row_dict.get('metadata'):
                try:
                    row_dict['metadata'] = json.loads(row_dict['metadata'])
                except (json.JSONDecodeError, TypeError):
                    pass
            if row_dict.get('vulnerability_details'):
                try:
                    row_dict['vulnerability_details'] = json.loads(row_dict['vulnerability_details'])
                except (json.JSONDecodeError, TypeError):
                    pass
            
            # Add some useful derived fields
            row_dict['is_vulnerable'] = bool(row_dict.get('is_vulnerable', 0))
            row_dict['url'] = (
                f"{row_dict['protocol'] or 'http'}://"
                f"{row_dict['subdomain']}"
                f"{':' + str(row_dict['port']) if row_dict.get('port') else ''}"
            )
            
            results.append(row_dict)
            
        return results
    except Exception as e:
        print(f"Error listing subdomain tech: {str(e)}")
        return []
    finally:
        conn.close()

def create_notification(
    title: str, 
    message: str, 
    cve_id: str = '', 
    patch_link: str = '', 
    software: str = '', 
    version: str = '', 
    subdomain_id: Optional[int] = None,
    subdomain_tech_id: Optional[int] = None,
    severity: str = 'info',
    db_path='scan_history.db'
):
    """
    Create a new notification in the database.
    
    Args:
        title: Notification title
        message: Detailed notification message
        cve_id: Related CVE ID (if any)
        patch_link: Link to patch or more information
        software: Name of the affected software
        version: Version of the affected software
        subdomain_id: ID of the related subdomain (if any)
        subdomain_tech_id: ID of the related subdomain technology (if any)
        severity: Severity level ('info', 'low', 'medium', 'high', 'critical')
        db_path: Path to the database file
        
    Returns:
        ID of the created notification, or None if failed
    """
    conn = sqlite3.connect(db_path)
    try:
        c = conn.cursor()
        c.execute('''
            INSERT INTO notifications (
                created_at, title, message, cve_id, patch_link, 
                software, version, subdomain_id, subdomain_tech_id, severity, read
            ) VALUES (
                datetime('now'), ?, ?, ?, ?, ?, ?, ?, ?, ?, 0
            )
        ''', (
            title, message, cve_id, patch_link, 
            software, version, subdomain_id, subdomain_tech_id, severity
        ))
        conn.commit()
        return c.lastrowid
    except Exception as e:
        print(f"Error creating notification: {str(e)}")
        conn.rollback()
        return None
    finally:
        conn.close()

def list_notifications(
    include_read: bool = True, 
    limit: int = 100,
    min_severity: str = None,
    subdomain_id: int = None,
    db_path='scan_history.db'
):
    """
    List notifications with optional filtering.
    
    Args:
        include_read: Whether to include read notifications
        limit: Maximum number of notifications to return
        min_severity: Minimum severity level to include ('info', 'low', 'medium', 'high', 'critical')
        subdomain_id: Filter by subdomain ID
        db_path: Path to the database file
        
    Returns:
        List of notification dictionaries with additional context
    """
    severity_order = {
        'critical': 4,
        'high': 3,
        'medium': 2,
        'low': 1,
        'info': 0
    }
    
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        c = conn.cursor()
        
        # Base query with joins to get related information
        query = '''
            SELECT 
                n.*,
                s.subdomain,
                d.domain as parent_domain,
                st.technology_name,
                st.technology_category,
                st.version as tech_version
            FROM notifications n
            LEFT JOIN subdomains s ON n.subdomain_id = s.id
            LEFT JOIN domains d ON s.domain_id = d.id
            LEFT JOIN (
                SELECT 
                    st.id as st_id,
                    t.name as technology_name,
                    t.category as technology_category,
                    st.version
                FROM subdomain_tech st
                JOIN technologies t ON st.technology_id = t.id
            ) st ON n.subdomain_tech_id = st.st_id
            WHERE 1=1
        '''
        
        params = []
        
        # Apply filters
        if not include_read:
            query += ' AND n.read = 0'
            
        if min_severity and min_severity.lower() in severity_order:
            min_level = severity_order[min_severity.lower()]
            severity_conditions = []
            for sev, level in severity_order.items():
                if level >= min_level:
                    severity_conditions.append(f"n.severity = '{sev}'")
            if severity_conditions:
                query += ' AND (' + ' OR '.join(severity_conditions) + ')'
                
        if subdomain_id is not None:
            query += ' AND n.subdomain_id = ?'
            params.append(subdomain_id)
        
        # Add sorting and limit
        query += ' ORDER BY n.read ASC, n.id DESC LIMIT ?'
        params.append(limit)
        
        c.execute(query, params)
        
        # Process results
        notifications = []
        for row in c.fetchall():
            notification = dict(row)
            
            # Add a human-readable time
            if notification.get('created_at'):
                from datetime import datetime, timezone
                try:
                    created = datetime.fromisoformat(notification['created_at'].replace('Z', '+00:00'))
                    now = datetime.now(timezone.utc)
                    delta = now - created.replace(tzinfo=timezone.utc) if created.tzinfo else now - created
                    
                    if delta.days > 0:
                        notification['time_ago'] = f"{delta.days}d ago"
                    elif delta.seconds >= 3600:
                        hours = delta.seconds // 3600
                        notification['time_ago'] = f"{hours}h ago"
                    elif delta.seconds >= 60:
                        minutes = delta.seconds // 60
                        notification['time_ago'] = f"{minutes}m ago"
                    else:
                        notification['time_ago'] = "Just now"
                except (ValueError, TypeError):
                    notification['time_ago'] = ''
            
            # Add a context URL if possible
            if notification.get('subdomain') and notification.get('parent_domain'):
                notification['context_url'] = f"https://{notification['subdomain']}.{notification['parent_domain']}"
            
            notifications.append(notification)
        
        return notifications
    except Exception as e:
        print(f"Error listing notifications: {str(e)}")
        return []
    finally:
        conn.close()

def mark_notification_read(
    notification_id: Optional[Union[int, List[int]]] = None,
    all_notifications: bool = False,
    db_path='scan_history.db'
) -> bool:
    """
    Mark one or more notifications as read.
    
    Args:
        notification_id: Single notification ID or list of notification IDs to mark as read
        all_notifications: If True, mark all notifications as read (overrides notification_id)
        db_path: Path to the database file
        
    Returns:
        bool: True if the operation was successful, False otherwise
    """
    if not all_notifications and not notification_id:
        return False
        
    conn = sqlite3.connect(db_path)
    try:
        c = conn.cursor()
        
        if all_notifications:
            c.execute('UPDATE notifications SET read = 1 WHERE read = 0')
        elif isinstance(notification_id, list):
            if not notification_id:
                return False
            placeholders = ','.join(['?'] * len(notification_id))
            c.execute(f'UPDATE notifications SET read = 1 WHERE id IN ({placeholders})', notification_id)
        else:
            c.execute('UPDATE notifications SET read = 1 WHERE id = ?', (notification_id,))
            
        conn.commit()
        return c.rowcount > 0
    except Exception as e:
        print(f"Error marking notifications as read: {str(e)}")
        conn.rollback()
        return False
    finally:
        conn.close()

def get_scan_group_by_id(scan_id: int, db_path='scan_history.db'):
    """
    Given a scan row id, fetch all rows that belong to the same report (grouped by report_path).
    
    Args:
        scan_id: The ID of the scan to find related scans for
        db_path: Path to the database file
        
    Returns:
        List of dictionaries containing scan data for all related scans
    """
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        c = conn.cursor()
        # First get the report_path for the given scan_id
        c.execute('SELECT report_path FROM scans WHERE id = ?', (scan_id,))
        row = c.fetchone()
        if not row or not row[0]:
            return []
            
        report_path = row[0]
        # Get all scans with the same report_path
        c.execute('''
            SELECT * 
            FROM scans 
            WHERE report_path = ? 
            ORDER BY id ASC
        ''', (report_path,))
        
        return [dict(r) for r in c.fetchall()]
    except Exception as e:
        print(f"Error getting scan group: {e}")
        return []
    finally:
        conn.close()

def get_scans_by_report_path(report_path: str, db_path='scan_history.db'):
    """Fetch all rows for a given report_path."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        c = conn.cursor()
        c.execute('SELECT * FROM scans WHERE report_path = ? ORDER BY id ASC', (report_path,))
        rows = c.fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()

def get_scan_history(db_path='scan_history.db'):
    """Retrieve all scan history rows as a list of dicts (most recent first)."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        c = conn.cursor()
        c.execute('SELECT * FROM scans ORDER BY id DESC')
        rows = c.fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()

def get_grouped_history(db_path='scan_history.db'):
    """Retrieve one row per scan (grouped by report_path) with counts.
    Returns: list of dicts with keys: id (representative), software_name, version, scan_date,
    report_path, total_count, affected_count
    """
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        c = conn.cursor()
        # Use MAX(id) as representative id (latest row in the group)
        c.execute('''
            SELECT 
                MAX(id) AS id,
                report_path,
                MAX(software_name) AS software_name,
                MAX(version) AS version,
                MAX(scan_date) AS scan_date,
                COUNT(*) AS total_count,
                SUM(CASE WHEN LOWER(COALESCE(ai_status, '')) = 'yes' THEN 1 ELSE 0 END) AS affected_count
            FROM scans
            GROUP BY report_path
            ORDER BY MAX(id) DESC
        ''')
        rows = c.fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()

def get_scan_by_id(scan_id: int, db_path='scan_history.db'):
    """Retrieve a single scan row by its ID as a dict, or None if not found."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        c = conn.cursor()
        c.execute('SELECT * FROM scans WHERE id = ?', (scan_id,))
        row = c.fetchone()
        return dict(row) if row else None
    finally:
        conn.close()

# ===== SUBDOMAIN AND TECHNOLOGY DETECTION FUNCTIONS =====

def save_domain(domain: str, db_path='scan_history.db') -> int:
    """Save or get existing domain, return domain_id"""
    conn = sqlite3.connect(db_path)
    try:
        c = conn.cursor()
        c.execute('SELECT id FROM target_domains WHERE domain = ?', (domain,))
        row = c.fetchone()
        if row:
            return row[0]
        c.execute('INSERT INTO target_domains (domain) VALUES (?)', (domain,))
        conn.commit()
        return c.lastrowid
    finally:
        conn.close()

def is_domain_enumerated(domain: str, db_path='scan_history.db') -> bool:
    """Check if subdomains have already been enumerated for this domain"""
    conn = sqlite3.connect(db_path)
    try:
        c = conn.cursor()
        c.execute('SELECT subdomains_enumerated FROM target_domains WHERE domain = ?', (domain,))
        row = c.fetchone()
        return bool(row and row[0] == 1) if row else False
    finally:
        conn.close()

def mark_domain_enumerated(domain: str, db_path='scan_history.db'):
    """Mark domain as enumerated"""
    conn = sqlite3.connect(db_path)
    try:
        c = conn.cursor()
        c.execute('''UPDATE target_domains 
                     SET subdomains_enumerated = 1, 
                         enumeration_date = CURRENT_TIMESTAMP 
                     WHERE domain = ?''', (domain,))
        conn.commit()
    finally:
        conn.close()

def save_subdomain(domain_id: int, subdomain: str, status: str = 'pending', db_path='scan_history.db') -> int:
    """Save subdomain and return subdomain_id"""
    conn = sqlite3.connect(db_path)
    try:
        c = conn.cursor()
        # Check if subdomain already exists
        c.execute('SELECT id FROM enum_subdomains WHERE subdomain = ?', (subdomain,))
        row = c.fetchone()
        if row:
            return row[0]
        c.execute('''INSERT INTO enum_subdomains (domain_id, subdomain, status) 
                     VALUES (?, ?, ?)''', (domain_id, subdomain, status))
        conn.commit()
        return c.lastrowid
    finally:
        conn.close()

def get_subdomains_paginated(domain: str, page: int = 1, per_page: int = 10, db_path='scan_history.db'):
    """Get paginated subdomains for a domain"""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        c = conn.cursor()
        offset = (page - 1) * per_page
        
        c.execute('''
            SELECT s.id, s.subdomain, s.status, s.last_scanned, 
                   COUNT(t.id) as tech_count
            FROM enum_subdomains s
            LEFT JOIN target_domains d ON s.domain_id = d.id
            LEFT JOIN enum_technologies t ON s.id = t.subdomain_id
            WHERE d.domain = ?
            GROUP BY s.id
            ORDER BY s.id
            LIMIT ? OFFSET ?
        ''', (domain, per_page, offset))
        
        subdomains = [dict(row) for row in c.fetchall()]
        
        # Get total count
        c.execute('''
            SELECT COUNT(*) FROM enum_subdomains s
            JOIN target_domains d ON s.domain_id = d.id
            WHERE d.domain = ?
        ''', (domain,))
        total = c.fetchone()[0]
        
        return {
            'subdomains': subdomains,
            'page': page,
            'per_page': per_page,
            'total': total,
            'total_pages': (total + per_page - 1) // per_page
        }
    finally:
        conn.close()

def save_technology(subdomain_id: int, tech_name: str, tech_version: str, confidence: str = 'Medium', db_path='scan_history.db'):
    """Save detected technology for a subdomain"""
    conn = sqlite3.connect(db_path)
    try:
        c = conn.cursor()
        c.execute('''INSERT INTO enum_technologies (subdomain_id, tech_name, tech_version, confidence) 
                     VALUES (?, ?, ?, ?)''', (subdomain_id, tech_name, tech_version, confidence))
        conn.commit()
    finally:
        conn.close()

def get_technologies_for_subdomain(subdomain_id: int, db_path='scan_history.db'):
    """Get all technologies detected for a subdomain"""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        c = conn.cursor()
        c.execute('''SELECT tech_name, tech_version, confidence, detected_at 
                     FROM enum_technologies 
                     WHERE subdomain_id = ?
                     ORDER BY detected_at DESC''', (subdomain_id,))
        return [dict(row) for row in c.fetchall()]
    finally:
        conn.close()

def update_subdomain_scan_time(subdomain_id: int, db_path='scan_history.db'):
    """Update the last_scanned timestamp for a subdomain"""
    conn = sqlite3.connect(db_path)
    try:
        c = conn.cursor()
        c.execute('''UPDATE enum_subdomains 
                     SET last_scanned = CURRENT_TIMESTAMP 
                     WHERE id = ?''', (subdomain_id,))
        conn.commit()
    finally:
        conn.close()

def get_subdomain_by_name(subdomain: str, db_path='scan_history.db'):
    """Get subdomain info by name"""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        c = conn.cursor()
        c.execute('SELECT * FROM enum_subdomains WHERE subdomain = ?', (subdomain,))
        row = c.fetchone()
        return dict(row) if row else None
    finally:
        conn.close()
