from ninja import Router
from ninja.errors import HttpError
from requests import HTTPError
from app.schemas import PlaylistTransferSchema, TransferSourcePlaylist
from app.services import transfer as transfer_sv
from app.services.soundcloud_auth import SoundcloudNotConnected
from app.services.spotify_auth import SpotifyNotConnected

router = Router()


# /transfer
@router.get("/playlists", response=list[TransferSourcePlaylist])
def source_playlists(request, service: str):
    """Playlists du compte transférables depuis `service` (spotify | soundcloud)"""
    try:
        return transfer_sv.list_source_playlists(service)
    except (SpotifyNotConnected, SoundcloudNotConnected) as e:
        raise HttpError(401, str(e))
    except (transfer_sv.TransferError, ValueError) as e:
        raise HttpError(400, str(e))
    except HTTPError as e:
        raise HttpError(502, f"Erreur de l'API {service} : {e}")


@router.post("/start", response=PlaylistTransferSchema)
def start(request, source: str, playlist_id: str):
    try:
        return transfer_sv.start_transfer(source, playlist_id)
    except (SpotifyNotConnected, SoundcloudNotConnected) as e:
        raise HttpError(401, str(e))
    except (transfer_sv.TransferError, ValueError) as e:
        raise HttpError(400, str(e))


@router.get("/", response=list[PlaylistTransferSchema])
def list_transfers(request):
    return transfer_sv.list_transfers()


@router.get("/{transfer_id}", response=PlaylistTransferSchema)
def get_transfer(request, transfer_id: int):
    transfer = transfer_sv.get_transfer(transfer_id)
    if transfer is None:
        raise HttpError(404, "Transfert introuvable")
    return transfer
