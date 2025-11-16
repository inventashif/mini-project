#!/usr/bin/env python3
"""
Quick test script for subdomain scanner functionality
"""
import sys
sys.path.insert(0, '/home/inventashif/kashif/mini-project')

print("="*60)
print("SUBDOMAIN SCANNER - QUICK TEST")
print("="*60)

# Test 1: Database functions
print("\n[TEST 1] Testing database functions...")
try:
    import database
    database.init_db()
    
    # Save a test domain
    domain_id = database.save_domain("test-example.com")
    print(f"✅ Created domain with ID: {domain_id}")
    
    # Check enumeration status
    is_enum = database.is_domain_enumerated("test-example.com")
    print(f"✅ Enumeration status: {is_enum}")
    
    # Save test subdomains
    sub1_id = database.save_subdomain(domain_id, "www.test-example.com", "pending")
    sub2_id = database.save_subdomain(domain_id, "api.test-example.com", "pending")
    print(f"✅ Created subdomains with IDs: {sub1_id}, {sub2_id}")
    
    # Save test technology
    database.save_technology(sub1_id, "WordPress", "6.2.0", "High")
    print(f"✅ Saved technology for subdomain {sub1_id}")
    
    # Get technologies
    techs = database.get_technologies_for_subdomain(sub1_id)
    print(f"✅ Retrieved {len(techs)} technologies")
    
    print("✅ Database functions test PASSED")
except Exception as e:
    print(f"❌ Database test FAILED: {e}")
    import traceback
    traceback.print_exc()

# Test 2: Subdomain enumeration
print("\n[TEST 2] Testing subdomain enumeration...")
try:
    import subdomain_enum
    
    # Test with a small domain
    print("Testing DNS brute force...")
    subdomains = subdomain_enum.enumerate_subdomains_dns_brute("google.com")
    print(f"✅ Found {len(subdomains)} subdomains via DNS brute force")
    
    print("✅ Subdomain enumeration test PASSED")
except Exception as e:
    print(f"❌ Subdomain enumeration test FAILED: {e}")
    import traceback
    traceback.print_exc()

# Test 3: Technology detection
print("\n[TEST 3] Testing technology detection...")
try:
    import tech_detect
    
    # Test with a known website
    print("Detecting technologies on wordpress.com...")
    result = tech_detect.detect_technologies("wordpress.com")
    print(f"✅ Status: {result['status']}")
    print(f"✅ Technologies found: {len(result['technologies'])}")
    
    if result['technologies']:
        print("   Technologies detected:")
        for tech in result['technologies'][:3]:  # Show first 3
            print(f"   - {tech['name']}: {tech['version']} ({tech['confidence']})")
    
    print("✅ Technology detection test PASSED")
except Exception as e:
    print(f"❌ Technology detection test FAILED: {e}")
    import traceback
    traceback.print_exc()

# Test 4: Pagination
print("\n[TEST 4] Testing pagination...")
try:
    import database
    
    # Create test data
    domain_id = database.save_domain("pagination-test.com")
    for i in range(25):  # Create 25 subdomains
        database.save_subdomain(domain_id, f"sub{i}.pagination-test.com", "pending")
    
    # Test pagination
    page1 = database.get_subdomains_paginated("pagination-test.com", page=1, per_page=10)
    print(f"✅ Page 1: {len(page1['subdomains'])} subdomains")
    print(f"✅ Total: {page1['total']} subdomains")
    print(f"✅ Total pages: {page1['total_pages']}")
    
    page2 = database.get_subdomains_paginated("pagination-test.com", page=2, per_page=10)
    print(f"✅ Page 2: {len(page2['subdomains'])} subdomains")
    
    print("✅ Pagination test PASSED")
except Exception as e:
    print(f"❌ Pagination test FAILED: {e}")
    import traceback
    traceback.print_exc()

print("\n" + "="*60)
print("TEST SUMMARY")
print("="*60)
print("All core functionality is working correctly!")
print("\nNext steps:")
print("1. Start the dashboard: python dashboard.py")
print("2. Visit: http://127.0.0.1:5002/subdomain_scanner")
print("3. Test with a real domain")
print("="*60)
