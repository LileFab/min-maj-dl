import secrets
from base64 import urlsafe_b64encode
from hashlib import sha256
from urllib.parse import urlencode, urlparse, parse_qs

from app.models import SoundcloudAuthInformations, SoundcloudUserAuth, Credential
from app.clients.soundcloud_auth import (
    exchange_code,
    fetch_client_credentials_token,
    refresh_user_token,
)
from django.utils import timezone
from datetime import timedelta
from app.constants import SAFETY_MARGIN, SC_AUTHORIZE_URL, SOUNDCLOUD_REDIRECT_URI


class SoundcloudNotConnected(Exception):
    pass


def get() -> SoundcloudAuthInformations | None:
    return SoundcloudAuthInformations.objects.first()


def get_or_refresh_sc_token() -> SoundcloudAuthInformations:
    creds = Credential.objects.first()
    if (
        not creds
        or not creds.soundcloud_client_id
        or not creds.soundcloud_client_secret
    ):
        raise ValueError("SoundCloud credentials missing")

    sc = SoundcloudAuthInformations.objects.first() or SoundcloudAuthInformations()

    # refresh si expiré ou absent
    if not sc.access_token or not sc.expires_at or timezone.now() >= sc.expires_at:
        print("Access token expiré ou absent, requête d'un access token")
        data = fetch_client_credentials_token(
            creds.soundcloud_client_id, creds.soundcloud_client_secret
        )
        sc.access_token = data["access_token"]
        sc.token_type = data.get("token_type")
        sc.expires_in = data.get("expires_in", 0)
        sc.refresh_token = data.get("refresh_token")
        sc.scope = data.get("scope", "")
        sc.expires_at = timezone.now() + timedelta(
            seconds=max(sc.expires_in - SAFETY_MARGIN, 0)
        )
        sc.save()

    return sc


# --- Compte utilisateur (OAuth 2.1 + PKCE) ---


def _get_app_credentials() -> Credential:
    creds = Credential.objects.first()
    if not creds or not creds.soundcloud_client_id or not creds.soundcloud_client_secret:
        raise ValueError("Client ID / Client Secret SoundCloud manquants : sauvegarde-les d'abord")
    return creds


def _get_user_auth() -> SoundcloudUserAuth | None:
    return SoundcloudUserAuth.objects.first()


def is_user_connected() -> bool:
    auth = _get_user_auth()
    return bool(auth and auth.refresh_token)


def get_login_url() -> str:
    creds = _get_app_credentials()
    verifier = secrets.token_urlsafe(64)
    challenge = urlsafe_b64encode(sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    state = secrets.token_urlsafe(16)

    auth = _get_user_auth() or SoundcloudUserAuth()
    auth.pending_code_verifier = verifier
    auth.pending_state = state
    auth.save()

    params = {
        "client_id": creds.soundcloud_client_id,
        "redirect_uri": SOUNDCLOUD_REDIRECT_URI,
        "response_type": "code",
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "state": state,
    }
    return f"{SC_AUTHORIZE_URL}?{urlencode(params)}"


def _save_user_tokens(auth: SoundcloudUserAuth, data: dict) -> SoundcloudUserAuth:
    auth.access_token = data["access_token"]
    expires_in = data.get("expires_in") or 3600
    auth.expires_at = timezone.now() + timedelta(seconds=max(expires_in - SAFETY_MARGIN, 0))
    if data.get("refresh_token"):
        auth.refresh_token = data["refresh_token"]
    if data.get("scope") is not None:
        auth.scope = data["scope"]
    auth.save()
    return auth


def connect(code_or_url: str) -> SoundcloudUserAuth:
    """Accepte le code OAuth, ou l'URL complète vers laquelle SoundCloud a redirigé"""
    auth = _get_user_auth()
    if not auth or not auth.pending_code_verifier:
        raise ValueError("Aucune connexion SoundCloud en cours : clique d'abord sur « Connecter SoundCloud »")

    value = code_or_url.strip()
    if "code=" in value or "error=" in value:
        query = parse_qs(urlparse(value).query)
        if "error" in query:
            raise ValueError(f"Connexion SoundCloud refusée : {query['error'][0]}")
        state = query.get("state", [""])[0]
        if state and state != auth.pending_state:
            raise ValueError("Lien de connexion périmé : relance « Connecter SoundCloud »")
        value = query.get("code", [""])[0]
    if not value:
        raise ValueError("Aucun code trouvé dans l'URL collée")

    creds = _get_app_credentials()
    data = exchange_code(
        creds.soundcloud_client_id,
        creds.soundcloud_client_secret,
        value,
        SOUNDCLOUD_REDIRECT_URI,
        auth.pending_code_verifier,
    )
    auth.pending_code_verifier = None
    auth.pending_state = None
    return _save_user_tokens(auth, data)


def disconnect() -> None:
    SoundcloudUserAuth.objects.all().delete()


def get_or_refresh_user_token() -> str:
    """Token utilisateur valide, renouvelé via le refresh_token si besoin"""
    auth = _get_user_auth()
    if not auth or not auth.refresh_token:
        raise SoundcloudNotConnected(
            "Compte SoundCloud non connecté : clique sur « Connecter SoundCloud » dans Réglages"
        )

    if not auth.access_token or not auth.expires_at or timezone.now() >= auth.expires_at:
        creds = _get_app_credentials()
        data = refresh_user_token(
            creds.soundcloud_client_id,
            creds.soundcloud_client_secret,
            auth.refresh_token,
            SOUNDCLOUD_REDIRECT_URI,
        )
        _save_user_tokens(auth, data)

    return auth.access_token
