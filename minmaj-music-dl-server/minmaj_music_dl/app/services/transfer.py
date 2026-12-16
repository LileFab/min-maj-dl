"""Transfert d'une playlist du compte entre Spotify et SoundCloud.

Chaque titre de la playlist source est recherché sur le service cible ; le
meilleur résultat est retenu s'il ressemble assez (titre, artiste, durée).
Les titres introuvables sont listés dans le suivi du transfert."""

import logging
import re
import threading
from datetime import timedelta

from django.db import connection
from django.utils import timezone
from rapidfuzz import fuzz
from unidecode import unidecode

from app.clients import soundcloud as sc_client
from app.clients import spotify as sp_client
from app.models import PlaylistTransfer
from app.services import credentials as credentials_sv
from app.services import soundcloud_auth as sc_auth_sv
from app.services import spotify_auth as sp_auth_sv
from app.services.soundcloud_auth import SoundcloudNotConnected
from app.services.spotify_auth import SpotifyNotConnected

logger = logging.getLogger(__name__)

SPOTIFY = PlaylistTransfer.SPOTIFY
SOUNDCLOUD = PlaylistTransfer.SOUNDCLOUD
LABELS = dict(PlaylistTransfer.SERVICES)

# SoundCloud refuse les playlists de plus de 500 titres
SOUNDCLOUD_MAX_TRACKS = 500
# Un transfert vivant enregistre sa progression bien plus souvent que ça
STALE_AFTER = timedelta(minutes=15)

MIN_SCORE = 75
MIN_TITLE_SCORE = 70


class TransferError(Exception):
    """Transfert impossible à lancer (message affiché tel quel)"""


# --- Nettoyage des titres ---

# « (Official Video) », « [FREE DL] »... mais on garde « (X Remix) »
_TAG_RE = re.compile(
    r"[(\[][^)\]]*\b(free|dl|download|official|video|audio|lyrics?|clip|out now|premiere|"
    r"hq|hd|4k|visuali[sz]er|explicit|remaster(ed)?)\b[^)\]]*[)\]]",
    re.I,
)
_FEAT_PAREN_RE = re.compile(r"[(\[]\s*(feat|ft|featuring|with)\b\.?[^)\]]*[)\]]", re.I)
_FEAT_BARE_RE = re.compile(r"\s+\b(feat|ft|featuring)\b\.?\s+[^(\[]*", re.I)
_SEPARATORS = (" - ", " – ", " — ")


def _clean(text: str) -> str:
    text = _TAG_RE.sub(" ", text)
    text = _FEAT_PAREN_RE.sub(" ", text)
    text = _FEAT_BARE_RE.sub(" ", text)
    return re.sub(r"\s+", " ", text).strip(" -–—")


def _norm(text: str) -> str:
    text = unidecode(_clean(text)).lower().replace("&", " and ")
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def _split_artist_title(title: str) -> tuple[str, str] | None:
    """« Artiste - Titre », la convention habituelle des titres SoundCloud"""
    for sep in _SEPARATORS:
        if sep in title:
            left, right = title.split(sep, 1)
            if left.strip() and right.strip():
                return left.strip(), right.strip()
    return None


# --- Titres source, sous une forme commune ---


def _from_spotify(track: dict) -> dict:
    return {
        "artists": [a for a in track["artists"] if a],
        "title": track["title"],
        "duration_ms": track["duration_ms"],
        "isrc": track["isrc"],
    }


def _from_soundcloud(track: dict) -> dict:
    split = _split_artist_title(track["title"])
    if split:
        artist, title = split
    else:
        artist, title = track["metadata_artist"] or track["username"], track["title"]
    return {
        "artists": [artist] if artist else [],
        "title": title,
        "duration_ms": track["duration_ms"],
        "isrc": track["isrc"],
    }


def _describe(src: dict) -> dict:
    return {"artist": ", ".join(src["artists"]), "title": src["title"]}


# --- Score de correspondance ---


def _score(src: dict, cand_artists: list[str], cand_titles: list[str], cand_duration_ms: int, cand_isrc: str = "") -> float:
    if src["isrc"] and cand_isrc and src["isrc"].upper() == cand_isrc.upper():
        return 100

    src_title = _norm(src["title"])
    title_score = max(
        (
            max(fuzz.token_sort_ratio(src_title, n), 0.8 * fuzz.token_set_ratio(src_title, n))
            for n in (_norm(t) for t in cand_titles if t)
            if n
        ),
        default=0,
    )

    src_artists = [_norm(a) for a in src["artists"] if _norm(a)]
    cand_norm = [_norm(a) for a in cand_artists if _norm(a)]
    artist_score = max(
        (fuzz.token_set_ratio(a, c) for a in src_artists for c in cand_norm),
        default=50,  # artiste inconnu d'un côté : ni bonus ni pénalité forte
    )

    score = 0.65 * title_score + 0.35 * artist_score
    if src["duration_ms"] and cand_duration_ms:
        diff = abs(src["duration_ms"] - cand_duration_ms) / 1000
        if diff <= 3:
            score += 8
        elif diff <= 10:
            score += 3
        elif diff > 30:
            score -= 20  # autre version (extended, live...)
    return score if title_score >= MIN_TITLE_SCORE else 0


