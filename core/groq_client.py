import json
import os
from pathlib import Path
from dotenv import load_dotenv
from groq import Groq

from config import get_credentials

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

def ask_groq(messages, max_tokens=3500, temperature=0.2):
    creds = get_credentials()
    key = creds.get("groq_api_key") or os.getenv("GROQ_API_KEY", "").strip()
    if not key:
        raise RuntimeError(
            "GROQ_API_KEY is not set. Open the web dashboard (Settings tab) and "
            "paste your Groq API key, or put it in .env.")
    client = Groq(api_key=key)
    model = (creds.get("groq_model") or os.getenv("GROQ_MODEL") or "openai/gpt-oss-120b").strip()
    # Reasoning models spend part of max_tokens on internal reasoning;
    # if the reply comes back empty, retry with a bigger budget once.
    for budget in (max_tokens, max(8192, max_tokens * 3)):
        response = client.chat.completions.create(
            model=model, messages=messages,
            max_tokens=budget, temperature=temperature,
        )
        content = (response.choices[0].message.content or "").strip()
        if content:
            return content
    raise RuntimeError(f"Groq model {model} returned an empty response. The model may be out of token budget — increase max_tokens or check the model name in .env.")


def parse_repair_json(raw):
    start, end = raw.find("{"), raw.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("AI did not return valid JSON. No file was changed.")
    data = json.loads(raw[start:end + 1])
    if not isinstance(data.get("replacement"), str) or not data["replacement"].strip():
        raise ValueError("AI response did not include complete replacement file text.")
    return {"explanation": str(data.get("explanation", "No explanation provided.")),
            "replacement": data["replacement"]}
