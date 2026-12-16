from app.models import (
    Credential,
    PlaylistTransfer,
    SoundcloudAuthInformations,
    SpotifyAuthInformations,
)
from ninja import ModelSchema, Schema


# Credentials
class CredentialSchema(ModelSchema):
    class Meta:
        model = Credential
        fields = (
            "soundcloud_client_id",
            "soundcloud_client_secret",
            "soundcloud_user_id",
            "spotify_client_id",
            "spotify_client_secret",
            "spotify_user_id",
            "last_update_date",
        )


class AddCredentialSchema(Schema):
    soundcloud_client_id: str | None = None
    soundcloud_client_secret: str | None = None
    soundcloud_user_id: str | None = None
    spotify_client_id: str | None = None
    spotify_client_secret: str | None = None
    spotify_user_id: str | None = None
    last_update_date: str | None = None


# SoundcloudAuthInformations


class SoundcloudAuthInformationsSchema(ModelSchema):
    class Meta:
        model = SoundcloudAuthInformations
        fields = (
            "access_token",
            "token_type",
            "expires_in",
            "refresh_token",
            "scope",
            "expires_at",
        )


# SpotifyAuthInformations


class SpotifyAuthInformationsSchema(ModelSchema):
    class Meta:
        model = SpotifyAuthInformations
        fields = (
            "token_type",
            "expires_at",
            "scope",
        )


class SoundcloudPlaylist(Schema):
    urn: str | None = None
    title: str
    permalink_url: str
    duration: int
    track_count: int
    last_modified: str | None


class SoundcloudTrack(Schema):
    title: str
    permalink_url: str
    duration: int
    purchase_title: str | None
    purchase_url: str | None
    genre: str | None
    artwork_url: str | None


class SpotifyPlaylist(Schema):
    id: str = ""
    name: str
    dl_url: str
    track_count: int
    owner: str
    owner_id: str = ""
    collaborative: bool = False


# Transferts de playlists


class TransferSourcePlaylist(Schema):
    id: str
    name: str
    url: str
    track_count: int


class PlaylistTransferSchema(ModelSchema):
    class Meta:
        model = PlaylistTransfer
        fields = (
            "id",
            "source",
            "target",
            "source_name",
            "source_url",
            "target_url",
            "status",
            "message",
            "total",
            "processed",
            "matched",
            "unmatched",
            "created_at",
            "updated_at",
        )