def _best(scored: list[tuple[float, str]]) -> str | None:
    scored = [s for s in scored if s[0] >= MIN_SCORE]
    return max(scored)[1] if scored else None


def _find_on_soundcloud(token: str, src: dict) -> str | None:
    """URN du meilleur titre SoundCloud, ou None"""
    title = _clean(src["title"])
    artist = src["artists"][0] if src["artists"] else ""
    for query in dict.fromkeys(q for q in (f"{artist} {title}".strip(), title) if q):
        scored = []
        for cand in sc_client.search_tracks(token, query):
            if cand["access"] == "blocked" or not cand["urn"]:
                continue
            split = _split_artist_title(cand["title"])
            score = _score(
                src,
                [cand["username"], cand["metadata_artist"], split[0] if split else ""],
                [cand["title"], split[1] if split else ""],
                cand["duration_ms"],
                cand["isrc"],
            )
            if cand["access"] == "preview":
                score -= 3  # extrait de 30 s (titre Go+) : en dernier recours
            scored.append((score, cand["urn"]))
        found = _best(scored)
        if found:
            return found
    return None


def _find_on_spotify(token: str, src: dict) -> str | None:
    """URI du meilleur titre Spotify, ou None"""
    title = _clean(src["title"])
    artist = src["artists"][0] if src["artists"] else ""
    queries = [f"isrc:{src['isrc']}"] if src["isrc"] else []
    queries += [f"{artist} {title}".strip(), f"track:{title}"]
    for query in dict.fromkeys(q for q in queries if q.strip()):
        found = _best(
            [
                (_score(src, cand["artists"], [cand["title"]], cand["duration_ms"], cand["isrc"]), cand["uri"])
                for cand in sp_client.search_tracks(token, query)
                if cand["uri"]
            ]
        )
        if found:
            return found
    return None


# --- Tokens ---


def _spotify_token() -> str:
    return sp_auth_sv.get_or_refresh_sp_token().access_token


def _soundcloud_read_token() -> str:
    """Token utilisateur si le compte est connecté (playlists privées), sinon token d'application"""
    if sc_auth_sv.is_user_connected():
        return sc_auth_sv.get_or_refresh_user_token()
    return sc_auth_sv.get_or_refresh_sc_token().access_token


# --- Playlists proposées comme source ---


def list_source_playlists(service: str) -> list[dict]:
    if service == SPOTIFY:
        token = _spotify_token()
        me = sp_client.get_me_id(token)
        # Spotify ne donne le contenu que des playlists possédées ou collaboratives
        return [
            {"id": pl["id"], "name": pl["name"], "url": pl["dl_url"], "track_count": pl["track_count"]}
            for pl in sp_client.get_playlists(token)
            if pl["id"] and (pl["owner_id"] == me or pl["collaborative"])
        ]

    if service == SOUNDCLOUD:
        if sc_auth_sv.is_user_connected():
            playlists = sc_client.get_my_playlists(sc_auth_sv.get_or_refresh_user_token())
        else:
            creds = credentials_sv.get()
            if not creds or not creds.soundcloud_user_id:
                raise TransferError("Connecte ton compte SoundCloud (ou renseigne ton User ID) dans Réglages")
            playlists = sc_client.get_playlists(
                user_id=creds.soundcloud_user_id,
                access_token=sc_auth_sv.get_or_refresh_sc_token().access_token,
            )
        return [
            {"id": pl["urn"], "name": pl["title"] or "", "url": pl["permalink_url"] or "", "track_count": pl["track_count"] or 0}
            for pl in playlists
            if pl.get("urn")
        ]

    raise TransferError("Service inconnu")


# --- Suivi ---


def _mark_stale() -> None:
    """Un transfert coupé par un redémarrage du serveur resterait « en cours » pour toujours"""
    PlaylistTransfer.objects.filter(
        status__in=[PlaylistTransfer.PENDING, PlaylistTransfer.RUNNING],
        updated_at__lt=timezone.now() - STALE_AFTER,
    ).update(status=PlaylistTransfer.ERROR, message="Interrompu (redémarrage du serveur ?)")


def list_transfers(limit: int = 20) -> list[PlaylistTransfer]:
    _mark_stale()
    return list(PlaylistTransfer.objects.all()[:limit])


