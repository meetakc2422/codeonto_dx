from django.contrib import admin

from .models import Competitor, ExpectedOffer, OfferChange, OutletOffers, OutletPlace, Place


@admin.register(Place)
class PlaceAdmin(admin.ModelAdmin):
    list_display = ("name", "rating", "rating_count", "refreshed_at")
    search_fields = ("name", "address", "place_id")


@admin.register(OutletPlace)
class OutletPlaceAdmin(admin.ModelAdmin):
    list_display = ("outlet", "place")


@admin.register(Competitor)
class CompetitorAdmin(admin.ModelAdmin):
    list_display = ("outlet", "place", "distance_m", "is_tracked")
    list_filter = ("is_tracked",)


@admin.register(ExpectedOffer)
class ExpectedOfferAdmin(admin.ModelAdmin):
    list_display = ("outlet", "platform", "code", "text", "is_active", "last_alerted_at")
    list_filter = ("platform", "is_active")
    search_fields = ("code", "text", "outlet__outlet_name", "outlet__brand__name")


@admin.register(OutletOffers)
class OutletOffersAdmin(admin.ModelAdmin):
    list_display = ("outlet", "platform", "checked_at", "changed_at")
    list_filter = ("platform",)


@admin.register(OfferChange)
class OfferChangeAdmin(admin.ModelAdmin):
    list_display = ("seen_at", "outlet", "platform", "kind", "code", "text")
    list_filter = ("platform", "kind")
