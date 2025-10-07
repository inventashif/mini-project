import os
import shutil
import subprocess
import requests
import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import urlparse
from typing import List, Dict, Any
from shlex import quote as shlex_quote
import traceback

def run_command(cmd, timeout=30):
    """Run a shell command with timeout and return output lines."""
    try:
        result = subprocess.run(
            cmd,
            shell=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=timeout
        )
        if result.returncode == 0:
            return result.stdout.splitlines()
        return []
    except (subprocess.SubprocessError, subprocess.TimeoutExpired):
        return []

def crtsh_scrape(domain):
    try:
        print("  → Gathering from crt.sh...")
        response = requests.get(f"https://crt.sh/?q=%25.{domain}&output=json", timeout=10)
        json_data = response.json()
        subdomains = set()
        for entry in json_data:
            name_value = entry.get("name_value")
            if name_value:
                subdomains.update(name_value.splitlines())
        return list(subdomains)
    except Exception as e:
        print(f"[!] crt.sh scrape failed: {e}")
        return []

def gather_subdomains(domain, max_workers=5):
    """Gather subdomains using multiple tools in parallel."""
    print(f"\n[+] Gathering subdomains for: {domain}")
    results = set()
    
    def run_tool(tool_name, cmd):
        print(f"  → Running {tool_name}...")
        try:
            output = run_command(cmd)
            print(f"  ✓ {tool_name} found {len(output)} subdomains")
            return output
        except Exception as e:
            print(f"  ✗ {tool_name} failed: {str(e)}")
            return []
    
    # Define tools and their commands
    tools = [
        ("assetfinder", f"assetfinder --subs-only {domain}"),
        ("subfinder", f"subfinder -silent -d {domain}"),
        ("amass", f"amass enum -passive -norecursive -noalts -d {domain}"),
        ("crt.sh", lambda: [s for s in crtsh_scrape(domain) if s])
    ]
    
    # Run tools in parallel
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = []
        for tool_name, cmd in tools:
            if callable(cmd):
                futures.append(executor.submit(cmd))
            else:
                futures.append(executor.submit(run_tool, tool_name, cmd))
        
        for future in as_completed(futures):
            try:
                results.update(future.result())
            except Exception as e:
                print(f"Error in subdomain gathering: {e}")
    
    # Clean and sort results
    clean_subs = sorted({
        sub.strip().lower().lstrip("*.")
        for sub in results
        if sub and domain in sub
    })
    
    print(f"\n[+] Found {len(clean_subs)} unique subdomains for {domain}")
    return clean_subs

def detect_technologies(subdomains, output_path, max_workers=10):
    """Detect technologies used by subdomains using various tools."""
    print("\n[+] Detecting technologies...")
    
    if not os.path.exists(output_path):
        os.makedirs(output_path, exist_ok=True)
    
    # Filter for valid URLs
    valid_subs = []
    for sub in subdomains:
        if not sub.startswith(('http://', 'https://')):
            sub = f"https://{sub}"
        valid_subs.append(sub)
    
    # Use httpx CLI for initial probing (if available)
    httpx_results = run_httpx(valid_subs, output_path)

    # Use Wappalyzer CLI when available, otherwise fall back to Python Wappalyzer
    tech_results = run_wappalyzer(httpx_results, output_path)

    # If WhatWeb is available, augment detections with its findings
    try:
        whatweb_results = run_whatweb(httpx_results, output_path)
    except Exception as e:
        print(f"  ✗ WhatWeb integration failed: {e}")
        whatweb_results = []

    # Merge Wappalyzer and WhatWeb technology lists by URL
    tech_results = _merge_http_tech_sources([tech_results, whatweb_results])

    # If no CLI-based detection available, do a pure-Python fallback
    if not tech_results:
        print("  → CLI Wappalyzer returned no results; trying Python Wappalyzer fallback...")
        try:
            tech_results = python_wappalyzer_fallback(valid_subs, limit=150, timeout=15)
        except Exception as e:
            print(f"  ✗ Python Wappalyzer fallback failed: {e}")
            traceback.print_exc()
            tech_results = []

    # Nmap CLI adds service info, but if it's not available just proceed
    nmap_results = run_nmap_scan(httpx_results, output_path)

    # Merge results
    merged_results = merge_tech_results(tech_results, nmap_results)
    
    # Save results
    output_file = os.path.join(output_path, 'tech_detection.json')
    with open(output_file, 'w') as f:
        json.dump(merged_results, f, indent=2)
    
    print(f"\n[+] Technology detection complete. Results saved to {output_file}")
    return merged_results

