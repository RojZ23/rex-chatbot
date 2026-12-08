# movies.py
# Live movie & TV data from TMDB (The Movie Database).
# Gemini can call the two functions at the bottom (lookup_title, whats_new)
# whenever a question needs real, current facts.
import os
import time
from contextvars import ContextVar
import requests

BASE = "https://api.themoviedb.org/3"
CACHE_SECONDS = 600          # remember answers for 10 minutes (saves requests)
_cache = {}                  # tiny in-memory cache: {request: (time, data)}


def _get(path, params=None):
    """Call TMDB. Returns the JSON data, or {"error": "..."} if something fails."""
    token = (os.environ.get("TMDB_READ_ACCESS_TOKEN") or "").strip().strip('"').strip("'")
    if not token:
        return {"error": "Movie database is not configured."}

    key = (path, tuple(sorted((params or {}).items())))
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < CACHE_SECONDS:
        return hit[1]

    try:
        r = requests.get(
            BASE + path,
            params=params,
            headers={"Authorization": f"Bearer {token}", "accept": "application/json"},
            timeout=8,
        )
        if r.status_code == 401:
            return {"error": "Movie database rejected the access token."}
        r.raise_for_status()
        data = r.json()
    except Exception as e:
        print(f"TMDB error on {path}: {e}", flush=True)   # shows in Vercel logs
        return {"error": "Couldn't reach the movie database."}

    if len(_cache) > 200:
        _cache.clear()
    _cache[key] = (time.time(), data)
    return data


# ---------------------------------------------------------------
# Pictures. The tools quietly collect poster and actor photo URLs here.
# app.py hands them to the web page next to Rex's reply, so Gemini never
# has to write (or invent) image links itself.
# ---------------------------------------------------------------
IMG_BASE = "https://image.tmdb.org/t/p/"
MAX_IMAGES = 8
_images = ContextVar("rex_images", default=None)


def start_image_collection():
    """Call once at the start of each chat request."""
    _images.set([])


def collected_images():
    """Pictures gathered by the tools during this request."""
    return list(_images.get() or [])


def _add_image(path, size, caption, kind):
    """Remember one TMDB picture (skips missing ones and duplicates)."""
    bucket = _images.get()
    if bucket is None or not path or len(bucket) >= MAX_IMAGES:
        return
    url = f"{IMG_BASE}{size}{path}"
    if any(i["url"] == url for i in bucket):
        return
    bucket.append({"url": url, "caption": caption or "", "kind": kind})


def _short(text, limit=500):
    """Trim long descriptions so we don't send too much text to Gemini."""
    text = (text or "").strip()
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + "..."


# ---------------------------------------------------------------
# TOOL 1: look up one movie or TV series
# (Gemini reads the docstring to decide when to use this function)
# ---------------------------------------------------------------
def lookup_title(title: str) -> dict:
    """Look up a specific movie or TV series by name and return up-to-date facts:
    release date, director or creator, main cast, rating, genres, plot summary,
    and for TV shows the number of seasons, status and next episode.
    Use this for ANY question about a specific film or series.

    Args:
        title: The movie or TV series name, e.g. "The Thing" or "Stranger Things".
    """
    found = _get("/search/multi", {"query": title, "include_adult": "false"})
    if "error" in found:
        return found
    results = [r for r in found.get("results", []) if r.get("media_type") in ("movie", "tv")]
    if not results:
        return {"found": False, "note": f"No movie or series found for '{title}'."}

    top = results[0]
    kind = top["media_type"]
    d = _get(f"/{kind}/{top['id']}", {"append_to_response": "credits"})
    if "error" in d:
        return d

    credits = d.get("credits", {})
    cast = [c["name"] for c in credits.get("cast", [])[:5]]

    # Pictures for the page: the poster, then the top 3 actors' photos
    _add_image(d.get("poster_path"), "w342", d.get("title") or d.get("name"), "poster")
    for c in credits.get("cast", [])[:3]:
        _add_image(c.get("profile_path"), "w185", c.get("name"), "person")
    info = {
        "found": True,
        "type": "movie" if kind == "movie" else "tv series",
        "title": d.get("title") or d.get("name"),
        "tagline": d.get("tagline"),
        "overview": _short(d.get("overview")),
        "genres": [g["name"] for g in d.get("genres", [])],
        "status": d.get("status"),
        "tmdb_rating_out_of_10": round(d.get("vote_average", 0), 1),
        "tmdb_vote_count": d.get("vote_count"),
        "top_cast": cast,
        "other_matches": [(r.get("title") or r.get("name")) for r in results[1:4]],
    }
    if kind == "movie":
        info["release_date"] = d.get("release_date")
        info["runtime_minutes"] = d.get("runtime")
        info["director"] = [c["name"] for c in credits.get("crew", []) if c.get("job") == "Director"]
        info["part_of_franchise"] = (d.get("belongs_to_collection") or {}).get("name")
    else:
        info["first_air_date"] = d.get("first_air_date")
        info["last_air_date"] = d.get("last_air_date")
        info["creators"] = [c["name"] for c in d.get("created_by", [])]
        info["seasons"] = d.get("number_of_seasons")
        info["episodes"] = d.get("number_of_episodes")
        nxt = d.get("next_episode_to_air") or {}
        info["next_episode_date"] = nxt.get("air_date")
    return info


