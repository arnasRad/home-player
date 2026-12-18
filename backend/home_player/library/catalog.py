from hashlib import sha256
from pathlib import Path


def media_id(path):
    return sha256(path.encode("utf-8", errors="surrogateescape")).hexdigest()


def media_card(row):
    return {
        "id": media_id(row["path"]), "title": row["title"], "kind": row["kind"],
        "name": Path(row["path"]).name, "available": Path(row["path"]).is_file(),
        "videoPosition": 0 if row["complete"] else row["position"] or 0,
        "audioPosition": row["listening_position"] or 0,
        "listeningUpdated": row["listening_updated"] or 0,
        "series": row["series"], "season": row["season"], "episode": row["episode"],
        "artist": row.get("artist"), "album": row.get("album"), "duration": row.get("duration"),
        "description": row.get("description"), "year": row.get("year"), "source": row.get("source"),
        "prepared": row.get("preparation_state"), "preparationMessage": row.get("preparation_message"),
        "youtube": row.get("youtube", False), "imported": bool(row.get("imported")),
        "watched": bool(row["complete"]), "arrival": row.get("arrival"),
        "artwork": bool(row.get("artwork") or row.get("thumbnail")),
    }
