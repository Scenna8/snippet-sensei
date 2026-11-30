"""MongoDB connection helpers."""
import os

from pymongo import DESCENDING, MongoClient

_client = None
_db = None


def get_db():
    global _client, _db
    if _db is None:
        uri = os.environ.get("MONGO_URI", "mongodb://localhost:27017")
        _client = MongoClient(uri, serverSelectionTimeoutMS=5000)
        _db = _client[os.environ.get("MONGO_DB", "snippet_sensei")]
        ensure_indexes(_db)
    return _db


def set_db(db):
    """Used by tests to inject a mongomock database."""
    global _db
    _db = db
    ensure_indexes(db)


def ensure_indexes(db):
    db.snippets.create_index([("created_at", DESCENDING)])
    db.snippets.create_index("language")
    db.snippets.create_index("favorite")
    db.logs.create_index([("created_at", DESCENDING)])
