# verifier.py
"""
Uses AI (Google Gemini/OpenAI) to verify vulnerability applicability.
"""
import requests
import os
import json
import re
import time
from packaging import version as pkg_version
from dotenv import load_dotenv

load_dotenv()

# Primary model URL (single endpoint used for all keys)
GEMINI_API_URL = os.getenv(
    "GEMINI_API_URL",
    "https://generativelanguage.googleapis.com/v1/models/gemini-1.5-flash:generateContent",
)

# Support three API keys to be used strictly one-by-one: GEMINI_API_KEY1/2/3
_KEYS = [
    (os.getenv("GEMINI_API_KEY1") or "").strip(),
    (os.getenv("GEMINI_API_KEY2") or "").strip(),
    (os.getenv("GEMINI_API_KEY3") or "").strip(),
]

# Backward compatibility: if legacy GEMINI_API_KEY is set and the list is empty, use it as KEY1
legacy_key = (os.getenv("GEMINI_API_KEY") or "").strip()
if not any(_KEYS) and legacy_key:
    _KEYS[0] = legacy_key

# Sticky index of the last successful key. We will prefer this on subsequent calls.
_sticky_key_index = None

def _known_vuln_override(cve_details: dict, software_name: str, version: str):
    """
    Deterministic overrides for widely-known vulnerabilities where the affected
    ranges are public and unambiguous. This helps ensure critical items are not
    missed when the AI API has transient issues.
    Returns an AI-like dict when a rule matches; otherwise None.
    """
    try:
        sw = (software_name or "").strip().lower()
        ver = (version or "").strip()
        cve_id = (cve_details.get('cve_id') or "").strip().upper()

        # Apache Log4j - Log4Shell
        # CVE-2021-44228 affects Log4j 2.x from 2.0-beta9 through 2.14.1
        # For simplicity we treat 2.0.0 <= v <= 2.14.1 as affected.
        if sw in ("log4j", "apache log4j", "apache-log4j") and cve_id == "CVE-2021-44228":
            try:
                v = pkg_version.parse(ver)
                if pkg_version.parse("2.0") <= v <= pkg_version.parse("2.14.1"):
                    return {
                        "status": "yes",
                        "explanation": "Deterministic rule: CVE-2021-44228 (Log4Shell) affects Log4j 2.0 to 2.14.1.",
                        "severity": "Critical",
                        "recommendation": "Upgrade to Log4j 2.17.1+ immediately or apply official mitigations (e.g., remove JndiLookup class).",
                        "raw_response": "rule_override"
                    }
            except Exception:
                pass

        return None
    except Exception:
        return None

def _heuristic_version_decision(description: str, ver: str):
    """
    Very lightweight parser to infer affected status from common phrasing in CVE descriptions.
    Returns True/False/None (None if uncertain).
    """
    try:
        if not description or not ver:
            return None
        v = pkg_version.parse(ver)

        # Pattern: "before 1.3.11" or "prior to 1.3.11"
        m = re.search(r"\b(before|prior to)\s+([0-9][0-9A-Za-z\.-]*)", description, re.IGNORECASE)
        if m:
            upper = pkg_version.parse(m.group(2))
            return v < upper

        # Pattern: "up to and including 1.1.1" / "through 1.1.1"
        m = re.search(r"\b(up to and including|through)\s+([0-9][0-9A-Za-z\.-]*)", description, re.IGNORECASE)
        if m:
            upper = pkg_version.parse(m.group(2))
            return v <= upper

        # Pattern: "1.3.0 through 1.3.11" or "from 1.3.0 to 1.3.11"
        m = re.search(r"\b(\d[0-9A-Za-z\.-]*)\s+(?:to|through)\s+(\d[0-9A-Za-z\.-]*)", description, re.IGNORECASE)
        if m:
            lower = pkg_version.parse(m.group(1))
            upper = pkg_version.parse(m.group(2))
            return lower <= v <= upper

        # Pattern: "1.1.1 and earlier" / "and lower" / "and below"
        m = re.search(r"\b(\d[0-9A-Za-z\.-]*)\s+and\s+(earlier|lower|below)\b", description, re.IGNORECASE)
        if m:
            upper = pkg_version.parse(m.group(1))
            return v <= upper

        # Pattern: "1.2.0 and later" / "and higher" / "and above"
        m = re.search(r"\b(\d[0-9A-Za-z\.-]*)\s+and\s+(later|higher|above)\b", description, re.IGNORECASE)
        if m:
            lower = pkg_version.parse(m.group(1))
            return v >= lower

        # Pattern: "<= 1.3.11", ">= 2.4.0", "< 1.3.11", "> 2.0"
        m = re.search(r"(<=|>=|<|>)\s*(\d[0-9A-Za-z\.-]*)", description)
        if m:
            op, num = m.group(1), m.group(2)
            bound = pkg_version.parse(num)
            if op == '<=':
                return v <= bound
            if op == '<':
                return v < bound
            if op == '>=':
                return v >= bound
            if op == '>':
                return v > bound

        return None
    except Exception:
        return None

