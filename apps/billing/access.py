"""Which modules a client's plan unlocks. Billing, not security: who sees what is still apps.outlets.access."""

from datetime import date

from rest_framework.exceptions import PermissionDenied

from apps.outlets.access import is_staff

ALWAYS_OPEN = {"overview"}  # so a lapsed account still lands somewhere and can reach billing
# pages that are not modules (no plan decides them) but can still be switched off for a client
EXTRA_PAGES = {"menu_mix": "Menu mix (Performance)", "dining": "Slots & offers", "ownership": "COCO vs FOCO", "report": "Export reports"}
NOT_LISTED = {"overview", "ai_replies", "reports", "alerts"}  # never offered as a choice: always open, or not on the sidebar
HIDDEN_MESSAGE = "This page is switched off for your account. Contact Codeonto to turn it on."


def page_hidden(client, code: str) -> bool:
    """Staff switched this page off for the client (Clients page). Overview can never be hidden."""
    return code not in ALWAYS_OPEN and code in (getattr(client, "hidden_pages", None) or [])


def subscription(client):
    return getattr(client, "subscription", None)


def unlocked(client, module_code: str) -> bool:
    if page_hidden(client, module_code):
        return False
    sub = subscription(client)
    if sub is None or module_code in ALWAYS_OPEN:
        return True
    if sub.status == "cancelled" or (sub.status == "trial" and sub.trial_ends_on and sub.trial_ends_on < date.today()):
        return False
    return sub.plan.unlocks(module_code)


def require_module(user, brand, module_code: str) -> None:
    if not is_staff(user) and not unlocked(brand.client, module_code):
        raise PermissionDenied(HIDDEN_MESSAGE if page_hidden(brand.client, module_code) else "Your plan doesn't include this. Contact Codeonto to upgrade.")


def require_page(user, client, code: str) -> None:
    """For the pages that are not modules (EXTRA_PAGES)."""
    if not is_staff(user) and page_hidden(client, code):
        raise PermissionDenied(HIDDEN_MESSAGE)
