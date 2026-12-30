from django.conf import settings
from django.db import models


class GoogleConnection(models.Model):
    """A client's Google login, connected through the dashboard's "Connect with Google" button. The refresh token is
    stored encrypted; the collector reads it through the platform account (credentials_ref = db:google:<id>)."""

    STATUS_CHOICES = [("connected", "Connected"), ("revoked", "Disconnected"), ("error", "Needs reconnecting")]

    client = models.ForeignKey("outlets.Client", on_delete=models.CASCADE, related_name="google_connections")
    account = models.OneToOneField("outlets.PlatformAccount", on_delete=models.SET_NULL, null=True, blank=True, related_name="google_connection")
    email = models.EmailField()
    refresh_token_enc = models.TextField(blank=True)
    scopes = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default="connected")
    connected_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    connected_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "google_connections"
        constraints = [models.UniqueConstraint(fields=["client", "email"], name="uniq_google_connection")]

    def __str__(self):
        return f"{self.client} · {self.email}"


class PlatformSession(models.Model):
    """A Zomato or Swiggy login session, stored encrypted (GOOGLE_TOKEN_KEY) so the Windows collector and this site
    read the same one and it can be refreshed from anywhere: the Sessions page, or a collector login on any machine.

    kind:  merchant      the merchant dashboard login a collector account uses (cookies; Swiggy also access_token)
           merchant_app  the merchant mobile app's headers for that account (Zomato ratings screen)
           customer_app  the customer app's headers for competitor search (one per platform, no account)
           district_app  the District consumer app login the dining collector uses (Zomato only, no account)"""

    KINDS = [("merchant", "Merchant dashboard"), ("merchant_app", "Merchant app"), ("customer_app", "Customer app"), ("district_app", "District app (dining)")]

    platform = models.CharField(max_length=20)
    account = models.ForeignKey("outlets.PlatformAccount", on_delete=models.CASCADE, null=True, blank=True, related_name="sessions")
    kind = models.CharField(max_length=20, choices=KINDS)
    data_enc = models.TextField()
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.CharField(max_length=150, blank=True, help_text="Who or what saved it: a user, or collector@<machine>")

    class Meta:
        db_table = "platform_sessions"
        constraints = [
            models.UniqueConstraint(fields=["account", "kind"], name="uniq_session_account_kind"),
            models.UniqueConstraint(fields=["platform", "kind"], condition=models.Q(account__isnull=True), name="uniq_session_platform_kind"),
        ]

    def __str__(self):
        return f"{self.platform} · {self.account.label if self.account else '-'} · {self.kind}"


class SessionRefresh(models.Model):
    """A staff request to log a Zomato / Swiggy account in again. The site only queues it; a collector worker
    (run.py worker, on the Windows server) claims it, runs the normal login and saves the new session.
    One queued or running request per account at a time, enforced by the database."""

    QUEUED, RUNNING, DONE, FAILED = "queued", "running", "done", "failed"
    STATUSES = [(QUEUED, "Queued"), (RUNNING, "Running"), (DONE, "Done"), (FAILED, "Failed")]
    ACTIVE = (QUEUED, RUNNING)
    STALE_MINUTES = 15  # a request nobody finished in this long is failed, so the button unlocks

    account = models.ForeignKey("outlets.PlatformAccount", on_delete=models.CASCADE, related_name="refreshes")
    status = models.CharField(max_length=10, choices=STATUSES, default=QUEUED)
    LOGIN, OUTLETS = "login", "outlets"
    KINDS = [(LOGIN, "Log in again"), (OUTLETS, "Sync outlets")]

    kind = models.CharField(max_length=10, choices=KINDS, default=LOGIN, help_text="what the worker should do for this account")
    result = models.CharField(max_length=300, blank=True, help_text="what a finished outlet sync found, e.g. '24 outlets, 3 new'")
    requested_by = models.CharField(max_length=150)
    requested_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    worker = models.CharField(max_length=150, blank=True, help_text="collector@<machine> that ran it")
    error = models.TextField(blank=True)

    class Meta:
        db_table = "session_refreshes"
        ordering = ["-requested_at"]
        constraints = [models.UniqueConstraint(fields=["account"], condition=models.Q(status__in=["queued", "running"]),
                                               name="one_active_refresh_per_account")]

    def __str__(self):
        return f"{self.account} · {self.status} · {self.requested_at:%Y-%m-%d %H:%M}"

    @classmethod
    def fail_stale(cls) -> int:
        """Fail requests that sat queued (no worker running) or running (worker died) for too long."""
        from datetime import timedelta
        from django.utils import timezone

        cutoff, now = timezone.now() - timedelta(minutes=cls.STALE_MINUTES), timezone.now()
        n = cls.objects.filter(status=cls.QUEUED, requested_at__lt=cutoff).update(
            status=cls.FAILED, finished_at=now, error="No collector picked this up in 15 minutes. Is the Windows worker running?")
        n += cls.objects.filter(status=cls.RUNNING, started_at__lt=cutoff).update(
            status=cls.FAILED, finished_at=now, error="The request didn't finish in 15 minutes; the worker may have stopped.")
        return n


