from django.conf import settings
from django.contrib import admin
from django.urls import path, re_path
from django.views.static import serve as _serve



def serve(request, path, document_root=None):
    """The dashboard's files, with Cache-Control: no-cache so browsers check for a new version on every load (a cheap
    304 when nothing changed) and never keep running an old app.js after a deploy."""
    resp = _serve(request, path, document_root=document_root)
    resp["Cache-Control"] = "no-cache"
    return resp


from apps.metrics import api as metrics
from apps.metrics import brand_targets, dining_api, freshness, portfolio, ratings_xlsx, report, snapshot, target_format, targets
from apps.outlets import api as outlets
from apps.alerts import opens as report_opens, push_api, recipients_api, reports_control_api
from apps.integrations import backfill_api, sessions_api
from apps.outlets import auth_api, mobile_api, ownership_api, ownership_payouts, staff_api, team_api
from apps.reviews import api as reviews
from apps.reviews import service_api as reply_service
from apps.stockouts import api as stockouts
from apps.complaints import api as complaints
from apps.insights import api as insights, menu_mix
from apps.uptime import api as uptime, loss as uptime_loss
from apps.payouts import ads as payout_ads
from apps.payouts import ad_budget
from apps.payouts import api as payouts
from apps.payouts import brands_api as payout_brands
from apps.payouts import dining_api as payout_dining
from apps.payouts import dining_cycles_api as payout_dining_cycles
from apps.payouts import share as payout_share
from apps.billing import api as billing
from apps.listings import api as listings
from apps.alerts import api as alerts
from apps.integrations import google_oauth, instagram
from apps.assistant import api as assistant
from apps.competition import api as competition
from apps.competition import head_to_head, market_api, market_export, offers_api, photos
from apps.competition import menu_changes_api
from apps.competition import menu_report
from apps.competition import price_compare
from apps.activity import api as activity
from apps.consult import action_points, wallet
from apps.consult import api as consult
from apps.consult import menu_api as consult_menu
from apps.consult import leads_api as consult_leads
from apps.consult import page as consult_page

def mobile_web(request, path=""):
    """The phone app's web build (frontend/m, built from mobile/ with `expo export --platform web`) at /m. Real files are served
    as they are; any other address under /m opens the app, which draws the right screen itself."""
    from pathlib import Path

    root = Path(settings.FRONTEND_DIR) / "m"
    rel = (path or "").strip("/")
    if ".." not in rel:
        for cand in (rel, f"{rel}.html", f"{rel}/index.html"):
            if cand and (root / cand).is_file():
                return serve(request, cand, document_root=root)
    return serve(request, "index.html", document_root=root)


admin.site.site_header = "Codeonto admin"
admin.site.site_title = "Codeonto"
admin.site.index_title = "Clients, brands & outlet mapping"

