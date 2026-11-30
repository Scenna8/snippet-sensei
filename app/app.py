"""Snippet Sensei — Flask REST API + static frontend."""
import re
from datetime import datetime, timezone

from bson import ObjectId
from bson.errors import InvalidId
from flask import Flask, jsonify, render_template, request

import ai
from db import get_db

MAX_CODE_CHARS = 10_000
LEVELS = {"beginner", "intermediate", "expert"}
EDITABLE_FIELDS = {"title", "notes", "tags", "favorite"}

app = Flask(__name__)


# ---------- helpers ----------

def now():
    return datetime.now(timezone.utc)


def error(message, status=400, field=None):
    body = {"error": message}
    if field:
        body["field"] = field
    return jsonify(body), status


def serialize(doc):
    doc = dict(doc)
    doc["id"] = str(doc.pop("_id"))
    for key in ("created_at", "updated_at"):
        if isinstance(doc.get(key), datetime):
            doc[key] = doc[key].isoformat()
    return doc


def parse_id(snippet_id):
    try:
        return ObjectId(snippet_id)
    except (InvalidId, TypeError):
        return None


def log_ai_call(snippet_id, result=None, err=None):
    get_db().logs.insert_one({
        "snippet_id": snippet_id,
        "model": result["model"] if result else None,
        "latency_ms": result["latency_ms"] if result else None,
        "ok": err is None,
        "error": str(err) if err else None,
        "created_at": now(),
    })


def validate_explain_input(data):
    code = (data.get("code") or "")
    if not code.strip():
        return None, error("Paste some code to explain.", field="code")
    if len(code) > MAX_CODE_CHARS:
        return None, error(f"Snippet is too long ({len(code)} chars). Max is {MAX_CODE_CHARS}.", field="code")
    level = (data.get("level") or "intermediate").lower()
    if level not in LEVELS:
        return None, error(f"Level must be one of: {', '.join(sorted(LEVELS))}.", field="level")
    language = (data.get("language") or "auto").strip().lower()[:30] or "auto"
    title = (data.get("title") or "").strip()[:120]
    return {"code": code, "level": level, "language": language, "title": title}, None


def clean_tags(tags):
    if not isinstance(tags, list):
        return None
    out = []
    for t in tags:
        t = str(t).strip().lower()[:30]
        if t and t not in out:
            out.append(t)
    return out[:10]


# ---------- pages ----------

@app.get("/")
def index():
    return render_template("index.html")


# ---------- REST API ----------

@app.get("/api/health")
def health():
    try:
        get_db().command("ping")
        db_ok = True
    except Exception:
        db_ok = False
    return jsonify({"status": "ok" if db_ok else "degraded", "db": db_ok, "ai_mode": "mock" if ai.is_mock_mode() else "live"}), (200 if db_ok else 503)


@app.post("/api/snippets")
def create_snippet():
    data = request.get_json(silent=True) or {}
    clean, err = validate_explain_input(data)
    if err:
        return err

    try:
        result = ai.explain_code(clean["code"], clean["language"], clean["level"])
    except ai.AIError as e:
        log_ai_call(None, err=e)
        return error(str(e), status=502)

    exp = result["explanation"]
    ts = now()
    doc = {
        "title": clean["title"] or exp.get("title") or "Untitled snippet",
        "language": exp.get("language") if clean["language"] == "auto" else clean["language"],
        "code": clean["code"],
        "level": clean["level"],
        "explanation": exp,
        "tags": clean_tags(exp.get("tags", [])) or [],
        "notes": "",
        "favorite": False,
        "model": result["model"],
        "latency_ms": result["latency_ms"],
        "created_at": ts,
        "updated_at": ts,
    }
    inserted = get_db().snippets.insert_one(doc)
    log_ai_call(str(inserted.inserted_id), result=result)
    doc["_id"] = inserted.inserted_id
    return jsonify(serialize(doc)), 201


