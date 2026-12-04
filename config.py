"""Central credential store for AutoCode AI.

Priority: values saved via the web dashboard (data/credentials.json) override
environment variables. This keeps the repo and the desktop free of secrets:
a fresh clone works out of the box, and the user pastes their MongoDB URI
and Groq key into the web Settings tab once; they persist in a Docker volume.
"""
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_DIR = Path(os.getenv("AUTOCODE_DATA_DIR", str(ROOT / "data")))
CRED_FILE = DATA_DIR / "credentials.json"

_FIELDS = ("mongodb_uri", "mongodb_db", "groq_api_key", "groq_model")
_DEFAULTS = {"mongodb_db": "autocode_ai", "groq_model": "openai/gpt-oss-120b"}

_version = [0]
_lock = object()


def _from_env():
    return {f: os.getenv(name, "").strip() for f, name in {
        "mongodb_uri": "MONGODB_URI",
        "mongodb_db": "MONGODB_DB",
        "groq_api_key": "GROQ_API_KEY",
        "groq_model": "GROQ_MODEL",
    }.items()}


def _from_file():
    try:
        data = json.loads(CRED_FILE.read_text(encoding="utf-8"))
        return {k: str(v).strip() for k, v in data.items() if k in _FIELDS and str(v).strip()}
    except (OSError, ValueError):
        return {}


def get_credentials():
    """Merged credentials: env first, dashboard-saved values override."""
    merged = dict(_DEFAULTS)
    merged.update({k: v for k, v in _from_env().items() if v})
    merged.update(_from_file())
    return merged


def save_credentials(**values):
    """Persist values chosen in the dashboard. Returns the merged set."""
    clean = {k: str(v).strip() for k, v in values.items() if k in _FIELDS and str(v).strip()}
    if clean:
        CRED_FILE.parent.mkdir(parents=True, exist_ok=True)
        data = _from_file()
        data.update(clean)
        CRED_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
        _bump()
    return get_credentials()


def _bump():
    _version[0] += 1


def version():
    """Changes whenever credentials change, so connection caches can refresh."""
    return _version[0]


def mask(value):
    """Show only the ends of a secret in UIs."""
    value = (value or "").strip()
    if len(value) <= 8:
        return "set" if value else ""
    return value[:4] + "..." + value[-4:]
