from django.conf import settings
from django.db import models


class LoginAttempt(models.Model):
    """One try at signing in, right or wrong. Kept RETENTION_DAYS (track.py), seen only by SocialSpork staff."""

    METHODS = [("password", "Password"), ("code", "Login code"), ("app", "Mobile app")]

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.CASCADE, related_name="login_attempts",
                             help_text="The account signed in to, or the one the username belongs to; empty when no such account exists")
    username = models.CharField(max_length=150, blank=True, help_text="What was typed")
    method = models.CharField(max_length=10, choices=METHODS, default="password")
    success = models.BooleanField(default=False)
    reason = models.CharField(max_length=40, blank=True, help_text="Why it failed: wrong password, disabled, too many tries")
    ip = models.GenericIPAddressField(null=True, blank=True)
    device = models.CharField(max_length=80, blank=True)
    user_agent = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["-created_at"]


class UserSession(models.Model):
    """One visit: from sign-in (or the first activity after a break) until logout or IDLE minutes without activity.
    seconds counts only time the dashboard was open in front of the user and in use; pages splits it by page."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="activity_sessions")
    key = models.CharField(max_length=64, db_index=True, help_text="A hash of the login session, never the session itself")
    source = models.CharField(max_length=10, default="web")
    started_at = models.DateTimeField(db_index=True)
    last_seen_at = models.DateTimeField()
    ended_at = models.DateTimeField(null=True, blank=True)
    seconds = models.PositiveIntegerField(default=0)
    pages = models.JSONField(default=dict, blank=True, help_text="{page: seconds}")
    ip = models.GenericIPAddressField(null=True, blank=True)
    device = models.CharField(max_length=80, blank=True)
    user_agent = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["-started_at"]
        indexes = [models.Index(fields=["user", "-last_seen_at"])]