def _merge_http_tech_sources(sources: List[List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    """Merge multiple HTTP tech detection sources (e.g., Wappalyzer and WhatWeb) into one list keyed by URL."""
    merged: Dict[str, Dict[str, Any]] = {}
    for src in sources:
        for item in (src or []):
            url = item.get('url') or ''
            if not url:
                continue
            if url not in merged:
                merged[url] = {'url': url, 'technologies': []}
            for t in item.get('technologies', []):
                if isinstance(t, dict) and t.get('name'):
                    merged[url]['technologies'].append(t)
    return list(merged.values())

def run_whatweb(httpx_results: List[Dict[str, Any]], output_path: str, timeout: int = 20) -> List[Dict[str, Any]]:
    """Run WhatWeb against each URL (when available) and collect technologies.
    Uses --log-json to a temp file, then parses JSON lines.
    Returns list of {url, technologies: [{name, version, source:'whatweb'}]}.
    """
    if not shutil.which('whatweb'):
        return []

    os.makedirs(output_path, exist_ok=True)
    results: Dict[str, Dict[str, Any]] = {}

    # Build a list of urls to scan (limit to avoid huge runs)
    urls = []
    for r in httpx_results:
        u = r.get('url')
        if u:
            urls.append(u)

    if not urls:
        return []

    # WhatWeb can accept multiple URLs, but --log-json writes all to one file.
    # We'll chunk to keep runs responsive.
    chunk_size = 50
    for i in range(0, len(urls), chunk_size):
        chunk = urls[i:i+chunk_size]
        log_file = os.path.join(output_path, f'whatweb_{i//chunk_size}.json')
        try:
            cmd = (
                f"whatweb --color=never --log-json {log_file} " + ' '.join(shlex_quote(u) for u in chunk)
            )
            run_command(cmd, timeout=max(timeout, 20) * max(1, len(chunk)//10))
            if os.path.exists(log_file):
                with open(log_file, 'r', encoding='utf-8', errors='ignore') as f:
                    for line in f:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            obj = json.loads(line)
                        except Exception:
                            continue
                        site = obj.get('target') or obj.get('url') or ''
                        if not site:
                            continue
                        techs = []
                        for plugin in obj.get('plugins') or []:
                            # Each plugin may be a dict with name and version info inside
                            if isinstance(plugin, dict):
                                name = plugin.get('name') or ''
                                version = ''
                                # Some formats have plugin['version'] or in plugin['string']
                                if 'version' in plugin and plugin['version']:
                                    version = str(plugin['version'])
                                elif 'string' in plugin and plugin['string']:
                                    # Attempt to parse e.g. Apache/2.4.57
                                    s = str(plugin['string'])
                                    if '/' in s:
                                        version = s.split('/', 1)[1]
                                if name:
                                    techs.append({'name': name, 'version': version, 'source': 'whatweb'})
                        if site not in results:
                            results[site] = {'url': site, 'technologies': []}
                        results[site]['technologies'].extend(techs)
        except Exception:
            continue

    return list(results.values())

def python_wappalyzer_fallback(urls: List[str], limit: int = 100, timeout: int = 15) -> List[Dict[str, Any]]:
    """Detect technologies without external CLIs using the python 'wappalyzer' package.
    Limits the number of URLs to avoid long runs on huge target sets.
    Returns a list of dicts with keys: url, technologies (list of {name, version, source}).
    """
    try:
        from Wappalyzer import Wappalyzer, WebPage
    except Exception as e:
        print("  ✗ Python package 'wappalyzer' not available; install wappalyzer to enable fallback.")
        return []

    print(f"  → Python Wappalyzer analyzing up to {min(limit, len(urls))} URLs...")
    wapp = Wappalyzer.latest()
    out = []

    def analyze(url: str) -> Dict[str, Any]:
        try:
            page = WebPage.new_from_url(url, timeout=timeout)
            techs = []
            # include versions when available
            try:
                detected = wapp.analyze_with_versions(page)  # returns dict name -> [versions]
                for name, versions in detected.items():
                    if isinstance(versions, list) and versions:
                        techs.append({'name': name, 'version': str(versions[0] or ''), 'source': 'wappalyzer-py'})
                    else:
                        techs.append({'name': name, 'version': '', 'source': 'wappalyzer-py'})
            except Exception:
                # fallback to names only
                names = wapp.analyze(page)
                for nm in names:
                    techs.append({'name': nm, 'version': '', 'source': 'wappalyzer-py'})
            return {'url': url, 'technologies': techs}
        except Exception:
            return {'url': url, 'technologies': []}

    sample = urls[:limit]
    with ThreadPoolExecutor(max_workers=10) as ex:
        futs = [ex.submit(analyze, u) for u in sample]
        for f in as_completed(futs):
            out.append(f.result())
    return out

def run_httpx(subdomains, output_path, timeout=30):
    """Run httpx to probe subdomains and gather HTTP information."""
    print("  → Probing subdomains with httpx...")
    
    temp_file = os.path.join(output_path, 'subdomains_temp.txt')
    with open(temp_file, 'w') as f:
        f.write('\n'.join(subdomains))
    
    output_file = os.path.join(output_path, 'httpx_results.json')
    cmd = f"httpx -l {temp_file} -json -o {output_file} -status-code -title -tech-detect -timeout {timeout}"
    
    try:
        run_command(cmd, timeout=timeout * 2)
        
        # Parse results
        if os.path.exists(output_file):
            with open(output_file) as f:
                return [json.loads(line) for line in f if line.strip()]
    except Exception as e:
        print(f"  ✗ httpx failed: {str(e)}")
    
    return []

def run_wappalyzer(httpx_results, output_path):
    """Run Wappalyzer to detect technologies.
    Also seed with httpx -tech-detect output and add header-based fallback when CLI isn't available.
    """
    print("  → Running Wappalyzer analysis...")

    def _seed_from_httpx(obj):
        techs = []
        # httpx -tech-detect may expose 'tech' as list of strings
        for t in obj.get('tech') or []:
            try:
                if isinstance(t, str):
                    # Attempt split like "Apache 2.4.57"
                    parts = t.split()
                    if len(parts) >= 2 and any(ch.isdigit() for ch in parts[-1]):
                        techs.append({'name': ' '.join(parts[:-1]), 'version': parts[-1], 'source': 'httpx'})
                    else:
                        techs.append({'name': t, 'version': '', 'source': 'httpx'})
            except Exception:
                continue
        return techs

    def _fallback_from_headers(obj):
        techs = []
        headers = obj.get('a') or obj.get('headers') or {}
        # httpx json typically nests headers under 'a' as map
        if isinstance(headers, dict):
            server = headers.get('Server') or headers.get('server')
            xpb = headers.get('X-Powered-By') or headers.get('x-powered-by')
            if server:
                techs.append({'name': server.split('/')[0].strip(), 'version': (server.split('/',1)[1] if '/' in server else ''), 'source': 'headers'})
            if xpb:
                techs.append({'name': xpb.split('/')[0].strip(), 'version': (xpb.split('/',1)[1] if '/' in xpb else ''), 'source': 'headers'})
        return techs

    results = []
    for result in httpx_results:
        url = result.get('url', '')
        if not url:
            continue

        # Start with httpx-detected techs if any
        seeded = _seed_from_httpx(result)
        detected = list(seeded)

        # Try Wappalyzer CLI: prefer 'wad', fallback to 'wappalyzer'
        output = []
        for cli in ['wad', 'wappalyzer']:
            try:
                if shutil.which(cli):
                    cmd = f"{cli} -u {url} -o json"
                    output = run_command(cmd, timeout=30)
                    if output:
                        break
            except Exception:
                continue

        if output:
            try:
                tech_data = json.loads(''.join(output))
                wapps = tech_data.get('technologies', []) or []
                # Normalize to {name, version, source}
                for w in wapps:
                    if isinstance(w, dict):
                        detected.append({
                            'name': w.get('name',''),
                            'version': str(w.get('version') or ''),
                            'source': 'wappalyzer'
                        })
            except json.JSONDecodeError:
                pass

        # If still empty, fallback to headers
        if not detected:
            detected = _fallback_from_headers(result)

        result['technologies'] = detected
        results.append(result)

    return results

def run_nmap_scan(subdomains, output_path, ports="80,443,8000,8080,8443"):
    """Run nmap service detection on subdomains."""
    print("  → Running nmap service detection...")
    
    results = []
    for sub in subdomains:
        try:
            # Extract hostname from URL
            hostname = urlparse(sub.get('url', '')).hostname or sub.get('host', '')
            if not hostname:
                continue
                
            # Run nmap
            output_file = os.path.join(output_path, f"nmap_{hostname}.xml")
            cmd = f"nmap -sV -p {ports} --script=banner {hostname} -oX {output_file}"
            
            if run_command(cmd, timeout=300):
                # Parse nmap XML output
                nmap_results = parse_nmap_xml(output_file)
                if nmap_results:
                    results.append({
                        'url': sub.get('url', ''),
                        'nmap': nmap_results
                    })
        except Exception as e:
            print(f"  ✗ nmap scan failed for {sub.get('url', 'unknown')}: {str(e)}")
    
    return results

def parse_nmap_xml(xml_file):
    """Parse nmap XML output and extract service information."""
    try:
        import xml.etree.ElementTree as ET
        
        if not os.path.exists(xml_file):
            return {}
            
        tree = ET.parse(xml_file)
        root = tree.getroot()
        
        result = {
            'host': '',
            'ports': []
        }
        
        # Get host information
        host_info = root.find('host')
        if host_info is not None:
            # Get hostname
            for hostname in host_info.findall('hostnames/hostname'):
                if 'name' in hostname.attrib:
                    result['host'] = hostname.attrib['name']
                    break
            
            # Get port information
            for port in host_info.findall('.//port'):
                if 'portid' not in port.attrib:
                    continue
                    
                port_info = {
                    'port': port.attrib['portid'],
                    'protocol': port.attrib.get('protocol', 'tcp'),
                    'state': 'closed',
                    'service': {}
                }
                
                # Get port state
                state = port.find('state')
                if state is not None and 'state' in state.attrib:
                    port_info['state'] = state.attrib['state']
                
                # Get service information
                service = port.find('service')
                if service is not None:
                    port_info['service'] = {
                        'name': service.attrib.get('name', ''),
                        'product': service.attrib.get('product', ''),
                        'version': service.attrib.get('version', ''),
                        'extrainfo': service.attrib.get('extrainfo', '')
                    }
                
                # Get banner information
                banner = port.find('script[@id="banner"]')
                if banner is not None and 'output' in banner.attrib:
                    port_info['banner'] = banner.attrib['output']
                
                result['ports'].append(port_info)
        
        return result
    except Exception as e:
        print(f"  ✗ Failed to parse nmap XML: {str(e)}")
        return {}

def merge_tech_results(tech_results, nmap_results):
    """Merge technology detection results from multiple sources."""
    merged = {}
    
    # Process Wappalyzer results
    for result in tech_results:
        url = result.get('url', '')
        if not url:
            continue
            
        if url not in merged:
            merged[url] = {
                'url': url,
                'technologies': [],
                'ports': [],
                'nmap': {}
            }
        
        # Add Wappalyzer technologies
        merged[url]['technologies'] = result.get('technologies', [])
    
    # Process nmap results
    for result in nmap_results:
        url = result.get('url', '')
        if not url or url not in merged:
            continue
            
        merged[url]['nmap'] = result.get('nmap', {})
        
        # Extract services as technologies
        for port in result.get('nmap', {}).get('ports', []):
            service = port.get('service', {})
            if service:
                tech = {
                    'name': service.get('name', ''),
                    'version': service.get('version', ''),
                    'port': port.get('port', ''),
                    'source': 'nmap'
                }
                merged[url]['technologies'].append(tech)
    
    return list(merged.values())

    try:
        result = subprocess.check_output(f"httpx -silent -status-code -no-color -l {temp_file}", shell=True, text=True)
    except subprocess.CalledProcessError:
        print("[!] Error running httpx or no responsive subdomains found.")
        return

    os.remove(temp_file)

    status_dict = {}

    for line in result.strip().splitlines():
        if not line.strip():
            continue
        try:
            url, code = line.rsplit(" ", 1)
            code = code.strip("[]")
            if code.isdigit():
                status_dict.setdefault(code, []).append(url)
        except ValueError:
            print(f"[!] Could not parse line from httpx: {line}")
            continue

    if not status_dict:
        print("[*] No live subdomains found (httpx returned no status codes).")
        return

    for code, urls in status_dict.items():
        out_file = os.path.join(output_path, f"subs-{code}.txt")
        with open(out_file, "w") as f:
            for url in urls:
                f.write(url + "\n")

    print("\n[+] HTTP probing done. Files created:")
    for code in sorted(status_dict.keys()):
        print(f"    → subs-{code}.txt : {len(status_dict[code])} entries")

    if "200" not in status_dict:
        print("    [*] No 200 OK responses found.")

    # CNAME resolution for 404s
    cname_input = os.path.join(output_path, "subs-404.txt")
    cname_output = os.path.join(output_path, "subs-404-cname.txt")
    resolve_cnames(cname_input, cname_output)

def resolve_cnames(input_file, output_file):
    print("\n[+] Resolving CNAMEs for 404 subdomains using dig...")

    try:
        with open(input_file, "r") as f:
            subs_404 = [line.strip() for line in f if line.strip()]
    except FileNotFoundError:
        print(f"[!] File not found: {input_file}")
        return

    results = []

    for sub in subs_404:
        domain = sub.replace("https://", "").replace("http://", "").strip("/")
        try:
            dig_cmd = f"dig +short CNAME {domain}"
            output = subprocess.check_output(dig_cmd, shell=True, text=True).strip()
            if output:
                results.append(f"{sub} -> {output}")
        except subprocess.CalledProcessError:
            continue

    if results:
        with open(output_file, "w") as f:
            for entry in results:
                f.write(entry + "\n")
        print(f"[+] CNAMEs saved to: {output_file}")
    else:
        print("[*] No CNAMEs found among 404s.")

def main():
    domain = input("Enter the domain: ").strip()
    if not domain:
        print("[!] No domain entered. Exiting.")
        return

    base_dir = os.path.expanduser(f"~/main-project/tool/output/subdomain/{domain}")
    os.makedirs(base_dir, exist_ok=True)

    subdomains = gather_subdomains(domain)

    if not subdomains:
        print("[!] No subdomains found. Exiting.")
        return

    sub_file = os.path.join(base_dir, "subdomains.txt")
    with open(sub_file, "w") as f:
        for sub in subdomains:
            f.write(sub + "\n")

    print(f"\n[+] Total unique subdomains: {len(subdomains)}")
    print(f"[+] Saved to: {sub_file}")

    probe_subdomains(subdomains, base_dir)

if __name__ == "__main__":
    main()
