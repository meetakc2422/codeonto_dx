"""Answer a Zomato customer complaint from the dashboard: give the refund, or dismiss it with a reason.

These calls were captured from Zomato's partner dashboard (30 Nov 2026) and are sent with the outlet's saved merchant login.
A refund is real money out of the restaurant's payout and cannot be undone, so:
  - nothing is sent unless ZOMATO_COMPLAINT_ACTIONS=on; otherwise the request is only recorded (a dry run) so it can be compared
    with what Zomato's own dashboard sends;
  - the complaint's state is read live from Zomato just before, never from our possibly old copy;
  - only the request forms actually seen are sent: an open complaint gets the full requested amount, a dismissed one an amount
    within the limits Zomato gives; anything else is refused;
  - each attempt is recorded before it goes out; one that may have reached Zomato blocks any further attempt (no retries).
"""

import json
import os
import re
from decimal import Decimal, InvalidOperation

from django.db import transaction

from apps.reviews.zomato_send import _login_cookies, merchant_session

from .models import Complaint, ComplaintAction

BASE = "https://www.zomato.com/merchant-api"
OPTIONS_URL = f"{BASE}/customer-issue/get-compensation-options"
REFUND_URL = f"{BASE}/customer-issue/compensate-customer"
FEEDBACK_URL = f"{BASE}/support/feedback"
DETAILS_URL = f"{BASE}/orders/order-details"
REFERER = "https://www.zomato.com/partners/o2-business/customerIssues"
OPEN, DISMISSED = "OPENED", "FEEDBACK_SUBMITTED"
OTHER = "Other reasons"
REASONS = ["Issue is not clear with the information shared", "Reached out to customer directly", OTHER]


class Refused(Exception):
    """Nothing was sent; the message says why, in words for the person."""


def enabled() -> bool:
    return os.getenv("ZOMATO_COMPLAINT_ACTIONS", "").strip().lower() == "on"


def _session(complaint: Complaint):
    cookies = _login_cookies(complaint.outlet)
    if complaint.platform_id != "zomato" or not complaint.outlet.zomato_id or not cookies:
        raise Refused("There is no saved Zomato login for this outlet.")
    s = merchant_session(cookies)
    s.headers.update({"referer": REFERER, "x-zomato-source-identifier": "merchant-dashboard"})
    return s


def _get(s, url: str, params: dict) -> dict:
    try:
        r = s.get(url, params=params, timeout=15)
        r.raise_for_status()
        return r.json()
    except Exception as e:  # noqa: BLE001  reading only: nothing to undo
        raise Refused("Couldn't read this complaint from Zomato just now. Nothing was sent.") from e


def _money(v) -> Decimal | None:
    try:
        return Decimal(str(v).replace(",", "").strip()).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        return None


def requested_amount(issue: dict) -> Decimal | None:
    """'Refund requested; ₹224.06' or 'Dismissed; Refund of ₹765.90 was requested' -> the amount."""
    m = re.search(r"₹\s*([\d,]+(?:\.\d+)?)", str((issue.get("issueStatus") or {}).get("title") or ""))
    return _money(m.group(1)) if m else None


def live(complaint: Complaint, s=None) -> dict:
    """The complaint as Zomato has it now: its state, the amount asked for and, for a dismissed one, the refund choices."""
    s = s or _session(complaint)
    data = _get(s, DETAILS_URL, {"tab_id": complaint.order_id, "view": "customer_complaints_v2"})
    ref = str((complaint.raw or {}).get("referenceId") or "")
    issues = ((data.get("order") or {}).get("serviceRecovery") or {}).get("customerIssues") or []
    issue = next((i for i in issues if ref and str(i.get("referenceId")) == ref), None)
    if not issue:
        raise Refused("Zomato no longer lists this complaint. Check it on the Zomato dashboard.")
    state = str((issue.get("issueStatus") or {}).get("status") or "")
    out = {"ref": ref, "state": state, "requested": requested_amount(issue), "issues_on_order": len(issues), "options": [], "min": None, "max": None}
    if state == DISMISSED:
        o = _get(s, OPTIONS_URL, {"tab_id": complaint.order_id})
        custom = o.get("customOption") or {}
        out["options"] = [a for a in (_money(x.get("amount")) for x in o.get("compensationOptions") or []) if a]
        out["min"], out["max"] = _money(custom.get("lowerLimit")), _money(custom.get("upperLimit"))
    return out