class InstagramConnection(models.Model):
    """A client's Instagram Business account, linked through Facebook Login ("Connect Instagram"). The Page access token
    (it does not expire) is stored encrypted."""

    client = models.ForeignKey("outlets.Client", on_delete=models.CASCADE, related_name="instagram_connections")
    ig_user_id = models.CharField(max_length=40)
    username = models.CharField(max_length=100, blank=True)
    followers = models.IntegerField(null=True, blank=True)
    page_id = models.CharField(max_length=40, blank=True)
    token_enc = models.TextField(blank=True)
    status = models.CharField(max_length=10, default="connected")  # connected | error | revoked
    last_error = models.CharField(max_length=300, blank=True)
    connected_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    connected_at = models.DateTimeField(auto_now_add=True)
    synced_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "instagram_connections"
        constraints = [models.UniqueConstraint(fields=["client", "ig_user_id"], name="uniq_instagram_connection")]

    def __str__(self):
        return f"{self.client} · @{self.username}"


class InstagramPost(models.Model):
    """Something on Instagram about a connected account: a post that tags it, one of its own posts, or a comment on one."""

    KINDS = [("tag", "Tagged post"), ("own", "Own post"), ("comment", "Comment"), ("hashtag", "Hashtag post")]

    connection = models.ForeignKey(InstagramConnection, on_delete=models.CASCADE, related_name="posts")
    kind = models.CharField(max_length=10, choices=KINDS)
    ext_id = models.CharField(max_length=60)
    username = models.CharField(max_length=100, blank=True)
    text = models.TextField(blank=True)
    permalink = models.URLField(max_length=300, blank=True)
    parent_permalink = models.URLField(max_length=300, blank=True)
    media_type = models.CharField(max_length=20, blank=True)
    likes = models.IntegerField(default=0)
    comments = models.IntegerField(default=0)
    posted_at = models.DateTimeField(null=True)
    seen_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "instagram_posts"
        constraints = [models.UniqueConstraint(fields=["connection", "kind", "ext_id"], name="uniq_instagram_post")]
        ordering = ["-posted_at"]


class BackfillRequest(models.Model):
    """A staff request to load a brand's past reviews, business reports, payouts and orders (for example right after a new client's outlets are mapped).
    The site only queues it; a collector worker claims it and runs run_backfill.py for the brand's outlets, one backfill at a time across all
    workers, and writes its progress back here. Re-running is safe: every figure is saved per outlet and day."""

    QUEUED, RUNNING, DONE, FAILED = "queued", "running", "done", "failed"
    STATUSES = [(QUEUED, "Queued"), (RUNNING, "Running"), (DONE, "Done"), (FAILED, "Failed")]
    ACTIVE = (QUEUED, RUNNING)
    DAYS = (30, 90, 180)
    JOBS = "business,payouts,reviews,orders"
    STALE_RUNNING_MINUTES = 45  # the worker reports in about every minute while it runs
    STALE_QUEUED_HOURS = 6

    brand = models.ForeignKey("outlets.Brand", on_delete=models.CASCADE, related_name="backfills")
    days = models.PositiveSmallIntegerField(default=90)
    status = models.CharField(max_length=10, choices=STATUSES, default=QUEUED)
    progress = models.CharField(max_length=300, blank=True, help_text="what the worker is doing now, e.g. 'Zomato · payouts (4 of 12 runs done)'")
    result = models.CharField(max_length=300, blank=True)
    error = models.TextField(blank=True)
    requested_by = models.CharField(max_length=150)
    requested_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)
    worker = models.CharField(max_length=150, blank=True)

    class Meta:
        db_table = "backfill_requests"
        ordering = ["-requested_at"]
        constraints = [models.UniqueConstraint(fields=["brand"], condition=models.Q(status__in=["queued", "running"]), name="one_active_backfill_per_brand")]

    def __str__(self):
        return f"{self.brand} · {self.days} days · {self.status}"

    @classmethod
    def fail_stale(cls) -> int:
        """Fail a running request whose worker stopped reporting, and a queued one nobody picked up for hours, so the button unlocks."""
        from datetime import timedelta
        from django.utils import timezone

        now = timezone.now()
        n = cls.objects.filter(status=cls.RUNNING, updated_at__lt=now - timedelta(minutes=cls.STALE_RUNNING_MINUTES)).update(
            status=cls.FAILED, finished_at=now, error="The collector stopped reporting. Sync again: what was already loaded is kept.")
        n += cls.objects.filter(status=cls.QUEUED, requested_at__lt=now - timedelta(hours=cls.STALE_QUEUED_HOURS)).update(
            status=cls.FAILED, finished_at=now, error=f"No collector picked this up in {cls.STALE_QUEUED_HOURS} hours. Is the Windows worker running?")
        return n


class CollectorRun(models.Model):
    """When a collector server last ran a job for a login. Written by the collector (core/logins.py); the daily health check
    uses it to say when a login's outlets are read by no server, or by two."""

    server = models.CharField(max_length=100)
    platform = models.CharField(max_length=20)
    task = models.CharField(max_length=40)
    label = models.CharField(max_length=120, help_text="The login, as in Platform accounts")
    ran_at = models.DateTimeField()

    class Meta:
        db_table = "collector_runs"
        constraints = [models.UniqueConstraint(fields=["server", "platform", "task", "label"], name="uniq_collector_run")]

    def __str__(self):
        return f"{self.server} · {self.platform} {self.task} · {self.label}"
