#!/usr/bin/env python3
"""
Test the verifier module
"""
import sys
from verifier import verify_patch_with_ai

def main():
    """Test the verifier with a sample CVE"""
    print("Testing AI verification...")
    
    # Sample CVE details
    cve_details = {
        "cve_id": "CVE-2023-12345",
        "description": "A buffer overflow vulnerability in Apache Tomcat 9.0.0 to 9.0.73 could allow an attacker to execute arbitrary code."
    }
    
    software_name = "Apache Tomcat"
    version = "9.0.50"
    
    print(f"Testing with {software_name} version {version}...")
    result = verify_patch_with_ai(cve_details, software_name, version)
    
    print("\nFinal Result:")
    print(f"Status: {result.get('status', 'unknown')}")
    print(f"Explanation: {result.get('explanation', 'unknown')}")
    print(f"Severity: {result.get('severity', 'unknown')}")
    print(f"Recommendation: {result.get('recommendation', 'unknown')}")
    
    return 0

if __name__ == "__main__":
    sys.exit(main())
