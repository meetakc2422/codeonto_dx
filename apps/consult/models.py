from django.db import models


class ConsultSetting(models.Model):
    """Whether a client gets the daily consultation, and where. Off until staff switch it on."""

    client = models.OneToOneField("outlets.Client", on_delete=models.CASCADE, related_name="consult_setting")
    is_active = models.BooleanField(default=False)
    whatsapp = models.CharField(max_length=30, blank=True, help_text="Owner's WhatsApp number; empty = the client's contact phone")
    email = models.EmailField(blank=True, help_text="Empty = the client's contact email")
    VOICE_CHOICES = [("en", "English"), ("hi", "Hindi")]
    voice = models.CharField(max_length=2, choices=VOICE_CHOICES, default="en", help_text="The voice note's language played first on the owner's page")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "consult_settings"

    def phone(self) -> str:
        return (self.whatsapp or self.client.contact_phone or "").strip()

    def mail(self) -> str:
        return (self.email or self.client.contact_email or "").strip()


class Consultation(models.Model):
    """One client's consultation for one day: every finding, the short message built from the top ones, and whether it went
    out. Sent automatically; a preview is one staff built on the Consultations page, which the daily run rebuilds and sends."""

    STATUS = [("preview", "Preview, not sent"), ("sent", "Sent"), ("failed", "Failed")]

    client = models.ForeignKey("outlets.Client", on_delete=models.CASCADE, related_name="consultations")
    day = models.DateField(help_text="The day the figures are for (yesterday when built)")
    status = models.CharField(max_length=10, choices=STATUS, default="preview")
    header = models.CharField(max_length=300)
    header_hi = models.CharField(max_length=300, blank=True)
    token = models.CharField(max_length=40, unique=True, null=True, blank=True, help_text="The owner's page is /c/<token>, for LINK_DAYS after sending")
    findings = models.JSONField(default=list, help_text="Every finding, ranked, as shown to staff and in the email")
    whatsapp_params = models.JSONField(default=list, help_text="The template's parameters: header, then one line per top finding")
    text = models.TextField(help_text="The short message as the owner reads it")
    email_text = models.TextField(blank=True)
    funnel = models.JSONField(default=dict, blank=True, help_text="The funnel for the 4 weeks and where customers are lost (see funnel.py)")
    plan = models.JSONField(default=dict, blank=True, help_text="What this consultation says about the client's plan: {id, state, title, lines}")
    missing = models.CharField(max_length=300, blank=True, help_text="Data that was still missing when it was built")
    created_at = models.DateTimeField(auto_now_add=True)
    tries = models.PositiveSmallIntegerField(default=0, help_text="Send attempts; a failed send is retried on the next runs")
    sent_at = models.DateTimeField(null=True, blank=True)
    error = models.TextField(blank=True)

    class Meta:
        db_table = "consultations"
        ordering = ["-day", "client__name"]
        constraints = [models.UniqueConstraint(fields=["client", "day"], name="uniq_consultation_day")]


class Advice(models.Model):
    """One piece of advice given in a consultation, and whether it worked, checked when its follow-up window ends."""

    RESULT = [("pending", "Waiting"), ("worked", "Worked"), ("not_yet", "Not yet"), ("unclear", "No clear result")]

    consultation = models.ForeignKey(Consultation, on_delete=models.CASCADE, related_name="advice")
    outlet = models.ForeignKey("outlets.BrandOutlet", on_delete=models.CASCADE, related_name="+")
    platform = models.CharField(max_length=20)
    rule = models.CharField(max_length=10)
    key = models.CharField(max_length=200, help_text="rule:outlet:platform[:item], to keep the same advice from repeating every day")
    given_on = models.DateField()
    problem = models.TextField()
    action = models.TextField()
    rupees = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    followup = models.JSONField(default=dict)
    due = models.DateField()
    result = models.CharField(max_length=10, choices=RESULT, default="pending")
    result_text = models.TextField(blank=True)
    checked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "consult_advice"
        ordering = ["-given_on"]
        indexes = [models.Index(fields=["key", "given_on"]), models.Index(fields=["result", "due"])]


class ConsultPlan(models.Model):
    """One change suggested to a client, tried at a few outlets with others left alone to compare (see plans.py)."""

    STATUS = [("proposed", "Suggested"), ("running", "Running"), ("done", "Finished"), ("dismissed", "Dismissed")]
    RESULT = [("", "No result yet"), ("worked", "Worked"), ("not_yet", "Not yet"), ("unclear", "Can't tell")]
    KIND = [("open", "Stay online at mealtimes"), ("stock", "Stop best sellers running out"), ("photos", "Add menu photos"), ("ads", "Cut weak ad spend")]

    client = models.ForeignKey("outlets.Client", on_delete=models.CASCADE, related_name="consult_plans")
    kind = models.CharField(max_length=10, choices=KIND)
    platform = models.CharField(max_length=20)
    status = models.CharField(max_length=10, choices=STATUS, default="proposed")
    outlets = models.JSONField(default=list, help_text="Outlets to change: {id, name} and what was found at each")
    compare = models.JSONField(default=list, help_text="Outlets left alone, to compare")
    proposed_on = models.DateField()
    started_on = models.DateField(null=True, blank=True)
    finished_on = models.DateField(null=True, blank=True)
    result = models.CharField(max_length=10, choices=RESULT, blank=True, default="")
    result_text = models.TextField(blank=True)

    class Meta:
        db_table = "consult_plans"
        ordering = ["-id"]


class ZomatoMenuScore(models.Model):
    """Zomato's own menu score for an outlet, as its partner dashboard shows it, one row per day it was collected (collector/zomato/menu_score.py)."""

    outlet = models.ForeignKey("outlets.BrandOutlet", on_delete=models.CASCADE, related_name="+")
    day = models.DateField()
    score = models.IntegerField()
    area_top = models.IntegerField(null=True, blank=True, help_text="what Zomato says top restaurants in the area score")
    updated_text = models.CharField(max_length=80, blank=True)
    opportunities = models.JSONField(default=list, blank=True, help_text="[{slug, title}] in Zomato's words")
    fetched_at = models.DateTimeField()

    class Meta:
        db_table = "zomato_menu_scores"
        unique_together = [("outlet", "day")]


class ActionMark(models.Model):
    """A point on the Action points page that the team marked done or not needed, with the figures at that time (see action_points.py)."""

    STATUS = [("done", "Done"), ("not_needed", "Not needed")]
    KIND = [("drop", "Sales dropped"), ("ads", "Ads bring too little"), ("discount", "Discount not paying back")]

    outlet = models.ForeignKey("outlets.BrandOutlet", on_delete=models.CASCADE, related_name="+")
    platform = models.CharField(max_length=20)
    kind = models.CharField(max_length=10, choices=KIND)
    status = models.CharField(max_length=10, choices=STATUS)
    title = models.CharField(max_length=200)
    do = models.TextField()
    facts = models.JSONField(default=dict, help_text="The figures when it was marked, to compare with two weeks later")
    marked_on = models.DateField()
    marked_by = models.ForeignKey("auth.User", on_delete=models.SET_NULL, null=True, related_name="+")

    class Meta:
        db_table = "action_marks"
        ordering = ["-marked_on", "-id"]
        indexes = [models.Index(fields=["outlet", "marked_on"])]