@app.get("/api/snippets")
def list_snippets():
    query = {}
    q = (request.args.get("q") or "").strip()
    if q:
        rx = {"$regex": re.escape(q), "$options": "i"}
        query["$or"] = [{"title": rx}, {"code": rx}, {"tags": rx}, {"notes": rx}]
    language = (request.args.get("language") or "").strip().lower()
    if language:
        query["language"] = language
    if request.args.get("favorite") in ("1", "true"):
        query["favorite"] = True

    # List view omits the full explanation to keep the payload small.
    projection = {"explanation": 0}
    docs = get_db().snippets.find(query, projection).sort("created_at", -1).limit(200)
    return jsonify([serialize(d) for d in docs])


@app.get("/api/snippets/languages")
def list_languages():
    return jsonify(sorted(l for l in get_db().snippets.distinct("language") if l))


@app.get("/api/snippets/<snippet_id>")
def get_snippet(snippet_id):
    oid = parse_id(snippet_id)
    doc = get_db().snippets.find_one({"_id": oid}) if oid else None
    if not doc:
        return error("Snippet not found.", status=404)
    return jsonify(serialize(doc))


@app.patch("/api/snippets/<snippet_id>")
def update_snippet(snippet_id):
    oid = parse_id(snippet_id)
    if not oid:
        return error("Snippet not found.", status=404)
    data = request.get_json(silent=True) or {}
    unknown = set(data) - EDITABLE_FIELDS
    if unknown:
        return error(f"Cannot edit field(s): {', '.join(sorted(unknown))}.")
    if not data:
        return error("Nothing to update.")

    update = {}
    if "title" in data:
        title = str(data["title"]).strip()
        if not title:
            return error("Title cannot be empty.", field="title")
        update["title"] = title[:120]
    if "notes" in data:
        update["notes"] = str(data["notes"])[:2000]
    if "tags" in data:
        tags = clean_tags(data["tags"])
        if tags is None:
            return error("Tags must be a list of strings.", field="tags")
        update["tags"] = tags
    if "favorite" in data:
        if not isinstance(data["favorite"], bool):
            return error("Favorite must be true or false.", field="favorite")
        update["favorite"] = data["favorite"]
    update["updated_at"] = now()

    doc = get_db().snippets.find_one_and_update({"_id": oid}, {"$set": update}, return_document=True)
    if not doc:
        return error("Snippet not found.", status=404)
    return jsonify(serialize(doc))


@app.delete("/api/snippets/<snippet_id>")
def delete_snippet(snippet_id):
    oid = parse_id(snippet_id)
    res = get_db().snippets.delete_one({"_id": oid}) if oid else None
    if not res or res.deleted_count == 0:
        return error("Snippet not found.", status=404)
    return "", 204


@app.post("/api/snippets/<snippet_id>/explain")
def reexplain_snippet(snippet_id):
    """Re-run the AI on an existing snippet, e.g. at a different level."""
    oid = parse_id(snippet_id)
    doc = get_db().snippets.find_one({"_id": oid}) if oid else None
    if not doc:
        return error("Snippet not found.", status=404)
    data = request.get_json(silent=True) or {}
    level = (data.get("level") or doc.get("level") or "intermediate").lower()
    if level not in LEVELS:
        return error(f"Level must be one of: {', '.join(sorted(LEVELS))}.", field="level")

    try:
        result = ai.explain_code(doc["code"], doc.get("language", "auto"), level)
    except ai.AIError as e:
        log_ai_call(snippet_id, err=e)
        return error(str(e), status=502)

    log_ai_call(snippet_id, result=result)
    updated = get_db().snippets.find_one_and_update(
        {"_id": oid},
        {"$set": {
            "level": level,
            "explanation": result["explanation"],
            "model": result["model"],
            "latency_ms": result["latency_ms"],
            "updated_at": now(),
        }},
        return_document=True,
    )
    return jsonify(serialize(updated))


@app.get("/api/logs")
def list_logs():
    docs = get_db().logs.find().sort("created_at", -1).limit(50)
    return jsonify([serialize(d) for d in docs])


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
