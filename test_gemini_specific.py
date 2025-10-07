#!/usr/bin/env python3
"""
Test with a specific working Gemini model
"""
import requests
import json

API_KEY = "AIzaSyAvvtIG4pxOguZUlyZyTE-EBQ7x1ERWMfo"

def test_gemini():
    """Test Gemini API with a specific model that should work"""
    url = "https://generativelanguage.googleapis.com/v1/models/gemini-1.0-pro:generateContent"
    
    # Let's try with the corrected model name (gemini-pro)
    url = "https://generativelanguage.googleapis.com/v1/models/gemini-pro:generateContent"
    
    # Let's also try a model we know exists
    url2 = "https://generativelanguage.googleapis.com/v1/models/gemini-1.5-flash:generateContent"
    
    for test_url in [url, url2]:
        print(f"\nTrying URL: {test_url}")
        prompt = "Say hello and explain CVEs in one sentence."
        
        headers = {"Content-Type": "application/json"}
        data = {
            "contents": [{"parts": [{"text": prompt}]}]
        }
        
        try:
            response = requests.post(
                f"{test_url}?key={API_KEY}", 
                json=data,
                headers=headers,
                timeout=15
            )
            print(f"Response status: {response.status_code}")
            
            if response.status_code == 200:
                result = response.json()
                if "candidates" in result and len(result["candidates"]) > 0:
                    text = result["candidates"][0]["content"]["parts"][0]["text"]
                    print("SUCCESS! Got response:")
                    print(text[:200] + "...")
                    return test_url  # Return working URL
                else:
                    print(f"No valid content in response: {json.dumps(result, indent=2)[:200]}")
            else:
                print(f"Error: {response.text[:200]}")
                
        except Exception as e:
            print(f"Exception: {str(e)}")
    
    return None  # No working URL found

if __name__ == "__main__":
    print("Testing specific Gemini models...")
    working_url = test_gemini()
    
    if working_url:
        print(f"\nSUCCESS! Working URL: {working_url}")
        # Update the verifier.py file with the working URL
        try:
            with open('verifier.py', 'r') as file:
                content = file.read()
            
            # Replace the URL
            if "GEMINI_API_URL =" in content:
                content = content.replace(
                    'GEMINI_API_URL = "https://generativelanguage.googleapis.com/v1/models/gemini-pro:generateContent"',
                    f'GEMINI_API_URL = "{working_url}"'
                )
                
                with open('verifier.py', 'w') as file:
                    file.write(content)
                    
                print("Successfully updated verifier.py with the working URL!")
            else:
                print("Couldn't find GEMINI_API_URL in verifier.py")
        except Exception as e:
            print(f"Failed to update verifier.py: {e}")
    else:
        print("\nFAILED: Could not find a working Gemini API endpoint.")
        print("Please check your API key and internet connection.")