def verify_patch_with_ai(cve_details: dict, software_name: str, version: str):
    """
    Use Gemini API to verify if the vulnerability/patch applies to the given version.
    Uses a simpler format for more reliable AI responses.
    """
    # 0) Deterministic known vulnerability overrides
    override = _known_vuln_override(cve_details, software_name, version)
    if override is not None:
        return override

    # Ensure we have at least one key
    if not any(k for k in _KEYS if k):
        return {"status": "error", "reason": "No GEMINI_API_KEY1/2/3 (or GEMINI_API_KEY) configured"}

    prompt = f"""
    You are a security analyst. Return ONLY strict JSON with these keys:
    {{"affected": "yes|no", "explanation": "...", "severity": "Critical|High|Medium|Low|Not Applicable", "recommendation": "..."}}

    Evaluate if this vulnerability affects the software and version.
    SOFTWARE: {software_name}
    VERSION: {version}
    CVE ID: {cve_details.get('cve_id', 'Unknown')}
    DESCRIPTION: {cve_details.get('description', 'No description available')}
    """
    headers = {"Content-Type": "application/json"}
    data = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0, "topP": 0.0}
    }
    ai_text = ""
    last_error = None

    # Build the single-pass order of keys: prefer sticky if set, then others
    indices = [i for i, k in enumerate(_KEYS) if k]
    if _sticky_key_index in indices:
        indices.remove(_sticky_key_index)
        indices.insert(0, _sticky_key_index)

    # Strictly at most 3 requests total: one attempt per key, sequentially
    for idx in indices[:3]:
        key = _KEYS[idx]
        try:
            print(f"[AI] verifier: attempting with KEY{idx+1} -> {GEMINI_API_URL}")
            response = requests.post(
                f"{GEMINI_API_URL}?key={key}",
                json=data,
                headers=headers,
                timeout=(5, 30),  # Connect, Read
            )
            if response.status_code != 200:
                last_error = f"Gemini HTTP {response.status_code}: {response.text[:200]}"
                print(f"[AI] verifier: failure with KEY{idx+1}: {last_error}")
                continue  # move to next key
            # Success
            result = response.json()
            ai_text = result.get("candidates", [{}])[0].get("content", {}).get("parts", [{}])[0].get("text", "")
            if ai_text:
                print(f"[AI] verifier: success with KEY{idx+1}; sticking to this key for future calls")
                # Stick to this key for future use
                global _sticky_key_index
                _sticky_key_index = idx
                break
        except requests.exceptions.RequestException as e:
            last_error = f"Request failed: {str(e)}"
            print(f"[AI] verifier: exception with KEY{idx+1}: {last_error}")
            continue  # try next key
        except Exception as e:
            last_error = f"Unexpected error: {str(e)}"
            print(f"[AI] verifier: exception with KEY{idx+1}: {last_error}")
            continue

    # If still empty, continue with heuristic and clear messaging
    if not ai_text and last_error:
        print(f"[AI] Note: AI requests failed across configured keys. Details: {last_error}")

    print(f"[AI] Raw Gemini response: {ai_text[:200]}...")

    # Helper to extract JSON from fenced/markdown output
    def _extract_json_from_text(t: str):
        try:
            # Remove common code fences
            cleaned = t.strip()
            cleaned = re.sub(r"^```[a-zA-Z]*\\n|```$", "", cleaned).strip()
            # Find first JSON object substring
            start = cleaned.find('{')
            end = cleaned.rfind('}')
            if start != -1 and end != -1 and end > start:
                snippet = cleaned[start:end+1]
                return json.loads(snippet)
            # Try direct load as a last resort
            return json.loads(cleaned)
        except Exception:
            return None

    # Try strict JSON first (with robust extraction)
    affected = "unknown"
    explanation = "No explanation provided"
    severity = "unknown"
    recommendation = "unknown"
    obj = _extract_json_from_text(ai_text)
    if obj is not None and isinstance(obj, dict):
        affected = str(obj.get("affected", "unknown")).strip().lower()
        explanation = (obj.get("explanation") or explanation).strip()
        severity = (obj.get("severity") or severity).strip()
        recommendation = (obj.get("recommendation") or recommendation).strip()
    else:
        # Fallback to legacy parsing
        txt_up = ai_text.upper()
        if "AFFECTED\s*:\s*YES" in txt_up or ("YES" in txt_up and "AFFECT" in txt_up):
            affected = "yes"
            print("[AI] Inferred YES from content")
        elif "AFFECTED\s*:\s*NO" in txt_up or ("NO" in txt_up and "AFFECT" in txt_up):
            affected = "no"
            print("[AI] Inferred NO from content")

        explanation_match = re.search(r"EXPLANATION:\s*(.*?)(?:SEVERITY|RECOMMENDATION|$)", ai_text, re.DOTALL|re.IGNORECASE)
        if explanation_match:
            explanation = explanation_match.group(1).strip()
            print(f"[AI] Found explanation: {explanation[:50]}...")
        severity_match = re.search(r"SEVERITY:\s*(.*?)(?:RECOMMENDATION|$)", ai_text, re.DOTALL|re.IGNORECASE)
        if severity_match:
            severity = severity_match.group(1).strip()
            print(f"[AI] Found severity: {severity}")
        recommendation_match = re.search(r"RECOMMENDATION:\s*(.*?)(?:$)", ai_text, re.DOTALL|re.IGNORECASE)
        if recommendation_match:
            recommendation = recommendation_match.group(1).strip()
            print(f"[AI] Found recommendation: {recommendation[:50]}...")
        # Avoid picking up code-fence markers as explanation
        if explanation == "No explanation provided":
            lines = [
                line for line in ai_text.split('\n')
                if line.strip()
                and not line.strip().upper().startswith(("AFFECTED", "SEVERITY", "RECOMMENDATION"))
                and not line.strip().startswith("```")
            ]
            if lines:
                explanation = lines[0].strip().strip('`').strip()
                print(f"[AI] Inferred explanation: {explanation[:50]}...")

    # If AI text was empty or parsing yielded placeholders, synthesize useful defaults
    if (not ai_text or not ai_text.strip()) and explanation == "No explanation provided":
        explanation = "AI response empty; using CVE description and heuristic if available."
    if (not recommendation or recommendation.strip().lower() in ("unknown", "")):
        recommendation = "Upgrade to a supported, patched version and apply vendor fixes. Implement compensating controls (WAF, input validation, hardening) until upgrade."
    # Severity fallback to CVE severity if AI did not provide
    cve_sev = (cve_details.get('severity') or '').strip()
    if severity.strip().lower() in ("unknown", "") and cve_sev:
        severity = cve_sev

    # Heuristic override from description
    desc = cve_details.get('description', '')
    hv = _heuristic_version_decision(desc, version)
    # Only apply heuristic when AI result is unknown/error, never flip an explicit "no" to "yes"
    if hv is True and affected in ("unknown", "error", ""):
        affected = "yes"
        # Provide clearer context for heuristic decisions
        if explanation == "No explanation provided" or explanation.startswith("AI response empty"):
            explanation = "Affected based on CVE description version range (heuristic)."
        else:
            explanation = (explanation + " Heuristic override from CVE description version range.").strip()
        if severity.lower() in ("unknown", "not applicable", ""):
            severity = "High"
    elif hv is False and affected in ("unknown", "error", ""):
        affected = "no"
        if explanation == "No explanation provided" or explanation.startswith("AI response empty"):
            explanation = "Not affected based on CVE description version range (heuristic)."

    result = {
        "status": affected,
        "explanation": explanation,
        "severity": severity,
        "recommendation": recommendation,
        "raw_response": ai_text
    }
    print(f"[AI] Final result: {result}")
    return result
