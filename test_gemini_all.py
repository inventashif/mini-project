#!/usr/bin/env python3
"""
Test Gemini API with simpler implementation (sequential 3-key policy)
"""
import os
import requests
import json
import sys
from dotenv import load_dotenv

load_dotenv()

KEYS = [
    (os.getenv("GEMINI_API_KEY1") or "").strip(),
    (os.getenv("GEMINI_API_KEY2") or "").strip(),
    (os.getenv("GEMINI_API_KEY3") or "").strip(),
]
legacy = (os.getenv("GEMINI_API_KEY") or "").strip()
if not any(KEYS) and legacy:
    KEYS[0] = legacy

def test_gemini():
    """Simple test with multiple Gemini API versions and models using up to three keys sequentially"""
    urls = [
        "https://generativelanguage.googleapis.com/v1beta/models/gemini-1.0-pro:generateContent",
        "https://generativelanguage.googleapis.com/v1/models/gemini-1.0-pro:generateContent",
        "https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-pro:generateContent",
        "https://generativelanguage.googleapis.com/v1/models/gemini-1.5-pro:generateContent",
        "https://generativelanguage.googleapis.com/v1/models/gemini-1.5-flash:generateContent",
    ]

    prompt = "Say hello and explain CVEs in one sentence."
    headers = {"Content-Type": "application/json"}
    data = {"contents": [{"parts": [{"text": prompt}]}]}

    for url in urls:
        print(f"\nTrying URL: {url}")
        last_err = None
        for idx, key in enumerate([k for k in KEYS if k][:3]):
            try:
                print(f"  -> Using KEY{idx+1}")
                response = requests.post(
                    f"{url}?key={key}",
                    json=data,
                    headers=headers,
                    timeout=15,
                )
                print(f"     Status: {response.status_code}")
                if response.status_code == 200:
                    result = response.json()
                    if "candidates" in result and result["candidates"]:
                        text = result["candidates"][0]["content"]["parts"][0]["text"]
                        print("SUCCESS! Got response:")
                        print(text[:100] + "...")
                        return url
                    else:
                        print(f"No valid content in response: {json.dumps(result, indent=2)[:200]}")
                else:
                    print(f"Error: {response.text[:200]}")
                    last_err = response.text
            except Exception as e:
                last_err = str(e)
                print(f"Exception: {last_err}")
        if last_err:
            print(f"  Last error for this URL: {last_err}")

    return None  # No working URL found

if __name__ == "__main__":
    print("Testing multiple Gemini API endpoints...")
    working_url = test_gemini()
    if working_url:
        print(f"\nSUCCESS! Working URL: {working_url}")
    else:
        print("\nFAILED: Could not find a working Gemini API endpoint.")
        print("Please check your API keys and internet connection.")
