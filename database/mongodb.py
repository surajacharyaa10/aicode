import os
from pathlib import Path
from functools import lru_cache
from pymongo import MongoClient, ASCENDING
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

@lru_cache(maxsize=1)
def get_db():
    uri = os.getenv("MONGODB_URI", "").strip()
    if not uri:
        # Fallback to local if URI is missing
        uri = "mongodb://localhost:27017/"

    try:
        client = MongoClient(uri, serverSelectionTimeoutMS=5000)
        client.admin.command("ping")
        db_name = os.getenv("MONGODB_DB", "autocode_ai")
        db = client[db_name]
        db.sources.create_index([("source_id", ASCENDING)], unique=True)
        db.chunks.create_index([("source_id", ASCENDING)])
        return db
    except Exception as e:
        raise RuntimeError(f"Could not connect to MongoDB at {uri}: {e}")

def save_source(source_id, name, kind, origin, text, chunks):
    db = get_db()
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
    for doc in get_db().chunks.find({}, {"_id": 0}).limit(6000):
        words = set(w.lower().strip(".,:;!?()[]{}\"'") for w in doc.get("text", "").split())
        score = len(terms & words)
        if score:
            scored.append((score, doc))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [d for _, d in scored[:limit]]

def list_sources():
    return list(get_db().sources.find({}, {"_id": 0}).sort("name", 1))

def delete_source(source_id):
    db = get_db()
    db.sources.delete_one({"source_id": source_id})
    db.chunks.delete_many({"source_id": source_id})
