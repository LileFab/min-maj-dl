from urllib.parse import quote

from requests import get

from app.clients.http import request
from app.constants import SPOTIFY_API_URL, SPOTIFY_ME_PLAYLISTS_URL


def _headers(access_token: str) -> dict:
    return {"Authorization": f"Bearer {access_token}"}


def get_playlists(access_token: str):
    """Playlists de l'utilisateur connecté (toutes les pages)"""
    playlists = []
    url = SPOTIFY_ME_PLAYLISTS_URL
    while url:
        resp = get(url, headers=_headers(access_token), timeout=15)
        resp.raise_for_status()
        data = resp.json()

        for pl in data.get("items", []):
            if not pl:
                continue
            # Le compteur de titres s'appelle "tracks" ou "items" selon la version de l'API
            counter = pl.get("items") or pl.get("tracks") or {}
            playlists.append(
                {
                    "id": pl.get("id") or "",
                    "name": pl.get("name") or "",
                    "dl_url": pl["external_urls"]["spotify"],
                    "track_count": counter.get("total", 0) if isinstance(counter, dict) else 0,
                    "owner": (pl.get("owner") or {}).get("display_name") or "",
                    "owner_id": (pl.get("owner") or {}).get("id") or "",
                    "collaborative": bool(pl.get("collaborative")),
                }
            )
        url = data.get("next")
    return playlists


def get_me_id(access_token: str) -> str:
    return request("GET", f"{SPOTIFY_API_URL}/me", headers=_headers(access_token)).json()["id"]


def _track(item: dict) -> dict:
    return {
        "uri": item.get("uri") or "",
        "title": item.get("name") or "",
        "artists": [a.get("name") or "" for a in item.get("artists") or []],
        "duration_ms": item.get("duration_ms") or 0,
        "isrc": (item.get("external_ids") or {}).get("isrc") or "",
    }


def get_playlist(access_token: str, playlist_id: str) -> dict:
    """Nom et titres d'une playlist dont l'utilisateur est propriétaire ou collaborateur
    (depuis février 2026, Spotify ne renvoie le contenu que de celles-là)"""
    pid = quote(playlist_id, safe="")
    info = request(
        "GET", f"{SPOTIFY_API_URL}/playlists/{pid}",
        params={"fields": "name,external_urls"}, headers=_headers(access_token),
    ).json()

    tracks = []
    url = f"{SPOTIFY_API_URL}/playlists/{pid}/items?limit=50"
    while url:
        data = request("GET", url, headers=_headers(access_token)).json()
        for entry in data.get("items", []):
            # "item" depuis février 2026, "track" avant
            item = (entry or {}).get("item") or (entry or {}).get("track")
            if not item or item.get("type", "track") != "track":
                continue  # titre supprimé, épisode de podcast...
            tracks.append(_track(item))
        url = data.get("next")

    return {
        "name": info.get("name") or "",
        "url": (info.get("external_urls") or {}).get("spotify") or "",
        "tracks": tracks,
    }


def search_tracks(access_token: str, query: str, limit: int = 10) -> list[dict]:
    """Max 10 résultats depuis février 2026"""
    data = request(
        "GET", f"{SPOTIFY_API_URL}/search",
        params={"q": query, "type": "track", "limit": min(limit, 10)},
        headers=_headers(access_token),
    ).json()
    return [_track(t) for t in (data.get("tracks") or {}).get("items") or [] if t]


def create_playlist(access_token: str, name: str, description: str, public: bool = False) -> dict:
    data = request(
        "POST", f"{SPOTIFY_API_URL}/me/playlists",
        json={"name": name, "description": description, "public": public},
        headers=_headers(access_token),
    ).json()
    return {"id": data["id"], "url": (data.get("external_urls") or {}).get("spotify") or ""}


def add_tracks(access_token: str, playlist_id: str, uris: list[str]) -> None:
    pid = quote(playlist_id, safe="")
    for i in range(0, len(uris), 100):  # 100 titres max par requête
        request(
            "POST", f"{SPOTIFY_API_URL}/playlists/{pid}/items",
            json={"uris": uris[i:i + 100]}, headers=_headers(access_token),
        )
