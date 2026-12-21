from django.conf import settings
from django.db import models


class Alert(models.Model):
    """Something a client should look at. One open row per (outlet, kind); the rules refresh it while the
    problem lasts and resolve it when it is gone."""

    SEVERITY_CHOICES = [("critical", "Critical"), ("warning", "Warning"), ("info", "Info")]

    outlet = models.ForeignKey("outlets.BrandOutlet", on_delete=models.CASCADE, related_name="alerts")
    kind = models.SlugField(max_length=40)
    severity = models.CharField(max_length=10, choices=SEVERITY_CHOICES, default="warning")
    title = models.CharField(max_length=200)
    detail = models.TextField(blank=True)
    is_open = models.BooleanField(default=True)
    notified = models.BooleanField(default=False)
    first_seen_at = models.DateTimeField(auto_now_add=True)
    last_seen_at = models.DateTimeField(auto_now=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "alerts"
        ordering = ["-is_open", "severity", "-last_seen_at"]
        constraints = [models.UniqueConstraint(fields=["outlet", "kind"], condition=models.Q(is_open=True),
                                               name="uniq_open_alert")]
        indexes = [models.Index(fields=["is_open", "-last_seen_at"])]

    def __str__(self):
        return f"{self.kind} · {self.outlet}"


class AlertDelivery(models.Model):
    """One alert message sent (or attempted) to one recipient. ref identifies what it was about, e.g. offline:123
    (an offline episode) or review:456, so the same thing is never sent twice to the same person."""

    recipient = models.ForeignKey("stockouts.AlertRecipient", on_delete=models.SET_NULL, null=True, related_name="deliveries")
    client = models.ForeignKey("outlets.Client", on_delete=models.CASCADE, related_name="+")
    kind = models.CharField(max_length=30)
    ref = models.CharField(max_length=160)
    channel = models.CharField(max_length=10)
    address = models.CharField(max_length=255)
    status = models.CharField(max_length=10, help_text="sent, failed")
    summary = models.TextField(blank=True)
    error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "alert_deliveries"
        indexes = [models.Index(fields=["client", "created_at"]), models.Index(fields=["kind", "ref"])]


class PushDevice(models.Model):
    """A phone that allowed notifications. The app registers its Expo push token after login and removes it on logout.
    Nothing is sent to a phone without a row here; the toggles pick which alerts this person wants."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="push_devices")
    token = models.CharField(max_length=200, unique=True, help_text="ExponentPushToken[...]")
    platform = models.CharField(max_length=10, blank=True)
    app_version = models.CharField(max_length=20, blank=True)
    offline_alerts = models.BooleanField(default=True, help_text="An outlet went offline during opening hours")
    online_alerts = models.BooleanField(default=False, help_text="An outlet that was offline is back")
    best_seller_alerts = models.BooleanField(default=True, help_text="One of an outlet's best-selling items went off the menu")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_seen_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "push_devices"
        indexes = [models.Index(fields=["user", "is_active"])]

    def __str__(self):
        return f"{self.user} · {self.platform}"


class ReportLink(models.Model):
    """A link to a report that was sent or shared, so staff can see whether it was opened. path is what follows the site's
    address (/r/<code> for a PDF, /go/<code> for the button in the review email)."""

    DAILY, REVIEWS, SHARED, PAYOUTS = "daily_report", "review_email", "shared_report", "shared_payouts"
    KIND_CHOICES = [(DAILY, "Daily sales report"), (REVIEWS, "Daily review email"), (SHARED, "Shared sales report"), (PAYOUTS, "Shared payouts")]

    token = models.CharField(max_length=64, unique=True)
    brand = models.ForeignKey("outlets.Brand", on_delete=models.CASCADE, related_name="+")
    kind = models.CharField(max_length=20, choices=KIND_CHOICES)
    sent_to = models.CharField(max_length=255, blank=True, help_text="Phone or email it went to; blank when someone shared it by hand")
    created_by = models.CharField(max_length=150, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "report_links"
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["brand", "-created_at"])]


class ReportOpen(models.Model):
    """One time a report link was opened. The IP is cleared after 90 days. automatic marks link previews and mail scanners,
    staff marks our own people: neither counts as the client opening it."""

    link = models.ForeignKey(ReportLink, on_delete=models.CASCADE, related_name="opens")
    opened_at = models.DateTimeField(auto_now_add=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=300, blank=True)
    automatic = models.BooleanField(default=False)
    staff = models.BooleanField(default=False)

    class Meta:
        db_table = "report_opens"
        ordering = ["-opened_at"]
        indexes = [models.Index(fields=["opened_at"])]
