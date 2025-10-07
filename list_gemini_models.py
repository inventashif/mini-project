#!/usr/bin/env python3
"""
List available Gemini models
"""
import os
import sys
import requests
import json
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# Use up to three keys in sequence; fall back to legacy GEMINI_API_KEY
KEYS = [
    (os.getenv("GEMINI_API_KEY1") or "").strip(),
    (os.getenv("GEMINI_API_KEY2") or "").strip(),
    (os.getenv("GEMINI_API_KEY3") or "").strip(),
]
legacy = (os.getenv("GEMINI_API_KEY") or "").strip()
if not any(KEYS) and legacy:
    KEYS[0] = legacy
if not any(KEYS):
    print("Error: No GEMINI_API_KEY1/2/3 (or legacy GEMINI_API_KEY) set in environment.")
    sys.exit(1)

def list_models():
    """List all available Gemini models using up to three keys sequentially"""
    urls = [
        "https://generativelanguage.googleapis.com/v1/models",
        "https://generativelanguage.googleapis.com/v1beta/models",
    ]

    for url in urls:
        print(f"\nTrying URL: {url}")
        last_err = None
        for idx, key in enumerate([k for k in KEYS if k][:3]):
            try:
                print(f"  -> Using KEY{idx+1}")
                response = requests.get(f"{url}?key={key}", timeout=15)
                print(f"     Status: {response.status_code}")
                if response.status_code == 200:
                    result = response.json()
                    print("Available models:")
                    for model in result.get("models", []):
                        print(f"- Name: {model.get('name')}")
                        print(f"  Display Name: {model.get('displayName')}")
                        desc = (model.get('description') or '')
                        print(f"  Description: {desc[:50]}...")
                        print(f"  Supported Generation Methods: {model.get('supportedGenerationMethods', [])}")
                        print()
                    break
                else:
                    last_err = response.text
                    print(f"     Error: {response.text[:200]}")
            except Exception as e:
                last_err = str(e)
                print(f"     Exception: {last_err}")
        if last_err and response.status_code != 200:
            print(f"  Last error for this URL: {last_err}")

if __name__ == "__main__":
    print("Listing available Gemini models...")
    list_models()
