from django.conf import settings
from django.db import models

from apps.outlets.models import TimeStamped


class Place(models.Model):
    """A Google Maps listing we look at: an outlet's own, or a competitor's. The rating fields are a cache of the
    Places API, refreshed daily; Google's terms let us keep them for at most 30 days, so history lives only in
    PlaceSnapshot and is pruned. place_id may be kept indefinitely."""

    place_id = models.CharField(max_length=255, primary_key=True)
    name = models.CharField(max_length=255)
    address = models.TextField(blank=True)
    lat = models.FloatField(null=True, blank=True)
    lng = models.FloatField(null=True, blank=True)
    primary_type = models.CharField(max_length=80, blank=True)
    rating = models.FloatField(null=True, blank=True)
    rating_count = models.IntegerField(null=True, blank=True)
    price_level = models.CharField(max_length=40, blank=True)
    price_range = models.CharField(max_length=60, blank=True, help_text="e.g. ₹400–600, as Google shows it")
    business_status = models.CharField(max_length=40, blank=True)
    hours = models.JSONField(null=True, blank=True, help_text="Google's regularOpeningHours: periods + weekday descriptions")
    services = models.JSONField(default=dict, blank=True, help_text="delivery / dineIn / takeout / reservable / servesVegetarianFood")
    refreshed_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return self.name


class PlaceSnapshot(models.Model):
    """One day's rating for a place, so the page can show movement over the last weeks. Pruned after 30 days."""

    place = models.ForeignKey(Place, on_delete=models.CASCADE, related_name="snapshots")
    day = models.DateField()
    rating = models.FloatField(null=True, blank=True)
    rating_count = models.IntegerField(null=True, blank=True)

    class Meta:
        unique_together = [("place", "day")]
        ordering = ["day"]


class OutletPlace(TimeStamped):
    """Which Google Maps listing is this outlet's own: the anchor for 'nearby' and the row compared against."""

    outlet = models.OneToOneField("outlets.BrandOutlet", on_delete=models.CASCADE, related_name="google_place")
    place = models.ForeignKey(Place, on_delete=models.PROTECT, related_name="+")


class Competitor(TimeStamped):
    """A place near an outlet. Suggestions start untracked; the client ticks the few they want compared."""

    outlet = models.ForeignKey("outlets.BrandOutlet", on_delete=models.CASCADE, related_name="competitors")
    place = models.ForeignKey(Place, on_delete=models.PROTECT, related_name="+")
    distance_m = models.IntegerField(null=True, blank=True)
    is_tracked = models.BooleanField(default=False)

    class Meta:
        unique_together = [("outlet", "place")]


PLATFORMS = [("zomato", "Zomato"), ("swiggy", "Swiggy")]


class MarketSpot(TimeStamped):
    """Where the outlet stands in a delivery app (Zomato or Swiggy): the delivery location its searches and menus are
    loaded from. details holds the app's own ids for the spot, and the outlet's own listing when found by name."""

    outlet = models.ForeignKey("outlets.BrandOutlet", on_delete=models.CASCADE, related_name="market_spots")
    platform = models.CharField(max_length=10, choices=PLATFORMS)
    title = models.CharField(max_length=255)
    address = models.TextField(blank=True)
    lat = models.FloatField()
    lng = models.FloatField()
    city_id = models.CharField(max_length=20, blank=True)
    details = models.JSONField(default=dict)

    class Meta:
        unique_together = [("outlet", "platform")]


class MarketRestaurant(models.Model):
    """A restaurant as a delivery app shows it, with its menu as last read. Shared by every outlet that tracks it."""

    platform = models.CharField(max_length=10, choices=PLATFORMS)
    res_id = models.CharField(max_length=40)
    name = models.CharField(max_length=255)
    rating = models.FloatField(null=True, blank=True)
    votes = models.CharField(max_length=40, blank=True)
    offers = models.JSONField(default=list, blank=True)
    combos = models.JSONField(default=list, blank=True)
    items = models.JSONField(default=list, blank=True)
    insights = models.JSONField(default=dict, blank=True)
    info = models.JSONField(default=dict, blank=True, help_text="cost for two, cuisines, area: whatever else the app shows")
    menu_refreshed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = [("platform", "res_id")]

    def __str__(self):
        return f"{self.name} ({self.platform})"


