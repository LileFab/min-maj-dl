from urllib.parse import quote

from app.clients.http import request
from app.constants import (
    SOUNDCLOUD_API_URL,
    SOUNDCLOUD_USER_BASE,
    SOUNDCLOUD_PLAYLIST_START_URL,
    SOUNDCLOUD_PLAYLIST_END_URL,
    SOUNDCLOUD_LIKES_END_URL
)
from requests import get


def _collection(data) -> list[dict]:
    """L'API renvoie soit une liste nue, soit {"collection": [...], "next_href": ...}"""
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        return data.get("collection") or []
    return []

def get_playlists(user_id: int, access_token: str):
    url = f"{SOUNDCLOUD_PLAYLIST_START_URL}{SOUNDCLOUD_USER_BASE}{user_id}{SOUNDCLOUD_PLAYLIST_END_URL}"
    resp = get(url, headers={"Authorization": f"Bearer {access_token}"}, timeout=15)
    resp.raise_for_status()
    data = resp.json()

    items = _collection(data)

    urns = [
        {
            "urn": pl.get("urn"),
            "title": pl.get("title"),
            "permalink_url": pl.get("permalink_url"),
            "duration": pl.get("duration"),
            "track_count": pl.get("track_count"),
            "last_modified": pl.get("last_modified"),
        }
        for pl in items
    ]
    return urns


def get_username(user_id: int, access_token: str):
    url = f"{SOUNDCLOUD_PLAYLIST_START_URL}{SOUNDCLOUD_USER_BASE}{str(user_id)}"
    resp = get(url, headers={"Authorization": f"Bearer {access_token}"}, timeout=15)

    resp.raise_for_status()
    data = resp.json()

    return data["permalink"]

def get_likes(user_id: int, access_token: str):
    url = f"{SOUNDCLOUD_PLAYLIST_START_URL}{SOUNDCLOUD_USER_BASE}{user_id}{SOUNDCLOUD_LIKES_END_URL}"
    resp = get(url, headers={"Authorization": f"Bearer {access_token}"}, timeout=15)
    resp.raise_for_status()
    data = resp.json()

    items = _collection(data)

    urns = [
        {
            "title": pl.get("title"),
            "permalink_url": pl.get("permalink_url"),
            "duration": pl.get("duration"),
            "purchase_title": pl.get("purchase_title"),
            "purchase_url": pl.get("purchase_url"),
            "genre": pl.get("genre"),
            "artwork_url": pl.get("artwork_url")
        }
        for pl in items
    ]
    return urns


# --- Transferts (token utilisateur ou client_credentials) ---


def _headers(access_token: str) -> dict:
    return {"Authorization": f"OAuth {access_token}", "Accept": "application/json; charset=utf-8"}


def _paginate(url: str, access_token: str, params: dict | None = None) -> list[dict]:
    """Suit les next_href (linked_partitioning)"""
    items = []
    params = {**(params or {}), "linked_partitioning": "true"}
    while url:
        data = request("GET", url, params=params, headers=_headers(access_token)).json()
        items.extend(_collection(data))
        url = data.get("next_href") if isinstance(data, dict) else None
        params = None  # déjà inclus dans next_href
    return items


def get_my_playlists(access_token: str) -> list[dict]:
    """Playlists du compte connecté, privées comprises (token utilisateur requis)"""
    return [
        {
            "urn": pl.get("urn"),
            "title": pl.get("title") or "",
            "permalink_url": pl.get("permalink_url") or "",
            "track_count": pl.get("track_count") or 0,
        }
        for pl in _paginate(
            f"{SOUNDCLOUD_API_URL}/me/playlists", access_token, {"limit": 200, "show_tracks": "false"}
        )
    ]


def _track(t: dict) -> dict:
    return {
        "urn": t.get("urn") or "",
        "title": t.get("title") or "",
        "username": (t.get("user") or {}).get("username") or "",
        "metadata_artist": t.get("metadata_artist") or "",
        "duration_ms": t.get("duration") or 0,
        "isrc": t.get("isrc") or "",
        "access": t.get("access") or "playable",
    }


def get_playlist(access_token: str, playlist_urn: str) -> dict:
    urn = quote(playlist_urn, safe=":")
    info = request(
        "GET", f"{SOUNDCLOUD_API_URL}/playlists/{urn}",
        params={"show_tracks": "false"}, headers=_headers(access_token),
    ).json()
    tracks = _paginate(
        f"{SOUNDCLOUD_API_URL}/playlists/{urn}/tracks", access_token,
        {"limit": 200, "access": "playable,preview,blocked"},
    )
    return {
        "name": info.get("title") or "",
        "url": info.get("permalink_url") or "",
        "tracks": [_track(t) for t in tracks],
    }


def search_tracks(access_token: str, query: str, limit: int = 20) -> list[dict]:
    data = request(
        "GET", f"{SOUNDCLOUD_API_URL}/tracks",
        params={"q": query, "limit": limit, "access": "playable,preview"},
        headers=_headers(access_token),
    ).json()
    return [_track(t) for t in _collection(data)]


def create_playlist(access_token: str, title: str, description: str, track_urns: list[str]) -> dict:
    data = request(
        "POST", f"{SOUNDCLOUD_API_URL}/playlists",
        json={
            "playlist": {
                "title": title,
                "description": description,
                "sharing": "private",
                "tracks": [{"urn": urn} for urn in track_urns],
            }
        },
        headers=_headers(access_token),
        timeout=60,
    ).json()
    return {"urn": data.get("urn") or "", "url": data.get("permalink_url") or ""}
