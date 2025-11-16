#!/usr/bin/env python3
"""
Technology detection module - detects technologies and versions on web applications
"""
import requests
import re
from bs4 import BeautifulSoup
from typing import Dict, List
import json

def detect_technologies(url: str) -> Dict:
    """
    Detect technologies and versions used by a website
    """
    technologies = {
        'subdomain': url,
        'status': 'Unknown',
        'technologies': []
    }
    
    try:
        # Add protocol if missing
        if not url.startswith('http'):
            url = f"http://{url}"
        
        # Make request with timeout
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        }
        response = requests.get(url, headers=headers, timeout=10, verify=False, allow_redirects=True)
        technologies['status'] = response.status_code
        
        # Check headers for technology information
        headers_lower = {k.lower(): v for k, v in response.headers.items()}
        
        # Server detection
        if 'server' in headers_lower:
            server = headers_lower['server']
            technologies['technologies'].append({
                'name': 'Server',
                'version': server,
                'confidence': 'High'
            })
        
        # X-Powered-By detection
        if 'x-powered-by' in headers_lower:
            powered_by = headers_lower['x-powered-by']
            technologies['technologies'].append({
                'name': 'X-Powered-By',
                'version': powered_by,
                'confidence': 'High'
            })
        
        # Parse HTML content
        soup = BeautifulSoup(response.text, 'html.parser')
        
        # WordPress detection
        if 'wp-content' in response.text or 'wp-includes' in response.text:
            # Try to detect WordPress version
            version = detect_wordpress_version(soup, response.text)
            technologies['technologies'].append({
                'name': 'WordPress',
                'version': version or 'Unknown',
                'confidence': 'High'
            })
        
        # jQuery detection
        jquery_pattern = re.search(r'jquery[/-](\d+\.\d+\.\d+)', response.text, re.IGNORECASE)
        if jquery_pattern:
            technologies['technologies'].append({
                'name': 'jQuery',
                'version': jquery_pattern.group(1),
                'confidence': 'High'
            })
        
        # React detection
        if 'react' in response.text.lower() or '__REACT' in response.text:
            react_version = re.search(r'react[/@](\d+\.\d+\.\d+)', response.text, re.IGNORECASE)
            technologies['technologies'].append({
                'name': 'React',
                'version': react_version.group(1) if react_version else 'Unknown',
                'confidence': 'Medium'
            })
        
        # Angular detection
        if 'ng-version' in response.text or 'angular' in response.text.lower():
            ng_version = re.search(r'ng-version["\s:=]+(\d+\.\d+\.\d+)', response.text, re.IGNORECASE)
            technologies['technologies'].append({
                'name': 'Angular',
                'version': ng_version.group(1) if ng_version else 'Unknown',
                'confidence': 'Medium'
            })
        
        # Vue.js detection
        if 'vue' in response.text.lower() or '__VUE__' in response.text:
            vue_version = re.search(r'vue[/@](\d+\.\d+\.\d+)', response.text, re.IGNORECASE)
            technologies['technologies'].append({
                'name': 'Vue.js',
                'version': vue_version.group(1) if vue_version else 'Unknown',
                'confidence': 'Medium'
            })
        
        # Bootstrap detection
        bootstrap_pattern = re.search(r'bootstrap[/-](\d+\.\d+\.\d+)', response.text, re.IGNORECASE)
        if bootstrap_pattern:
            technologies['technologies'].append({
                'name': 'Bootstrap',
                'version': bootstrap_pattern.group(1),
                'confidence': 'High'
            })
        
        # PHP detection
        if 'x-powered-by' in headers_lower and 'php' in headers_lower['x-powered-by'].lower():
            php_version = re.search(r'php/(\d+\.\d+\.\d+)', headers_lower['x-powered-by'], re.IGNORECASE)
            technologies['technologies'].append({
                'name': 'PHP',
                'version': php_version.group(1) if php_version else 'Unknown',
                'confidence': 'High'
            })
        
        # Apache detection
        if 'server' in headers_lower and 'apache' in headers_lower['server'].lower():
            apache_version = re.search(r'apache/(\d+\.\d+\.\d+)', headers_lower['server'], re.IGNORECASE)
            technologies['technologies'].append({
                'name': 'Apache',
                'version': apache_version.group(1) if apache_version else 'Unknown',
                'confidence': 'High'
            })
        
        # Nginx detection
        if 'server' in headers_lower and 'nginx' in headers_lower['server'].lower():
            nginx_version = re.search(r'nginx/(\d+\.\d+\.\d+)', headers_lower['server'], re.IGNORECASE)
            technologies['technologies'].append({
                'name': 'Nginx',
                'version': nginx_version.group(1) if nginx_version else 'Unknown',
                'confidence': 'High'
            })
        
        # Drupal detection
        if 'drupal' in response.text.lower():
            drupal_version = detect_drupal_version(soup, response.text)
            technologies['technologies'].append({
                'name': 'Drupal',
                'version': drupal_version or 'Unknown',
                'confidence': 'Medium'
            })
        
        # Joomla detection
        if 'joomla' in response.text.lower() or '/components/com_' in response.text:
            joomla_version = detect_joomla_version(soup, response.text)
            technologies['technologies'].append({
                'name': 'Joomla',
                'version': joomla_version or 'Unknown',
                'confidence': 'Medium'
            })
        
        print(f"[TECH] {url}: Found {len(technologies['technologies'])} technologies")
        
    except requests.exceptions.Timeout:
        technologies['status'] = 'Timeout'
        print(f"[TECH] {url}: Timeout")
    except requests.exceptions.ConnectionError:
        technologies['status'] = 'Connection Error'
        print(f"[TECH] {url}: Connection Error")
    except Exception as e:
        technologies['status'] = f'Error: {str(e)}'
        print(f"[TECH] {url}: Error - {e}")
    
    return technologies

def detect_wordpress_version(soup, html_content):
    """Detect WordPress version"""
    # Check meta generator tag
    meta_gen = soup.find('meta', {'name': 'generator'})
    if meta_gen and 'WordPress' in meta_gen.get('content', ''):
        version_match = re.search(r'WordPress (\d+\.\d+\.?\d*)', meta_gen['content'])
        if version_match:
            return version_match.group(1)
    
    # Check readme.html
    version_match = re.search(r'wp-includes/js/.*?ver=(\d+\.\d+\.?\d*)', html_content)
    if version_match:
        return version_match.group(1)
    
    return None

def detect_drupal_version(soup, html_content):
    """Detect Drupal version"""
    # Check meta generator tag
    meta_gen = soup.find('meta', {'name': 'Generator'})
    if meta_gen and 'Drupal' in meta_gen.get('content', ''):
        version_match = re.search(r'Drupal (\d+)', meta_gen['content'])
        if version_match:
            return version_match.group(1)
    
    # Check CHANGELOG.txt
    version_match = re.search(r'Drupal (\d+\.\d+\.?\d*)', html_content)
    if version_match:
        return version_match.group(1)
    
    return None

def detect_joomla_version(soup, html_content):
    """Detect Joomla version"""
    # Check meta generator tag
    meta_gen = soup.find('meta', {'name': 'generator'})
    if meta_gen and 'Joomla' in meta_gen.get('content', ''):
        version_match = re.search(r'Joomla! (\d+\.\d+\.?\d*)', meta_gen['content'])
        if version_match:
            return version_match.group(1)
    
    return None

if __name__ == "__main__":
    # Test
    test_url = "wordpress.com"
    result = detect_technologies(test_url)
    print(json.dumps(result, indent=2))
