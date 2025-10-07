#!/usr/bin/env python3
"""
Test the entire workflow programmatically
"""
import requests
import sys
import json

def main():
    """Test the scan API endpoint"""
    print("Testing the complete Security Patch Monitoring workflow...")
    
    # Replace with your specific test values
    test_data = {
        'software': 'Apache Tomcat',
        'version': '9.0.50',
        'recipient_email': 'inventashif@gmail.com'  # Replace with your test email
    }
    
    try:
        # Call the scan API endpoint
        print(f"Sending scan request for {test_data['software']} version {test_data['version']}...")
        response = requests.post('http://127.0.0.1:5002/scan', data=test_data)
        
        print(f"Response status code: {response.status_code}")
        if response.status_code == 200:
            result = response.json()
            print("Scan completed successfully!")
            print(f"Results: {json.dumps(result, indent=2)}")
            return 0
        else:
            print(f"Error: {response.text}")
            return 1
    
    except Exception as e:
        print(f"Error occurred: {str(e)}")
        return 1

if __name__ == "__main__":
    sys.exit(main())
