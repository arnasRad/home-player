import unicodedata
from pathlib import Path

from .catalog import media_card, media_id


HOME_ROW_SIZE = 12


def video_groups(videos):
    standalone, series = [], {}
    for row in videos:
        if row["series"]:
            series.setdefault(row["series"].casefold(), []).append(row)
        else:
            standalone.append(row)
    for episodes in series.values():
        episodes.sort(key=lambda row: (row["season"], row["episode"], row["path"].casefold()))
    return standalone, series


def recent_videos(videos):
    seen = set()
    cards = []
    for row in sorted(videos, key=lambda row: row["arrival"], reverse=True):
        title = row["series"]
        if title:
            key = title.casefold()
            if key in seen:
                continue
            seen.add(key)
        cards.append((title or row["title"], row, title))
        if len(cards) >= HOME_ROW_SIZE:
            break
    return cards


def episode_label(row):
    return f"S{row['season']:02}E{row['episode']:02} · {row['title']}"


def normalized(value):
    value = unicodedata.normalize("NFKD", str(value or "").casefold())
    return "".join(char for char in value if not unicodedata.combining(char))


def search_groups(library, query):
    terms = normalized(query).split()

    def matches(*values):
        text = " ".join(map(normalized, values))
        return all(term in text for term in terms)

    movies, series = video_groups(library.videos())
    groups = []
    shows, episodes = [], []
    for rows in series.values():
        first = rows[0]
        name = first["series"]
        if matches(name):
            shows.append((name, f"{len(rows)} episode{'s' if len(rows) != 1 else ''}",
                          first, ("series", first["path"])))
        for row in rows:
            title = episode_label(row)
            if matches(name, title, Path(row["path"]).stem, row.get("description")):
                episodes.append((title, name, row, ("video", row["path"])))
    groups.append(("Series", shows))
    groups.append(("Movies and videos", [
        (row["title"], str(row.get("year") or ""), row, ("video", row["path"]))
        for row in movies
        if matches(row["title"], row.get("year"), row.get("description"), Path(row["path"]).stem)
    ]))
    groups.append(("Episodes", episodes))
    groups.append(("Tracks", [
        (row["title"], " · ".join(value for value in (row.get("artist"), row.get("album")) if value),
         row, ("audio", row["path"]))
        for row in library.tracks()
        if matches(row["title"], row.get("artist"), row.get("album"), Path(row["path"]).stem)
    ]))
    groups.append(("Collections", [
        (row["name"], "Collection", dict(row), ("collection", row["id"]))
        for row in library.collections.list() if matches(row["name"], row["description"])
    ]))
    return groups


def catalog_snapshot(library, resolve):
    videos, tracks = library.videos(), library.tracks()
    movies, groups = video_groups(videos)
    watching = library.continue_watching(movies, {rows[0]["series"]: rows for rows in groups.values()})
    listening = sorted((row for row in tracks if row["listening_position"] is not None),
                       key=lambda row: -row["listening_updated"])
    recent_music = sorted(tracks, key=lambda row: row["arrival"], reverse=True)
    shelves = [{"id": resolve(row), "label": title or row["title"]} for row, title in watching]
    featured = next((resolve(row) for row, _ in watching if Path(row["path"]).is_file()), None)
    home_watching = [item for item in shelves if item["id"] != featured][:HOME_ROW_SIZE - bool(featured)]
    all_rows = {row["path"]: row for row in videos + tracks}
    return {
        "items": [dict(media_card(row), id=resolve(row)) for row in all_rows.values()],
        "watching": home_watching,
        "watchingAll": shelves,
        "featured": featured,
        "listening": [resolve(row) for row in listening[:HOME_ROW_SIZE]],
        "recentVideos": [{"id": resolve(row), "label": title, "series": series}
                         for title, row, series in recent_videos(videos)],
        "recentMusic": [resolve(row) for row in recent_music[:HOME_ROW_SIZE]],
        "videos": [resolve(row) for row in movies],
        "tracks": [resolve(row) for row in tracks],
        "series": [{"name": rows[0]["series"],
                    "art": resolve(next((row for row in rows if row.get("artwork")),
                                        next((row for row in rows if row["thumbnail"]), rows[0]))),
                    "description": next((row["series_description"] for row in rows
                                         if row.get("series_description")), None),
                    "episodes": [{"id": resolve(row), "season": row["season"], "label": episode_label(row)}
                                 for row in rows],
                    "continue": next((resolve(row) for row, title in watching
                                      if title == rows[0]["series"]), None)}
                   for _, rows in sorted(groups.items())],
        "collections": [{"id": row["id"], "name": row["name"], "description": row["description"],
                         "artwork": bool(row["artwork"]),
                         "tracks": [resolve(track) for track in library.tracks(row["id"])],
                         "modes": {media_id(path): mode for path, mode in library.collections.modes(row["id"]).items()}}
                        for row in library.collections.list()],
        "roots": [dict(row) for row in library.roots()],
    }


def search(library, query):
    groups = []
    for group, rows in search_groups(library, query):
        if rows:
            groups.append({"name": group, "rows": [
                {"title": title, "description": detail, "kind": target[0],
                 "id": target[1] if target[0] == "collection" else media_id(target[1]),
                 "series": row.get("series") if target[0] == "series" else None}
                for title, detail, row, target in rows
            ]})
    return groups