def get_transfer(transfer_id: int) -> PlaylistTransfer | None:
    _mark_stale()
    return PlaylistTransfer.objects.filter(id=transfer_id).first()


# --- Lancement ---


def start_transfer(source: str, playlist_id: str) -> PlaylistTransfer:
    if source not in LABELS:
        raise TransferError("Service source inconnu")
    if not playlist_id.strip():
        raise TransferError("Choisis une playlist")
    target = SOUNDCLOUD if source == SPOTIFY else SPOTIFY

    # Vérifié tout de suite pour afficher l'erreur au lieu d'un transfert en échec
    if source == SPOTIFY and not sp_auth_sv.is_connected():
        raise SpotifyNotConnected("Compte Spotify non connecté : connecte-le dans Réglages")
    if target == SPOTIFY and not sp_auth_sv.can_write():
        raise TransferError(
            "Spotify n'autorise pas encore la création de playlists : clique sur « Reconnecter » dans Réglages"
        )
    if target == SOUNDCLOUD and not sc_auth_sv.is_user_connected():
        raise SoundcloudNotConnected(
            "Compte SoundCloud non connecté : clique sur « Connecter SoundCloud » dans Réglages"
        )

    if PlaylistTransfer.objects.filter(
        source=source,
        source_id=playlist_id,
        status__in=[PlaylistTransfer.PENDING, PlaylistTransfer.RUNNING],
        updated_at__gte=timezone.now() - STALE_AFTER,
    ).exists():
        raise TransferError("Cette playlist est déjà en cours de transfert")

    transfer = PlaylistTransfer.objects.create(source=source, target=target, source_id=playlist_id)
    threading.Thread(target=_run, args=(transfer.id,), daemon=True).start()
    return transfer


def _run(transfer_id: int) -> None:
    transfer = PlaylistTransfer.objects.get(id=transfer_id)
    try:
        transfer.status = PlaylistTransfer.RUNNING
        transfer.save()

        if transfer.source == SPOTIFY:
            playlist = sp_client.get_playlist(_spotify_token(), transfer.source_id)
            tracks = [_from_spotify(t) for t in playlist["tracks"]]
            find = lambda src: _find_on_soundcloud(sc_auth_sv.get_or_refresh_user_token(), src)  # noqa: E731
        else:
            playlist = sc_client.get_playlist(_soundcloud_read_token(), transfer.source_id)
            tracks = [_from_soundcloud(t) for t in playlist["tracks"]]
            find = lambda src: _find_on_spotify(_spotify_token(), src)  # noqa: E731

        transfer.source_name = playlist["name"]
        transfer.source_url = playlist["url"]
        transfer.total = len(tracks)
        transfer.save()

        found: list[str] = []
        unmatched: list[dict] = []
        for i, src in enumerate(tracks, 1):
            try:
                match = find(src) if src["title"] else None
            except (SpotifyNotConnected, SoundcloudNotConnected):
                raise
            except Exception:
                logger.exception("Recherche impossible pour %s", src)
                match = None
            if match:
                found.append(match)
            else:
                unmatched.append(_describe(src))

            if i % 5 == 0 or i == len(tracks):
                transfer.processed = i
                transfer.matched = len(found)
                transfer.unmatched = unmatched
                transfer.save(update_fields=["processed", "matched", "unmatched", "updated_at"])

        # Un même titre trouvé deux fois (doublon, versions proches) n'est ajouté qu'une fois
        found = list(dict.fromkeys(found))
        if not found:
            raise TransferError("Aucun titre trouvé : playlist non créée")

        name = playlist["name"] or "Playlist transférée"
        description = f"Transférée depuis {LABELS[transfer.source]} avec MinMajDL"
        notes = []
        if transfer.target == SOUNDCLOUD:
            if len(found) > SOUNDCLOUD_MAX_TRACKS:
                notes.append(f"limitée aux {SOUNDCLOUD_MAX_TRACKS} premiers titres par SoundCloud")
                found = found[:SOUNDCLOUD_MAX_TRACKS]
            created = sc_client.create_playlist(sc_auth_sv.get_or_refresh_user_token(), name, description, found)
        else:
            token = _spotify_token()
            created = sp_client.create_playlist(token, name, description)
            sp_client.add_tracks(token, created["id"], found)

        transfer.target_url = created["url"]
        transfer.status = PlaylistTransfer.DONE
        transfer.message = " · ".join(
            [f"{transfer.matched}/{transfer.total} titres trouvés", "playlist privée", *notes]
        )
    except Exception as e:
        logger.exception("Transfert %s échoué", transfer_id)
        transfer.status = PlaylistTransfer.ERROR
        transfer.message = str(e) or e.__class__.__name__
    finally:
        transfer.save()
        connection.close()
