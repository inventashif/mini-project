#!/usr/bin/env python3
"""
Subdomain enumeration module
"""
import requests
import dns.resolver
import subprocess
import json
from typing import List, Set

def enumerate_subdomains_crtsh(domain: str) -> Set[str]:
    """
    Enumerate subdomains using crt.sh certificate transparency logs
    """
    subdomains = set()
    try:
        url = f"https://crt.sh/?q=%.{domain}&output=json"
        response = requests.get(url, timeout=30)
        if response.status_code == 200:
            data = response.json()
            for entry in data:
                name = entry.get('name_value', '')
                if name:
                    # Handle wildcard and newline-separated entries
                    for subdomain in name.split('\n'):
                        subdomain = subdomain.strip().replace('*.', '')
                        if subdomain and subdomain.endswith(domain):
                            subdomains.add(subdomain)
        print(f"[crt.sh] Found {len(subdomains)} subdomains")
    except Exception as e:
        print(f"[crt.sh] Error: {e}")
    return subdomains

def enumerate_subdomains_subfinder(domain: str) -> Set[str]:
    """
    Enumerate subdomains using subfinder tool (if installed)
    """
    subdomains = set()
    try:
        result = subprocess.run(
            ['subfinder', '-d', domain, '-silent'],
            capture_output=True,
            text=True,
            timeout=60
        )
        if result.returncode == 0:
            for line in result.stdout.strip().split('\n'):
                subdomain = line.strip()
                if subdomain:
                    subdomains.add(subdomain)
        print(f"[subfinder] Found {len(subdomains)} subdomains")
    except FileNotFoundError:
        print("[subfinder] Tool not installed, skipping")
    except Exception as e:
        print(f"[subfinder] Error: {e}")
    return subdomains

def enumerate_subdomains_dns_brute(domain: str) -> Set[str]:
    """
    Simple DNS bruteforce with common subdomain names
    """
    subdomains = set()
    common_subdomains = [
        'www', 'mail', 'ftp', 'localhost', 'webmail', 'smtp', 'pop', 'ns1', 'ns2',
        'webdisk', 'ns', 'cpanel', 'whm', 'autodiscover', 'autoconfig', 'mobile',
        'api', 'dev', 'staging', 'test', 'admin', 'beta', 'blog', 'shop', 'store',
        'm', 'cdn', 'static', 'assets', 'images', 'img', 'vpn', 'remote', 'portal'
    ]
    
    resolver = dns.resolver.Resolver()
    resolver.timeout = 2
    resolver.lifetime = 2
    
    for sub in common_subdomains:
        try:
            subdomain = f"{sub}.{domain}"
            resolver.resolve(subdomain, 'A')
            subdomains.add(subdomain)
        except:
            pass
    
    print(f"[DNS Brute] Found {len(subdomains)} subdomains")
    return subdomains

def enumerate_all_subdomains(domain: str) -> List[str]:
    """
    Combine all enumeration methods to find subdomains
    """
    print(f"[ENUM] Starting subdomain enumeration for {domain}")
    
    all_subdomains = set()
    
    # Method 1: crt.sh
    all_subdomains.update(enumerate_subdomains_crtsh(domain))
    
    # Method 2: subfinder (if available)
    all_subdomains.update(enumerate_subdomains_subfinder(domain))
    
    # Method 3: DNS brute force
    all_subdomains.update(enumerate_subdomains_dns_brute(domain))
    
    # Add the main domain
    all_subdomains.add(domain)
    
    print(f"[ENUM] Total unique subdomains found: {len(all_subdomains)}")
    return sorted(list(all_subdomains))

if __name__ == "__main__":
    # Test
    domain = "example.com"
    subdomains = enumerate_all_subdomains(domain)
    for sub in subdomains:
        print(f"  - {sub}")
