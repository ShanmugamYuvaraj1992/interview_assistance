import json
import re
import time

import requests

from llm_config import (
    GEMINI_API_BASE,
    GEMINI_MODEL,
    GEMINI_MODEL_FALLBACK,
    RETRYABLE_HINTS,
)


def gemini_error_message(result):
    err = result.get("error")
    if isinstance(err, dict):
        return err.get("message") or str(err)
    if isinstance(err, str):
        return err
    return result.get("message") or "Gemini API request failed"


def is_retryable(status_code, message):
    msg = (message or "").lower()
    if status_code in (429, 503, 500):
        return True
    return any(hint in msg for hint in RETRYABLE_HINTS)


class GeminiError(Exception):
    def __init__(self, message, status_code=500):
        super().__init__(message)
        self.status_code = status_code


def extract_text(result):
    candidates = result.get("candidates", [])
    if not candidates:
        return ""
    parts = candidates[0].get("content", {}).get("parts", [])
    return "".join(p.get("text", "") for p in parts if "text" in p)


def parse_json_response(text):
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{[\s\S]*\}", text)
        if match:
            try:
                return json.loads(match.group())
            except json.JSONDecodeError:
                pass
    return None


def _build_payload(
    system_instruction,
    user_text,
    temperature,
    max_output_tokens,
    json_mode,
    use_search,
):
    payload = {
        "contents": [{"role": "user", "parts": [{"text": user_text}]}],
        "generationConfig": {
            "temperature": temperature,
            "maxOutputTokens": max_output_tokens,
            "thinkingConfig": {"thinkingBudget": 0},
        },
    }
    if system_instruction:
        payload["system_instruction"] = {"parts": [{"text": system_instruction}]}
    if json_mode:
        payload["generationConfig"]["responseMimeType"] = "application/json"
    if use_search:
        payload["tools"] = [{"google_search": {}}]
    return payload


def _call_once(api_key, model, payload):
    url = f"{GEMINI_API_BASE}/{model}:generateContent?key={api_key}"
    response = requests.post(url, json=payload, timeout=90)
    result = response.json()
    if response.status_code != 200:
        message = gemini_error_message(result)
        raise GeminiError(message, response.status_code)
    text = extract_text(result)
    if not text:
        raise GeminiError("Empty response from model", 502)
    return text, result


def _parse_stream_line(line):
    """Extract text delta from one Gemini SSE JSON line."""
    line = line.strip()
    if not line.startswith("data:"):
        return None
    raw = line[5:].strip()
    if not raw or raw == "[DONE]":
        return None
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return None
    err = data.get("error")
    if err:
        msg = err.get("message") if isinstance(err, dict) else str(err)
        raise GeminiError(msg, 502)
    return extract_text(data)


def generate_stream(
    api_key,
    *,
    system_instruction=None,
    user_text,
    temperature=0.7,
    max_output_tokens=512,
    model=None,
):
    """Yield text chunks from Gemini streamGenerateContent (SSE)."""
    model = model or GEMINI_MODEL
    payload = _build_payload(
        system_instruction,
        user_text,
        temperature,
        max_output_tokens,
        json_mode=False,
        use_search=False,
    )
    url = f"{GEMINI_API_BASE}/{model}:streamGenerateContent?alt=sse&key={api_key}"

    with requests.post(url, json=payload, stream=True, timeout=90) as response:
        if response.status_code != 200:
            try:
                result = response.json()
            except Exception:
                result = {}
            raise GeminiError(gemini_error_message(result), response.status_code)

        for line in response.iter_lines(decode_unicode=True):
            if not line:
                continue
            chunk = _parse_stream_line(line)
            if chunk:
                yield chunk


def generate(
    api_key,
    *,
    system_instruction=None,
    user_text,
    temperature=0.7,
    max_output_tokens=1024,
    use_search=False,
    json_mode=False,
    model=None,
    max_retries=3,
    use_fallback=True,
):
    models = [model or GEMINI_MODEL]
    if use_fallback and (model or GEMINI_MODEL) != GEMINI_MODEL_FALLBACK:
        models.append(GEMINI_MODEL_FALLBACK)

    payload = _build_payload(
        system_instruction,
        user_text,
        temperature,
        max_output_tokens,
        json_mode,
        use_search,
    )

    last_error = None
    for attempt_model in models:
        for attempt in range(max_retries):
            try:
                return _call_once(api_key, attempt_model, payload)
            except GeminiError as e:
                last_error = e
                if not is_retryable(e.status_code, str(e)):
                    raise
                if attempt < max_retries - 1:
                    time.sleep(2 ** attempt)
                    continue
                break

    if last_error:
        raise last_error
    raise GeminiError("Gemini request failed", 500)
