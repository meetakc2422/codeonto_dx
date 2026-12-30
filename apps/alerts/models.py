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


class SalesSnapshot(models.Model):
    """One outlet's sales on one platform for a day, read part-way through that day (the 8 pm job reads "today so far" from the
    Zomato owner-hub report and Swiggy's partner dashboard). Kept apart from metric_daily, which holds the final, settled figures.
    Zomato's figure is its "Total sales" and Swiggy's its net sales, as each dashboard shows them."""

    outlet = models.ForeignKey("outlets.BrandOutlet", on_delete=models.CASCADE, related_name="sales_snapshots")
    platform = models.CharField(max_length=10)
    day = models.DateField()
    taken_at = models.DateTimeField()
    sales = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    orders = models.IntegerField(default=0)
    aov = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    rejection_pct = models.DecimalField(max_digits=5, decimal_places=1, null=True, blank=True, help_text="Zomato: share of orders rejected so far")
    cancelled = models.IntegerField(null=True, blank=True, help_text="Swiggy: restaurant-cancelled orders so far")
    cancelled_loss = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)

    class Meta:
        db_table = "sales_snapshots"
        constraints = [models.UniqueConstraint(fields=["outlet", "platform", "day"], name="uniq_sales_snapshot")]
        indexes = [models.Index(fields=["day", "platform"])]


class InternalReport(models.Model):
    """A report sent on WhatsApp to the numbers staff add. One row per report; the Reports control page switches it
    on and off and sets the time."""

    slug = models.SlugField(max_length=40, unique=True)
    name = models.CharField(max_length=120)
    is_active = models.BooleanField(default=False)
    send_time = models.TimeField(help_text="India time")
    send_times = models.CharField(max_length=60, blank=True, default="", db_default="", help_text="For a report sent several times a day, e.g. 12:00,15:00")
    updated_by = models.CharField(max_length=150, blank=True)

    class Meta:
        db_table = "internal_reports"


class InternalReportRecipient(models.Model):
    report = models.ForeignKey(InternalReport, on_delete=models.CASCADE, related_name="recipients")
    name = models.CharField(max_length=120, blank=True)
    phone = models.CharField(max_length=20, help_text="WhatsApp number with country code")
    is_active = models.BooleanField(default=True)
    all_brands = models.BooleanField(default=False, help_text="Gets every brand we manage; otherwise only the brands picked, and nothing when none is")
    team = models.CharField(max_length=20, blank=True, default="", db_default="", help_text="One of our teams (Client.TEAMS): gets every brand of its clients, as they are now, plus the brands picked")
    brands = models.ManyToManyField("outlets.Brand", blank=True, related_name="+", db_table="internal_report_recipient_brands")

    class Meta:
        db_table = "internal_report_recipients"
        constraints = [models.UniqueConstraint(fields=["report", "phone"], name="uniq_internal_recipient")]


class InternalReportSend(models.Model):
    """One send (or attempt) to one person on one day: keeps a report from going out twice, and is what the page's history shows."""

    report = models.ForeignKey(InternalReport, on_delete=models.CASCADE, related_name="sends")
    day = models.DateField()
    slot = models.CharField(max_length=5, blank=True, default="", db_default="", help_text="The time it was due, for a report sent several times a day")
    phone = models.CharField(max_length=20)
    status = models.CharField(max_length=10, help_text="sent, failed, test")
    summary = models.TextField(blank=True)
    error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "internal_report_sends"
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["report", "day"])]


class MenuAlertSend(models.Model):
    """One menu check's WhatsApp message to one of our team's numbers (menu_report.py), so nobody is told twice."""

    phone = models.CharField(max_length=20)
    platform = models.CharField(max_length=10)
    upto = models.BigIntegerField(help_text="The newest menu_changes row the message covered")
    status = models.CharField(max_length=10, help_text="sent, failed")
    summary = models.TextField(blank=True)
    error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "menu_alert_sends"
        indexes = [models.Index(fields=["phone", "platform", "upto"])]


class RejectedOrder(models.Model):
    """An order a customer or the restaurant turned down, or that timed out before the restaurant answered, read from the
    platform's order history by the collector (run.py zomato rejected_orders). One row per platform order; it drives the
    "Rejected / timed-out orders" alert."""

    outlet = models.ForeignKey("outlets.BrandOutlet", on_delete=models.CASCADE, related_name="rejected_orders")
    platform = models.CharField(max_length=10)
    order_id = models.CharField(max_length=40)
    state = models.CharField(max_length=10, help_text="rejected or timeout")
    placed_at = models.DateTimeField()
    items = models.CharField(max_length=300, blank=True)
    amount = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    reason = models.CharField(max_length=200, blank=True)
    seen_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "rejected_orders"
        constraints = [models.UniqueConstraint(fields=["platform", "order_id"], name="uniq_rejected_order")]
        indexes = [models.Index(fields=["outlet", "-placed_at"]), models.Index(fields=["-placed_at"])]
