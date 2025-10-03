import re
import json

def clean_json_response(response):
    cleaned = re.sub(r"```(?:json)?\s*|\s*```", "", response).strip()

    # If the entire string is wrapped in double curly braces, unwrap it safely
    if cleaned.startswith("{{") and cleaned.endswith("}}"):
        cleaned = cleaned[1:-1].strip()

    # Fix accidental double curly braces inside lists
    cleaned = re.sub(r"\[\s*\{\{", "[{", cleaned)
    cleaned = re.sub(r"\}\}\s*\]", "}]", cleaned)

    try:
        return json.loads(cleaned)
    except json.JSONDecodeError as e:
        raise ValueError(f"JSON decode failed: {e}\nCleaned content: {cleaned}")
