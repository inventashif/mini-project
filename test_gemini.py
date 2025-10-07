#!/usr/bin/env python3
"""
Test Gemini API directly to diagnose issues (sequential 3-key policy)
"""
import os
import requests
import json
from dotenv import load_dotenv

load_dotenv()

API_URL = os.getenv(
    "GEMINI_API_URL",
    "https://generativelanguage.googleapis.com/v1/models/gemini-1.5-flash:generateContent",
)
KEYS = [
    (os.getenv("GEMINI_API_KEY1") or "").strip(),
    (os.getenv("GEMINI_API_KEY2") or "").strip(),
    (os.getenv("GEMINI_API_KEY3") or "").strip(),
]
legacy = (os.getenv("GEMINI_API_KEY") or "").strip()
if not any(KEYS) and legacy:
    KEYS[0] = legacy

def test_gemini():
    """Simple test of Gemini API using up to three keys sequentially"""
    print("Testing Gemini API...")
    prompt = "Say 'Hello World' and explain what a CVE is in one sentence."
    headers = {"Content-Type": "application/json"}
    data = {"contents": [{"parts": [{"text": prompt}]}]}

    last_err = None
    for idx, key in enumerate([k for k in KEYS if k][:3]):
        try:
            print(f"Sending request with KEY{idx+1} to {API_URL}")
            response = requests.post(
                f"{API_URL}?key={key}",
                json=data,
                headers=headers,
                timeout=15,
            )
            print(f"Response status code: {response.status_code}")
            if response.status_code == 200:
                result = response.json()
                if "candidates" in result and result["candidates"]:
                    text = result["candidates"][0]["content"]["parts"][0]["text"]
                    print("\nAPI Response:\n" + "-" * 40)
                    print(text)
                    print("-" * 40)
                    return True
                else:
                    print("No candidates in response")
                    print(json.dumps(result, indent=2))
            else:
                print(f"Error: {response.text[:200]}")
                last_err = response.text
        except Exception as e:
            last_err = str(e)
            print(f"Exception: {last_err}")

    if last_err:
        print(f"Last error: {last_err}")
    return False

if __name__ == "__main__":
    ok = test_gemini()
    print("\nGemini API test successful!" if ok else "\nGemini API test failed.")