api = [
    path("auth/me", auth_api.me),
    path("push/device", push_api.device),
    path("push/settings", push_api.settings),
    path("brands/<int:brand_id>/backfill", backfill_api.brand_backfill),
    path("activity/ping", activity.ping),
    path("staff/activity", activity.users),
    path("staff/activity/attempts", activity.attempts),
    path("staff/activity/users/<int:user_id>", activity.user_detail),
    path("staff/consultations", consult.consultations),
    path("staff/consultations/build", consult.build),
    path("staff/consultations/plan", consult.plan_action),
    path("staff/consultations/menu", consult_menu.menu_report),
    path("staff/menu-scores/xlsx", consult_menu.menu_scores_xlsx),
    path("staff/consultations/leads", consult_leads.leads),
    path("staff/consultations/pitch", consult_leads.pitch_report),
    path("staff/consultations/settings", consult.settings_view),
    path("staff/consultations/advice", consult.advice),
    path("staff/action-points", action_points.all_action_points),
    path("staff/wallet-share", wallet.wallet_share),
    path("staff/brands/<int:brand_id>/action-points", action_points.action_points),
    path("staff/report-opens", report_opens.report_opens),
    path("staff/portfolio", portfolio.portfolio),
    path("staff/portfolio/xlsx", portfolio.portfolio_xlsx),
    path("staff/targets", targets.targets),
    path("staff/targets/brands", brand_targets.brand_targets),
    path("staff/targets/brands/match", brand_targets.match_names),
    path("staff/targets/brands/xlsx", brand_targets.brand_targets_xlsx),
    path("staff/targets/sheet", targets.targets_sheet),
    path("staff/targets/format", target_format.target_format),
    path("staff/reports-control", reports_control_api.reports_control),
    path("staff/reports-control/<slug:slug>", reports_control_api.report_update),
    path("staff/reports-control/<slug:slug>/recipients", reports_control_api.report_recipient_add),
    path("staff/reports-control/<slug:slug>/recipients/<int:recipient_id>", reports_control_api.report_recipient),
    path("staff/reports-control/<slug:slug>/recipients/<int:recipient_id>/message", reports_control_api.report_recipient_message),
    path("staff/reports-control/<slug:slug>/test", reports_control_api.report_test),
    path("staff/menu-watch", menu_changes_api.menu_watch),
    path("staff/menu-report/share", menu_report.share),
    path("staff/menu-notes", menu_changes_api.menu_note),
    path("staff/menu-prices", price_compare.menu_prices),
    path("staff/menu-prices/xlsx", price_compare.menu_prices_xlsx),
    path("staff/team-numbers", menu_changes_api.team_numbers),
    path("staff/team-numbers/test", menu_changes_api.team_number_test),
    path("staff/menu-changes", menu_changes_api.menu_changes),
    path("staff/menu-changes/<int:change_id>", menu_changes_api.menu_change_ok),
    path("staff/menu-changes/<int:change_id>/photo", menu_changes_api.menu_change_photo),
    path("staff/discounts", offers_api.discounts),
    path("staff/discounts/expected/<int:offer_id>", offers_api.expected_offer),
    path("staff/sessions", sessions_api.platform_sessions),
    path("staff/sessions/alerts", sessions_api.session_alerts),
    path("staff/reply-service", reply_service.reply_service),
    path("staff/reply-service/<int:row_id>", reply_service.reply_service_delete),
    path("staff/sessions/<int:account_id>/refresh", sessions_api.refresh_session),
    path("staff/sessions/<int:account_id>/sync-outlets", sessions_api.sync_outlets),
    path("auth/login", auth_api.login_view),
    path("auth/mobile/login", mobile_api.mobile_login),
    path("auth/otp/request", auth_api.otp_request),
    path("auth/otp/verify", auth_api.otp_verify),
    path("auth/logout", auth_api.logout_view),
    path("auth/password", auth_api.change_password),
    path("auth/account/delete-request", auth_api.delete_request),
    path("auth/password/forgot", auth_api.forgot_password),
    path("auth/password/reset", auth_api.reset_password),
    path("staff/clients", staff_api.clients),
    path("staff/clients/<int:client_id>", staff_api.client_detail),
    path("staff/clients/<int:client_id>/daily-report-test", staff_api.client_report_test),
    path("staff/clients/<int:client_id>/ids/<slug:platform>", staff_api.client_ids),
    path("industries", outlets.industries),
    path("clients", outlets.clients),
    path("clients/<int:client_id>/team", team_api.team),
    path("clients/<int:client_id>/alert-recipients", recipients_api.recipients),
    path("clients/<int:client_id>/alert-recipients/<int:rid>", recipients_api.recipient),
    path("clients/<int:client_id>/alert-recipients/<int:rid>/test", recipients_api.recipient_test),
    path("clients/<int:client_id>/team/<int:user_id>", team_api.team_member),
    path("brands", outlets.brands),
    path("brands/<int:brand_id>", outlets.brand_detail),
    path("brands/<int:brand_id>/config", outlets.brand_config),
    path("brands/<int:brand_id>/outlets", outlets.brand_outlets),
    path("brands/<int:brand_id>/outlets/import", outlets.import_outlets),
    path("brands/<int:brand_id>/outlets/link-suggestions", outlets.link_suggestions),
    path("catalog/<slug:platform>", outlets.catalog),
    path("brands/<int:brand_id>/kpis", metrics.brand_kpis),
    path("brands/<int:brand_id>/kpi-drops", metrics.brand_drops),
    path("brands/<int:brand_id>/snapshot", snapshot.brand_snapshot),
    path("brands/<int:brand_id>/kpis/<slug:kpi_code>/trend", metrics.kpi_trend),
    path("brands/<int:brand_id>/leaderboard/<slug:kpi_code>", metrics.leaderboard),
    path("brands/<int:brand_id>/outlet-table", metrics.outlet_table),
    path("brands/<int:brand_id>/rollups/reviews", metrics.run_review_rollup),
    path("brands/<int:brand_id>/reviews", reviews.brand_reviews),
    path("brands/<int:brand_id>/reviews/xlsx", reviews.brand_reviews_xlsx),
    path("brands/<int:brand_id>/reviews/summary", reviews.reviews_summary),
    path("reviews/<int:review_id>/replies", reviews.create_reply),
    path("reviews/<int:review_id>/contact", reviews.reveal_contact),
    path("brands/<int:brand_id>/money-leaked", insights.money_leaked),
    path("brands/<int:brand_id>/items", insights.item_scorecard),
    path("brands/<int:brand_id>/items/xlsx", insights.item_scorecard_xlsx),
    path("brands/<int:brand_id>/menu-mix", menu_mix.menu_mix),
    path("brands/<int:brand_id>/menu-mix/xlsx", menu_mix.menu_mix_xlsx),
    path("clients/<int:client_id>/payouts/brands", payout_brands.brand_payouts),
    path("clients/<int:client_id>/payouts/brands/xlsx", payout_brands.brand_payouts_xlsx),
    path("clients/<int:client_id>/payouts/brands/book", payout_brands.brand_book),
    path("clients/<int:client_id>/payouts/brands/book/pdf", payout_brands.brand_book_pdf),
    path("clients/<int:client_id>/ownership-comparison", ownership_api.ownership_comparison),
    path("clients/<int:client_id>/ownership-comparison/payouts", ownership_payouts.ownership_payouts),
    path("clients/<int:client_id>/ownership-comparison/payouts/xlsx", ownership_payouts.ownership_payouts_xlsx),
    path("brands/<int:brand_id>/complaints", complaints.brand_complaints),
    path("brands/<int:brand_id>/complaints/xlsx", complaints.brand_complaints_xlsx),
    path("brands/<int:brand_id>/complaints/summary", complaints.complaints_summary),
    path("complaints/<int:complaint_id>", complaints.update_complaint),
    path("complaints/<int:complaint_id>/zomato", complaints.zomato_complaint),
    path("complaints/<int:complaint_id>/zomato/action", complaints.zomato_complaint_action),
    path("brands/<int:brand_id>/stock-outs", stockouts.brand_stock_outs),
    path("brands/<int:brand_id>/stock-outs/summary", stockouts.stock_outs_summary),
    path("brands/<int:brand_id>/stock-outs/export", stockouts.stock_outs_export),
    path("uptime/changes", uptime.uptime_changes),
    path("billing/plans", billing.plans),
    path("billing/quote", billing.plan_quote),
    path("clients/<int:client_id>/billing", billing.client_billing),
    path("clients/<int:client_id>/billing/requests", billing.request_plan),
    path("brands/<int:brand_id>/ads/performance", payout_ads.ads_performance),
    path("brands/<int:brand_id>/ads/daily", payout_ads.ads_daily),
    path("brands/<int:brand_id>/ads/budgets", ad_budget.ad_budgets),
    path("brands/<int:brand_id>/ads/budgets/history", ad_budget.ad_budget_history),
    path("brands/<int:brand_id>/dining", dining_api.brand_dining),
    path("brands/<int:brand_id>/dining/export", dining_api.brand_dining_export),
    path("brands/<int:brand_id>/dining/menu", dining_api.brand_dining_menu),
    path("brands/<int:brand_id>/dining/limits", dining_api.brand_dining_limits),
    path("brands/<int:brand_id>/dining/eazydiner", dining_api.brand_dining_eazydiner),
    path("brands/<int:brand_id>/report", report.brand_report),
    path("brands/<int:brand_id>/report/xlsx", report.brand_report_xlsx),
    path("brands/<int:brand_id>/ratings/xlsx", ratings_xlsx.brand_ratings_xlsx),
    path("brands/<int:brand_id>/report/pdf", report.brand_report_pdf),
    path("brands/<int:brand_id>/report/share", report.brand_report_share),
    path("brands/<int:brand_id>/dining/payouts", payout_dining.brand_dining_payouts),
    path("brands/<int:brand_id>/dining/monthly", payout_dining.brand_dining_monthly),
    path("brands/<int:brand_id>/dining/monthly/xlsx", payout_dining.brand_dining_monthly_xlsx),
    path("brands/<int:brand_id>/dining/cycles", payout_dining_cycles.brand_dining_cycles),
    path("brands/<int:brand_id>/payouts/summary", payouts.payout_summary),
    path("brands/<int:brand_id>/payouts/line-types/<int:line_id>", payouts.review_line),
    path("brands/<int:brand_id>/payouts/cycles", payouts.payout_cycles),
    path("brands/<int:brand_id>/payouts/combined", payouts.payout_combined),
    path("brands/<int:brand_id>/payouts/combined/xlsx", payouts.payout_combined_xlsx),
    path("brands/<int:brand_id>/payouts/combined/pdf", payout_share.payout_combined_pdf),
    path("brands/<int:brand_id>/payouts/export", payouts.payout_export),
    path("brands/<int:brand_id>/payouts/share", payout_share.payout_share),
    path("brands/<int:brand_id>/payouts/statements", payouts.payout_statements),
    path("brands/<int:brand_id>/payouts/book", payouts.payout_book),
    path("brands/<int:brand_id>/payouts/book/pdf", payout_share.payout_book_pdf),
    path("brands/<int:brand_id>/payouts/analytics", payouts.payout_analytics),
    path("brands/<int:brand_id>/payouts/analytics/pdf", payout_share.payout_analytics_pdf),
    path("brands/<int:brand_id>/payouts/analytics/xlsx", payouts.payout_analytics_xlsx),
    path("brands/<int:brand_id>/payouts/cycles/<int:cycle_id>", payouts.payout_cycle_detail),
    path("brands/<int:brand_id>/freshness", freshness.brand_freshness),
    path("brands/<int:brand_id>/uptime/summary", uptime.uptime_summary),
    path("brands/<int:brand_id>/uptime/episodes", uptime.offline_episodes),
    path("brands/<int:brand_id>/uptime/xlsx", uptime.uptime_xlsx),
    path("brands/<int:brand_id>/uptime/loss", uptime_loss.offline_loss),
    path("brands/<int:brand_id>/listings", listings.brand_listings),
    path("brands/<int:brand_id>/competition", competition.competition),
    path("brands/<int:brand_id>/competition/<int:outlet_id>/locate", competition.locate),
    path("brands/<int:brand_id>/competition/<int:outlet_id>/suggest", competition.suggest),
    path("brands/<int:brand_id>/competition/<int:outlet_id>/search", competition.search),
    path("brands/<int:brand_id>/competition/<int:outlet_id>/track", competition.track),
    path("brands/<int:brand_id>/competition/<int:outlet_id>/places/<str:place_id>/reviews", competition.place_reviews),
    path("brands/<int:brand_id>/competition/<int:outlet_id>/<str:platform>", market_api.overview),
    path("brands/<int:brand_id>/competition/<int:outlet_id>/<str:platform>/locations", market_api.locations),
    path("brands/<int:brand_id>/competition/<int:outlet_id>/<str:platform>/area", market_api.set_area),
    path("brands/<int:brand_id>/competition/<int:outlet_id>/<str:platform>/peek", market_api.peek),
    path("brands/<int:brand_id>/competition/<int:outlet_id>/<str:platform>/search", market_api.search),
    path("brands/<int:brand_id>/competition/<int:outlet_id>/<str:platform>/cuisines", market_api.cuisines),
    path("brands/<int:brand_id>/competition/<int:outlet_id>/<str:platform>/suggested", market_api.suggested),
    path("brands/<int:brand_id>/competition/<int:outlet_id>/<str:platform>/track", market_api.track),
    path("brands/<int:brand_id>/competition/<int:outlet_id>/<str:platform>/us", market_api.set_us),
    path("brands/<int:brand_id>/competition/<int:outlet_id>/<str:platform>/export", market_export.export),
    path("brands/<int:brand_id>/competition/<int:outlet_id>/<str:platform>/restaurants/<str:res_id>", market_api.restaurant),
    path("brands/<int:brand_id>/competition/<int:outlet_id>/<str:platform>/restaurants/<str:res_id>/outlets", market_api.restaurant_outlets),
    path("brands/<int:brand_id>/competition/<int:outlet_id>/<str:platform>/restaurants/<str:res_id>/menu-export", market_export.menu_download),
    path("brands/<int:brand_id>/competition/<int:outlet_id>/<str:platform>/restaurants/<str:res_id>/head-to-head", head_to_head.head_to_head),
    path("brands/<int:brand_id>/competition/<int:outlet_id>/<str:platform>/head-to-head", head_to_head.head_to_head_many),
    path("brands/<int:brand_id>/competition/<int:outlet_id>/<str:platform>/restaurants/<str:res_id>/images", market_export.images),
    path("brands/<int:brand_id>/competition/<int:outlet_id>/<str:platform>/restaurants/<str:res_id>/images/edit", photos.edit_photos),
    path("brands/<int:brand_id>/competition/<int:outlet_id>/<str:platform>/restaurants/<str:res_id>/images/edit/<str:job>", photos.edit_photos_zip),
    path("google/connect", google_oauth.connect),
    path("instagram/connect", instagram.connect),
    path("instagram/callback", instagram.callback),
    path("instagram/connections/<int:pk>", instagram.disconnect),
    path("instagram/connections/<int:pk>/sync", instagram.sync),
    path("clients/<int:client_id>/instagram", instagram.client_connections),
    path("clients/<int:client_id>/instagram/feed", instagram.feed),
    path("clients/<int:client_id>/instagram/search", instagram.search),
    path("assistant/chat", assistant.chat),
    path("assistant/chat/stream", assistant.chat_stream),
    path("google/connections/<int:pk>", google_oauth.disconnect),
    path("google/connections/<int:pk>/sync", google_oauth.sync),
    path("clients/<int:client_id>/google", google_oauth.client_connections),
    path("brands/<int:brand_id>/alerts", alerts.brand_alerts),
]