def refund_request(complaint: Complaint, now: dict, amount) -> dict:
    """The body to send for a refund, in one of the two forms Zomato's dashboard was seen to use."""
    amount = _money(amount)
    if amount is None or amount <= 0:
        raise Refused("Enter the amount to refund.")
    if now["state"] == OPEN:
        if amount != now["requested"]:
            raise Refused("For an open complaint only the full requested amount can be sent from here. Use Zomato's dashboard for a part refund.")
        return {"id": now["ref"], "has_merchant_opted_refund": 1, "refund_option_id": 1, "amount": float(amount), "percentage": 100,
                "res_id": str(complaint.outlet.zomato_id)}
    if now["state"] == DISMISSED:
        lo, hi = now["min"], now["max"]
        if lo is None or hi is None:
            raise Refused("Zomato didn't say how much may be refunded. Nothing was sent.")
        if not (lo <= amount <= hi or amount in now["options"]):
            raise Refused(f"The amount must be between ₹{lo} and ₹{hi}.")
        return {"id": now["ref"], "tab_id": str(complaint.order_id), "amount": float(amount), "refund_type": "SOURCE"}
    raise Refused("This complaint is already closed on Zomato.")


def dismiss_request(complaint: Complaint, now: dict, reason: str, text: str = "") -> dict:
    if now["state"] != OPEN:
        raise Refused("Only an open complaint can be dismissed.")
    if reason not in REASONS:
        raise Refused("Pick a reason.")
    text = " ".join((text or "").split())[:300]
    if reason == OTHER and not text:
        raise Refused("Write the reason.")
    return {"order_id": str(complaint.order_id), "res_id": str(complaint.outlet.zomato_id), "category_id": 80010,
            "support_option": "Order related issues", "support_suboption": "Customer complaint", "feedback": "negative",
            "description": f"{OTHER} - {text}" if reason == OTHER else reason}


def _claim(complaint: Complaint, kind: str, payload: dict, user, status: str) -> ComplaintAction:
    """Record the attempt before anything goes out. The row lock makes two clicks at once into one attempt."""
    with transaction.atomic():
        Complaint.objects.select_for_update().get(pk=complaint.pk)
        # a refund is blocked by any refund that may have gone out; so is a dismissal by a dismissal or by a refund
        blocking = ["refund"] if kind == "refund" else ["refund", "dismiss"]
        if status != ComplaintAction.DRY_RUN and ComplaintAction.objects.filter(
                complaint__order_id=complaint.order_id, complaint__external_id=complaint.external_id, kind__in=blocking,
                status__in=ComplaintAction.MAY_HAVE_GONE).exists():
            raise Refused("This was already sent (or may have been). Check the complaint on Zomato; it won't be sent again from here.")
        return ComplaintAction.objects.create(complaint=complaint, kind=kind, payload=payload, status=status,
                                              by=user.get_username()[:150])


def send(complaint: Complaint, kind: str, user, **data) -> dict:
    """Do one action ('refund' with amount, or 'dismiss' with reason and text). {"status", "detail", "payload"}."""
    import requests

    s = _session(complaint)
    now = live(complaint, s)
    if kind == "refund":
        url, payload = REFUND_URL, refund_request(complaint, now, data.get("amount"))
    else:
        url, payload = FEEDBACK_URL, dismiss_request(complaint, now, data.get("reason"), data.get("text", ""))
    if not enabled():
        _claim(complaint, kind, payload, user, ComplaintAction.DRY_RUN)
        return {"status": ComplaintAction.DRY_RUN, "payload": payload,
                "detail": "Test mode: nothing was sent to Zomato. This is the request that would be sent."}
    action = _claim(complaint, kind, payload, user, ComplaintAction.SENDING)

    def done(status: str, detail: str, http=None, body: str = "") -> dict:
        action.status, action.http_status, action.response = status, http, body[:2000]
        action.save(update_fields=["status", "http_status", "response", "updated_at"])
        return {"status": status, "detail": detail, "payload": payload}

    check = "Zomato did not confirm. Check the complaint on Zomato; it won't be sent again from here."
    try:
        r = s.post(url, json=payload, timeout=25)
    except requests.exceptions.ConnectTimeout:
        return done(ComplaintAction.FAILED, "Couldn't reach Zomato. Nothing was sent.")
    except Exception as e:  # noqa: BLE001  it may or may not have arrived: never retried
        return done(ComplaintAction.UNKNOWN, check, body=type(e).__name__)
    if r.status_code in (401, 403, 429):
        return done(ComplaintAction.FAILED, f"Zomato refused the request ({r.status_code}): the saved login may have expired. Nothing was sent.", r.status_code, r.text)
    if 400 <= r.status_code < 500:
        return done(ComplaintAction.FAILED, f"Zomato rejected the request ({r.status_code}).", r.status_code, r.text)
    if r.status_code != 200:
        return done(ComplaintAction.UNKNOWN, check, r.status_code, r.text)
    try:
        body = r.json()
    except (json.JSONDecodeError, ValueError):
        return done(ComplaintAction.UNKNOWN, check, r.status_code, r.text)
    if isinstance(body, dict) and (body.get("status") in (False, "failed", "error") or body.get("success") is False):
        return done(ComplaintAction.FAILED, str(body.get("message") or "Zomato said the request failed."), r.status_code, r.text)
    return done(ComplaintAction.SENT, "Refund sent to Zomato." if kind == "refund" else "Dismissal sent to Zomato.", r.status_code, r.text)
