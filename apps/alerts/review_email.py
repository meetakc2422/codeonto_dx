"""The daily email's body: the same three things as the page behind its button, built from tables and inline styles only (no
images, SVG or CSS classes), so it shows in every mail app without anything to download or allow."""

from html import escape as e

NAVY, BLUE, GREEN, RED, GREY, CARD = "#0f1a36", "#2f7fd6", "#16a34a", "#dc2626", "#64748b", "#f5f7fb"
TABLE = 'role="presentation" cellspacing="0" cellpadding="0" border="0"'


def _number(value: int, label: str) -> str:
    color, tint = (RED, "#fdeeee") if value else (GREEN, "#ecf8f0")
    return (f'<td width="50%" align="center" style="padding:0 5px"><div style="background:{tint};border-radius:14px;padding:14px 4px">'
            f'<div style="font-size:46px;line-height:52px;font-weight:800;color:{color}">{value}</div>'
            f'<div style="font-size:13px;font-weight:700">{label}</div></div></td>')


def _list(title: str, rows: list) -> str:
    if not rows:
        return ""
    out = (f'<div style="font-size:17px;font-weight:800;margin:20px 0 8px">{title} '
           f'<span style="font-size:11px;font-weight:400;color:{GREY}">last 7 days</span></div>')
    for r in rows:
        said = f'<div style="font-size:12px;color:{GREY}">{e(r["problem"])}</div>' if r["problem"] else ""
        out += (f'<table {TABLE} width="100%" style="background:{CARD};border-left:4px solid {RED};border-radius:8px;margin:0 0 6px"><tr>'
                f'<td style="padding:9px 12px;font-size:14px;font-weight:700">{e(r["name"])}{said}</td>'
                f'<td align="right" style="padding:9px 12px;font-size:22px;font-weight:800;color:{RED}">{r["count"]}</td></tr></table>')
    return out


def html_body(d: dict, when: str, link: str) -> str:
    numbers = _number(d["low"], "bad reviews") + (_number(d["complaints"], "complaints") if d["has_complaints"] else "")
    money = (f'<div style="text-align:center;font-size:13px;color:{GREY};margin-top:8px">₹{d["refunds"]:,} refunded</div>'
             if d["has_complaints"] and d["refunds"] else "")
    unsafe = ""
    if d["unsafe"]:
        times = "once" if d["unsafe"] == 1 else f"{d['unsafe']} times"
        unsafe = (f'<div style="background:{RED};color:#ffffff;border-radius:8px;padding:10px 12px;margin-top:12px;font-size:14px;font-weight:700">'
                  f'Unsafe food reported {times} in 7 days<div style="font-size:12px;font-weight:400">Latest: {e(d["unsafe_at"])}</div></div>')
    return (f'<div style="font-family:Arial,Helvetica,sans-serif;background:#ffffff;color:{NAVY};max-width:420px;margin:0 auto;padding:8px">'
            f'<div style="background:{NAVY};border-radius:14px;padding:14px 16px;margin:0 0 12px">'
            f'<div style="font-size:21px;font-weight:800;color:#ffffff">{e(d["brand"])}</div><div style="font-size:13px;color:#c7d2e5">{when}</div></div>'
            f'<table {TABLE} width="100%"><tr>{numbers}</tr></table>{money}{unsafe}'
            f'{_list("Fix this food", d["dishes"])}{_list("Check these outlets", d["outlets"])}'
            f'<div style="text-align:center;margin-top:18px"><a href="{e(link)}" style="display:inline-block;background:{BLUE};color:#ffffff;'
            f'text-decoration:none;padding:13px 28px;border-radius:10px;font-size:15px;font-weight:700">Open the report →</a></div></div>')