class MarketSnapshot(models.Model):
    """A restaurant's day, each time its menu was read: rating, menu size, prices and stock-outs."""

    restaurant = models.ForeignKey(MarketRestaurant, on_delete=models.CASCADE, related_name="snapshots")
    day = models.DateField()
    rating = models.FloatField(null=True, blank=True)
    votes = models.CharField(max_length=40, blank=True)
    items = models.IntegerField(default=0)
    out_of_stock = models.IntegerField(default=0)
    avg_price = models.IntegerField(null=True, blank=True)
    offers = models.JSONField(default=list, blank=True)

    class Meta:
        unique_together = [("restaurant", "day")]
        ordering = ["day"]


class MarketCompetitor(TimeStamped):
    """A delivery-app restaurant an outlet compares itself with."""

    outlet = models.ForeignKey("outlets.BrandOutlet", on_delete=models.CASCADE, related_name="market_competitors")
    restaurant = models.ForeignKey(MarketRestaurant, on_delete=models.PROTECT, related_name="+")
    distance_km = models.FloatField(null=True, blank=True)
    delivery_time = models.CharField(max_length=40, blank=True)

    class Meta:
        unique_together = [("outlet", "restaurant")]


class OutletOffers(models.Model):
    """The coupons and offers a delivery app shows customers for one of our own outlets, as of the collector's last
    check (every 2 hours). offers is [{text, code}] exactly as the customer app lists them."""

    outlet = models.ForeignKey("outlets.BrandOutlet", on_delete=models.CASCADE, related_name="live_offers")
    platform = models.CharField(max_length=10, choices=PLATFORMS)
    res_id = models.CharField(max_length=40)
    offers = models.JSONField(default=list, blank=True)
    checked_at = models.DateTimeField()
    changed_at = models.DateTimeField(null=True, blank=True, help_text="When the list last gained or lost an offer")

    class Meta:
        db_table = "outlet_offers"
        unique_together = [("outlet", "platform")]


class OfferChange(models.Model):
    """An offer that appeared on, or vanished from, an outlet's listing between two checks."""

    ADDED, REMOVED = "added", "removed"

    outlet = models.ForeignKey("outlets.BrandOutlet", on_delete=models.CASCADE, related_name="offer_changes")
    platform = models.CharField(max_length=10, choices=PLATFORMS)
    kind = models.CharField(max_length=8, choices=[(ADDED, "Added"), (REMOVED, "Removed")])
    code = models.CharField(max_length=60, blank=True)
    text = models.CharField(max_length=300, blank=True)
    seen_at = models.DateTimeField()

    class Meta:
        db_table = "offer_changes"
        ordering = ["-seen_at"]
        indexes = [models.Index(fields=["outlet", "-seen_at"])]


class ExpectedOffer(models.Model):
    """A coupon that is meant to be running on an outlet's listing. The collector mails ops while it is missing from what
    the customer app shows. Filled from the first reading (`run.py all offers --seed`), then kept by staff in the admin:
    untick is_active for a coupon that was ended on purpose."""

    outlet = models.ForeignKey("outlets.BrandOutlet", on_delete=models.CASCADE, related_name="expected_offers")
    platform = models.CharField(max_length=10, choices=PLATFORMS)
    key = models.CharField(max_length=300, help_text="The code, or the offer's text when it has no code")
    code = models.CharField(max_length=60, blank=True)
    text = models.CharField(max_length=300, blank=True)
    is_active = models.BooleanField(default=True)
    last_alerted_at = models.DateTimeField(null=True, blank=True, help_text="When ops were last told it is missing")

    class Meta:
        db_table = "expected_offers"
        unique_together = [("outlet", "platform", "key")]


