# clients/soundcloud_auth.py (client HTTP)
from base64 import b64encode
from requests import post
from app.constants import SC_API_AUTH_URL


def fetch_client_credentials_token(client_id: str, client_secret: str) -> dict:
    creds = f"{client_id}:{client_secret}"
    headers = {
        "Accept": "application/json; charset=utf-8",
        "Content-Type": "application/x-www-form-urlencoded",
        "Authorization": f"Basic {b64encode(creds.encode()).decode()}",
    }
    data = {"grant_type": "client_credentials"}
    resp = post(SC_API_AUTH_URL, headers=headers, data=data, timeout=15)
    resp.raise_for_status()
    return resp.json()  # {access_token, token_type, expires_in, refresh_token?, scope}


def _user_token_request(data: dict) -> dict:
    resp = post(
        SC_API_AUTH_URL,
        headers={
            "Accept": "application/json; charset=utf-8",
            "Content-Type": "application/x-www-form-urlencoded",
        },
        data=data,
        timeout=15,
    )
    if not resp.ok:
        raise ValueError(f"SoundCloud a refusé la requête de token ({resp.status_code}): {resp.text}")
    return resp.json()


def exchange_code(
    client_id: str, client_secret: str, code: str, redirect_uri: str, code_verifier: str
) -> dict:
    """Échange le code OAuth (PKCE) contre {access_token, refresh_token, expires_in, scope}"""
    return _user_token_request(
        {
            "grant_type": "authorization_code",
            "client_id": client_id,
            "client_secret": client_secret,
            "redirect_uri": redirect_uri,
            "code_verifier": code_verifier,
            "code": code,
        }
    )


def refresh_user_token(client_id: str, client_secret: str, refresh_token: str, redirect_uri: str) -> dict:
    """Le refresh_token SoundCloud est à usage unique : le nouveau doit être conservé"""
    return _user_token_request(
        {
            "grant_type": "refresh_token",
            "client_id": client_id,
            "client_secret": client_secret,
            "refresh_token": refresh_token,
            "redirect_uri": redirect_uri,
        }
    )