# ---------------------------------------------------------------
# TOOL 2: what's new / popular right now
# ---------------------------------------------------------------
def whats_new(list_name: str) -> dict:
    """Get a current list of movies or TV shows. Use this for questions like
    "what's in cinemas", "what's trending", "what's coming soon".

    Args:
        list_name: One of "trending" (movies and shows this week), "now_playing"
            (movies in cinemas), "upcoming" (movies coming soon), or
            "tv_on_the_air" (series currently airing new episodes).
    """
    paths = {
        "trending": "/trending/all/week",
        "now_playing": "/movie/now_playing",
        "upcoming": "/movie/upcoming",
        "tv_on_the_air": "/tv/on_the_air",
    }
    if list_name not in paths:
        return {"error": f"Unknown list. Choose from: {', '.join(paths)}"}
    data = _get(paths[list_name])
    if "error" in data:
        return data
    items = []
    for r in data.get("results", [])[:8]:
        _add_image(r.get("poster_path"), "w185", r.get("title") or r.get("name"), "poster")
        items.append({
            "title": r.get("title") or r.get("name"),
            "type": "tv series" if (r.get("media_type") == "tv" or "name" in r and "title" not in r) else "movie",
            "date": r.get("release_date") or r.get("first_air_date"),
            "tmdb_rating": round(r.get("vote_average", 0), 1),
        })
    return {"list": list_name, "items": items}


# ---------------------------------------------------------------
# TOOL 3: best-rated titles in a genre
# ---------------------------------------------------------------
MOVIE_GENRES = {
    "action": 28, "adventure": 12, "animation": 16, "comedy": 35, "crime": 80,
    "documentary": 99, "drama": 18, "family": 10751, "fantasy": 14, "history": 36,
    "horror": 27, "music": 10402, "mystery": 9648, "romance": 10749,
    "science fiction": 878, "thriller": 53, "war": 10752, "western": 37,
}
TV_GENRES = {
    "action": 10759, "adventure": 10759, "animation": 16, "comedy": 35, "crime": 80,
    "documentary": 99, "drama": 18, "family": 10751, "fantasy": 10765, "mystery": 9648,
    "science fiction": 10765, "war": 10768, "western": 37,
}


def top_rated_by_genre(genre: str, media: str = "movie") -> dict:
    """Get the best-rated movies or TV series in a genre, according to TMDB voters.
    Use this for questions like "best horror films", "top sci-fi series",
    or "what comedy should I watch".

    Args:
        genre: A genre such as "horror", "comedy", "drama", "science fiction",
            "thriller", "romance", "animation", "action", "crime", "war" or "western".
        media: "movie" (default) or "tv" for series.
    """
    media = "tv" if media.lower().strip() in ("tv", "series", "show", "shows") else "movie"
    name = genre.lower().strip().replace("sci-fi", "science fiction").replace("scifi", "science fiction")
    table = TV_GENRES if media == "tv" else MOVIE_GENRES
    if name not in table:
        return {"error": f"Unknown genre. Choose from: {', '.join(table)}"}
    data = _get(f"/discover/{media}", {
        "with_genres": str(table[name]),
        "sort_by": "vote_average.desc",
        "vote_count.gte": "500" if media == "tv" else "2000",   # skip obscure, few-vote titles
        "include_adult": "false",
    })
    if "error" in data:
        return data
    items = []
    for r in data.get("results", [])[:8]:
        date = r.get("release_date") or r.get("first_air_date") or ""
        _add_image(r.get("poster_path"), "w185", r.get("title") or r.get("name"), "poster")
        items.append({
            "title": r.get("title") or r.get("name"),
            "year": date[:4],
            "tmdb_rating": round(r.get("vote_average", 0), 1),
        })
    return {"genre": name, "type": media, "top_rated_by_voters": items}


# Gemini gets this list of tools
MOVIE_TOOLS = [lookup_title, whats_new, top_rated_by_genre]
