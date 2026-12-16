from ninja import Router
from ninja.errors import HttpError
from app.constants import SOUNDCLOUD_REDIRECT_URI
from app.schemas import SoundcloudAuthInformationsSchema
from app.services import soundcloud_auth as sc_auth_sv

router = Router()


# /sc_auth_infos
@router.get("/", response=SoundcloudAuthInformationsSchema | None)
def get_sc_auth_infos(request):
    return sc_auth_sv.get()


@router.get("/authentificate", response=SoundcloudAuthInformationsSchema)
def authentificate(request):
    return sc_auth_sv.get_or_refresh_sc_token()


# Compte utilisateur (nécessaire pour créer des playlists)
@router.get("/status", response=dict)
def status(request):
    return {"connected": sc_auth_sv.is_user_connected(), "redirect_uri": SOUNDCLOUD_REDIRECT_URI}


@router.get("/login-url", response=dict)
def login_url(request):
    try:
        return {"url": sc_auth_sv.get_login_url(), "redirect_uri": SOUNDCLOUD_REDIRECT_URI}
    except ValueError as e:
        raise HttpError(400, str(e))


@router.post("/connect", response=dict)
def connect(request, code: str):
    """`code` : le code OAuth ou l'URL complète de redirection collée par l'utilisateur"""
    try:
        sc_auth_sv.connect(code)
        return {"success": True, "message": "Compte SoundCloud connecté"}
    except ValueError as e:
        raise HttpError(400, str(e))


@router.post("/disconnect", response=dict)
def disconnect(request):
    sc_auth_sv.disconnect()
    return {"success": True}
