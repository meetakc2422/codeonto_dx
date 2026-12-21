"""The daily email's body: what went wrong yesterday, bars for the worst dishes and outlets, and the button to the
full report. Built from tables and
inline styles only (no images, SVG or CSS classes), so it shows in every mail app without anything to download or allow."""

from html import escape as e

NAVY, BLUE, GREEN, RED, GREY, LINE, AMBER = "#0f1a36", "#2f7fd6", "#16a34a", "#dc2626", "#64748b", "#e5e9f2", "#e8910c"
TABLE = 'role="presentation" cellspacing="0" cellpadding="0" border="0"'
TOP_ROWS = 4


def _card(body: str, title: str = "", note: str = "") -> str:
    head = f'<div style="font-size:15px;font-weight:700;color:{NAVY}">{title}</div>' if title else ""
    sub = f'<div style="font-size:12px;color:{GREY};margin-top:2px">{note}</div>' if note else ""
    gap = '<div style="height:12px;line-height:12px">&nbsp;</div>' if title else ""
    return f'<div style="background:#ffffff;border:1px solid {LINE};border-radius:14px;padding:16px;margin:0 0 12px">{head}{sub}{gap}{body}</div>'


def _kpi(label: str, value: int, note: str) -> str:
    color, tint = (RED, "#fdeeee") if value else (GREEN, "#ecf8f0")
    return (f'<td width="50%" valign="top" style="padding:0 5px 10px"><div style="background:{tint};border-top:4px solid {color};border-radius:12px;padding:12px 14px">'
            f'<div style="font-size:11px;font-weight:700;letter-spacing:.6px;color:{GREY}">{label}</div>'
            f'<div style="font-size:34px;line-height:40px;font-weight:800;color:{color}">{value}</div>'
            f'<div style="font-size:11px;color:{GREY}">{note}</div></div></td>')


def _kpis(d: dict) -> str:
    cards = _kpi("1–2★ REVIEWS", d["low"], f"{d['low_unreplied']} not replied" if d["low_unreplied"] else "yesterday")
    if d["has_complaints"]:
        cards += _kpi("COMPLAINTS", d["complaints"], f"₹{d['refunds']:,} refunds" if d["refunds"] else "yesterday")
    return f'<table {TABLE} width="100%" style="margin:0 -5px"><tr>{cards}</tr></table>'


def _safety(d: dict) -> str:
    q = d["safety"]
    if not q:
        return ""
    return (f'<div style="background:#fdecec;border-left:4px solid {RED};padding:8px 10px;margin:0 0 12px;font-size:13px"><b style="color:{RED}">'
            f'Unsafe food reported: {d["safety_count"]} in 7 days</b> <span style="color:{GREY}">· latest at {e(q["outlet"])}, {e(q["day"])}</span></div>')


def _bars(d: dict, rows: list, title: str) -> str:
    """A bar per row, complaints then low reviews, with the most common problem under the name."""
    if not rows:
        return ""
    rows = rows[:TOP_ROWS]
    top = max(r["complaints"] + r["reviews"] for r in rows)
    labels, out = dict(d["problems"]), ""
    for r in rows:
        worst = max(r["problems"], key=r["problems"].get)
        said = f'{labels[worst]} {r["problems"][worst]}' if r["problems"][worst] else ""
        parts = "".join(f'<td width="{max(2, round(100 * n / top))}%" style="background:{c};height:12px;font-size:1px">&nbsp;</td>'
                        for n, c in ((r["complaints"], RED), (r["reviews"], AMBER)) if n)
        rest = 100 - round(100 * (r["complaints"] + r["reviews"]) / top)
        parts += f'<td width="{rest}%"></td>' if rest > 0 else ""
        out += (f'<tr><td width="48%" style="padding:5px 6px 5px 0;font-size:13px;font-weight:700">{e(r["name"])}'
                f'<div style="font-size:11px;font-weight:400;color:{GREY}">{said}</div></td>'
                f'<td width="42%"><table {TABLE} width="100%"><tr>{parts}</tr></table></td>'
                f'<td width="10%" align="right" style="font-size:15px;font-weight:800">{r["complaints"] + r["reviews"]}</td></tr>')
    key = (f'<span style="color:{RED}">■</span> complaints &nbsp; ' if d["has_complaints"] else "") + f'<span style="color:{AMBER}">■</span> 1–2★ reviews · 7 days'
    return _card(f'<table {TABLE} width="100%">{out}</table>', title, key)


def html_body(d: dict, when: str, link: str) -> str:
    """Deliberately short: the figures, the worst dishes and outlets as bars, and one button. The one-page report behind the
    button is what tells us who read it."""
    title = "low reviews and complaints" if d["has_complaints"] else "low reviews"
    header = (f'<div style="background:{NAVY};border-radius:14px;padding:18px 18px 16px;margin:0 0 12px">'
              f'<div style="font-size:11px;letter-spacing:1px;color:#8fc3ec;font-weight:700">SOCIALSPORK DAILY</div>'
              f'<div style="font-size:23px;font-weight:800;color:#ffffff;margin-top:4px">{e(d["brand"])}</div>'
              f'<div style="font-size:13px;color:#c7d2e5">Yesterday\'s {title} · {when}</div></div>')
    button = (f'<div style="text-align:center;padding:6px 0 4px"><a href="{e(link)}" style="display:inline-block;background:{BLUE};color:#ffffff;text-decoration:none;'
              f'padding:15px 34px;border-radius:10px;font-size:16px;font-weight:700">Open the one-page report →</a>'
              f'</div>')
    return (f'<div style="font-family:Arial,Helvetica,sans-serif;background:#eef1f7;padding:14px 8px;color:{NAVY}">'
            f'<div style="max-width:600px;margin:0 auto">{header}{_kpis(d)}{_safety(d)}{_bars(d, d["dishes"], "Food in trouble")}{_bars(d, d["outlets"], "Outlets in trouble")}{_card(button)}</div></div>')