urlpatterns = [
    path("admin/", admin.site.urls),
    path("g/oauth/callback/", google_oauth.callback),
    path("codeonto/googleservices/oauth/callback/", google_oauth.callback),  # same handler under the api.codeonto.com address
    *[path(f"api/{p.pattern}", p.callback) for p in api],
    path("r/<str:token>/<str:name>", report.shared_report),  # an older shared report link (the code, then a name)
    path("go/<str:token>", report_opens.go),  # the tracked button in the review email
    path("r/<str:token>", report.shared_report),  # a shared report link: no login, long random address, expires
    path("c/<str:token>", consult_page.page),  # an owner's daily consultation: no login, long random address, 7 days
    path("c/<str:token>/audio/<str:lang>", consult_page.audio),
    path("c/<str:token>/pdf", consult_page.pdf),
    re_path(r"^m(?:/(?P<path>.*))?$", mobile_web),
    # Dashboard (static SPA)
    path("", serve, {"path": "index.html", "document_root": settings.FRONTEND_DIR}),
    # plain HTML (no JavaScript) so Google's OAuth verification can read them
    path("support", serve, {"path": "support.html", "document_root": settings.FRONTEND_DIR}),
    path("privacy", serve, {"path": "privacy.html", "document_root": settings.FRONTEND_DIR}),
    path("terms", serve, {"path": "terms.html", "document_root": settings.FRONTEND_DIR}),
    path("about", serve, {"path": "about.html", "document_root": settings.FRONTEND_DIR}),
    re_path(r"^(?P<path>(app\.js|styles\.css|assets/.+))$", serve, {"document_root": settings.FRONTEND_DIR}),
]
