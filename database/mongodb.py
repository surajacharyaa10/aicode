import os
from functools import lru_cache
from pymongo import MongoClient, ASCENDING
from dotenv import load_dotenv

from config import get_credentials, version

load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))

# Cache key includes the credential version, so saving new credentials in the
# dashboard automatically picks up a fresh connection on the next call.
@lru_cache(maxsize=4)
def get_db(cred_version=0):
    v = version()
    creds = get_credentials()
    uri = creds.get("mongodb_uri") or os.getenv("MONGODB_URI", "").strip()
    if not uri:
        raise RuntimeError(
            "MONGODB_URI is not set. Open the web dashboard (Settings tab) and "
            "paste your MongoDB connection string, or create a .env file.")
    db_name = creds.get("mongodb_db") or os.getenv("MONGODB_DB", "autocode_ai")
    client = MongoClient(uri, serverSelectionTimeoutMS=5000)
    client.admin.command("ping")
    db = client[db_name]
    db.sources.create_index([("source_id", ASCENDING)], unique=True)
    db.chunks.create_index([("source_id", ASCENDING)])
    return db

def db():
    """Connection that always reflects the latest saved credentials."""
    return get_db(version())

def save_source(source_id, name, kind, origin, text, chunks):
    db = db()
    db.sources.update_one({"source_id": source_id},
        {"$set": {"source_id": source_id, "name": name, "kind": kind,
                  "origin": origin, "text_chars": len(text)}}, upsert=True)
    db.chunks.delete_many({"source_id": source_id})
    if chunks:
        db.chunks.insert_many([{"source_id": source_id, "source_name": name,
            "kind": kind, "origin": origin, "chunk_index": i, "text": chunk}
            for i, chunk in enumerate(chunks)])

def search_chunks(query, limit=5):
    terms = {w.lower().strip(".,:;!?()[]{}\"'") for w in query.split() if len(w) > 2}
    if not terms:
        return []
    scored = []
    for doc in db().chunks.find({}, {"_id": 0}).limit(6000):
        words = set(w.lower().strip(".,:;!?()[]{}\"'") for w in doc.get("text", "").split())
        score = len(terms & words)
        if score:
            scored.append((score, doc))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [d for _, d in scored[:limit]]

def list_sources():
    return list(db().sources.find({}, {"_id": 0}).sort("name", 1))

def delete_source(source_id):
    conn = db()
    conn.sources.delete_one({"source_id": source_id})
    conn.chunks.delete_many({"source_id": source_id})
