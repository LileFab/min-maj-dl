from django.db import models
from django.utils import timezone
from datetime import timedelta
from app.constants import SAFETY_MARGIN


class Credential(models.Model):
    soundcloud_client_id = models.CharField(max_length=200, null=True, blank=True)
    soundcloud_client_secret = models.CharField(max_length=200, null=True, blank=True)
    soundcloud_user_id = models.IntegerField(null=True, blank=True)
    spotify_client_id = models.CharField(max_length=200, null=True, blank=True)
    spotify_client_secret = models.CharField(max_length=200, null=True, blank=True)
    spotify_user_id = models.CharField(max_length=100, null=True, blank=True)
    last_update_date = models.DateTimeField(default=timezone.now)

    def __str__(self):
        return super().__str__()


class SoundcloudAuthInformations(models.Model):
    access_token = models.CharField(max_length=1000, null=True, blank=True)
    token_type = models.CharField(max_length=300, null=True, blank=True)
    expires_in = models.IntegerField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    refresh_token = models.CharField(max_length=300, null=True, blank=True)
    scope = models.CharField(max_length=200, null=True, blank=True)

    def set_tokens(self, data: dict):
        """Enregistre les infos reçues de SoundCloud et calcule expire_at."""
        self.access_token = data["access_token"]
        self.token_type = data["token_type"]
        self.expires_in = data["expires_in"]
        self.refresh_token = data.get("refresh_token")
        self.scope = data.get("scope", "")
        self.expires_at = timezone.now() + timedelta(
            seconds=self.expires_in - SAFETY_MARGIN
        )
        self.save()

    def is_expired(self) -> bool:
        """Retourne True si le token est déjà expiré."""
        return not self.expires_at or timezone.now() >= self.expires_at


class SpotifyAuthInformations(models.Model):
    access_token = models.CharField(max_length=1000, null=True, blank=True)
    token_type = models.CharField(max_length=300, null=True, blank=True)
    expires_in = models.IntegerField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    refresh_token = models.CharField(max_length=1000, null=True, blank=True)
    scope = models.CharField(max_length=300, null=True, blank=True)

    def set_tokens(self, data: dict):
        """Enregistre les infos reçues de Spotify et calcule expire_at."""
        self.access_token = data["access_token"]
        self.token_type = data["token_type"]
        self.expires_in = data["expires_in"]
        self.expires_at = timezone.now() + timedelta(
            seconds=self.expires_in - SAFETY_MARGIN
        )
        self.save()

    def is_expired(self) -> bool:
        """Retourne True si le token est déjà expiré."""
        return not self.expires_at or timezone.now() >= self.expires_at


class SoundcloudUserAuth(models.Model):
    """Token utilisateur SoundCloud (authorization code + PKCE), différent du
    token « client_credentials » de SoundcloudAuthInformations : lui seul
    permet d'agir sur le compte (créer des playlists)"""

    access_token = models.CharField(max_length=1000, null=True, blank=True)
    refresh_token = models.CharField(max_length=1000, null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    scope = models.CharField(max_length=300, null=True, blank=True)
    # Connexion en cours : vérificateur PKCE et nonce anti-CSRF
    pending_code_verifier = models.CharField(max_length=200, null=True, blank=True)
    pending_state = models.CharField(max_length=200, null=True, blank=True)


class PlaylistTransfer(models.Model):
    SPOTIFY = "spotify"
    SOUNDCLOUD = "soundcloud"
    SERVICES = [(SPOTIFY, "Spotify"), (SOUNDCLOUD, "SoundCloud")]

    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"
    ERROR = "error"
    STATUSES = [(PENDING, "En attente"), (RUNNING, "En cours"), (DONE, "Terminé"), (ERROR, "Erreur")]

    source = models.CharField(max_length=20, choices=SERVICES)
    target = models.CharField(max_length=20, choices=SERVICES)
    source_id = models.CharField(max_length=300)
    source_name = models.CharField(max_length=500, blank=True, default="")
    source_url = models.CharField(max_length=500, blank=True, default="")
    target_url = models.CharField(max_length=500, blank=True, default="")
    status = models.CharField(max_length=20, choices=STATUSES, default=PENDING)
    message = models.TextField(blank=True, default="")
    total = models.IntegerField(default=0)
    processed = models.IntegerField(default=0)
    matched = models.IntegerField(default=0)
    # [{"artist": ..., "title": ...}] : titres introuvables sur la cible
    unmatched = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