class PartnerOffer(models.Model):
    """A discount an outlet has set up on the platform's partner dashboard (read from there by the collector, a few times a month).
    While it is active and its time slot is on, the customer app must show it: the collector mails ops when it does not."""

    outlet = models.ForeignKey("outlets.BrandOutlet", on_delete=models.CASCADE, related_name="+")
    platform = models.CharField(max_length=10, choices=PLATFORMS)
    subscription_id = models.CharField(max_length=80, help_text="The platform's id for this discount on this outlet")
    tag = models.CharField(max_length=80, blank=True)
    user_segment = models.CharField(max_length=40, blank=True)
    status = models.CharField(max_length=20, blank=True)
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    discount_pct = models.DecimalField(max_digits=9, decimal_places=2, null=True, blank=True, help_text="As Swiggy sends it: a percentage, or (above 100) a flat amount in paise")
    discount_cap = models.IntegerField(null=True, blank=True)
    min_order = models.IntegerField(null=True, blank=True)
    slots = models.JSONField(default=list, blank=True, help_text="[{day, from, to}]: when it runs; empty means always")
    for_items = models.BooleanField(default=False, help_text="Only on chosen items")
    is_active = models.BooleanField(default=True, help_text="False once a later read no longer lists it")
    seen_at = models.DateTimeField(null=True, blank=True)
    last_alerted_at = models.DateTimeField(null=True, blank=True, help_text="When ops were last told it is not showing")
    showing = models.BooleanField(null=True, blank=True, help_text="At the last comparison: shown on the customer app? Empty when it was not judged (not on now, flat or item-only)")
    compared_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "partner_offers"
        unique_together = [("outlet", "platform", "subscription_id")]


class OutletMenu(models.Model):
    """An outlet's own menu on a delivery app as the collector last saw it (core/menus.py), to notice what gets damaged."""

    outlet = models.ForeignKey("outlets.BrandOutlet", on_delete=models.CASCADE, related_name="+")
    platform = models.CharField(max_length=10, choices=PLATFORMS)
    items = models.JSONField(default=dict)
    checked_at = models.DateTimeField()

    class Meta:
        db_table = "outlet_menus"
        unique_together = [("outlet", "platform")]


class MenuChange(models.Model):
    """Something a menu lost or a price that moved. Open until the menu has it back (or staff say the change was meant)."""

    outlet = models.ForeignKey("outlets.BrandOutlet", on_delete=models.CASCADE, related_name="+")
    platform = models.CharField(max_length=10, choices=PLATFORMS)
    item_id = models.CharField(max_length=80)
    dish = models.CharField(max_length=300)
    kind = models.CharField(max_length=8, help_text="photo, desc, addon, gone or price")
    old = models.TextField(blank=True)
    new = models.TextField(blank=True)
    photo = models.BinaryField(null=True, blank=True, help_text="A copy of the photo that was removed, to upload again")
    photo_type = models.CharField(max_length=40, blank=True)
    seen_at = models.DateTimeField()
    fixed_at = models.DateTimeField(null=True, blank=True)
    closed_how = models.CharField(max_length=5, blank=True, help_text="fixed: the menu has it back. ok: staff said it was meant")

    class Meta:
        db_table = "menu_changes"
        ordering = ["-seen_at"]
        indexes = [models.Index(fields=["fixed_at", "outlet"])]


class MenuWatch(models.Model):
    """An outlet staff picked on the Menu page. The collector keeps and compares the menus of these only."""

    outlet = models.OneToOneField("outlets.BrandOutlet", on_delete=models.CASCADE, related_name="+")

    class Meta:
        db_table = "menu_watches"


class MenuNote(models.Model):
    """What staff wrote about a dish on the Menu page, such as why its photo is missing or who is on it. Kept by the dish's name,
    which survives a menu being uploaded again with new ids."""

    outlet = models.ForeignKey("outlets.BrandOutlet", on_delete=models.CASCADE, related_name="+")
    platform = models.CharField(max_length=10, choices=PLATFORMS)
    dish = models.CharField(max_length=300)
    note = models.CharField(max_length=500, blank=True)
    quiet_until = models.DateField(null=True, blank=True, help_text="No alert email about this dish before this date")
    by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "menu_notes"
        unique_together = [("outlet", "platform", "dish")]


class TeamNumber(models.Model):
    """Our own team's WhatsApp numbers for menu damage and missing offers. Apart from alert_recipients, which belongs to clients."""

    phone = models.CharField(max_length=15, unique=True)
    name = models.CharField(max_length=80, blank=True)
    all_brands = models.BooleanField(default=True)
    team = models.CharField(max_length=20, blank=True, default="", db_default="",
                            help_text="One of our teams (Client.TEAMS): hears about every brand of its clients, as they are now, plus the brands picked")
    brands = models.ManyToManyField("outlets.Brand", blank=True, related_name="+", help_text="Used when all_brands is off")

    class Meta:
        db_table = "team_alert_numbers"
        ordering = ["id"]
