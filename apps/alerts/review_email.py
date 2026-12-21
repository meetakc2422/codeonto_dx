"""The daily email's body: the same action list as the page behind its button, built from tables and inline styles only (no
images, SVG or CSS classes), so it shows in every mail app. The small charts are only on the page."""

from html import escape as e

INK, SOFT, RULE, PANEL = "#111827", "#6b7280", "#eceef2", "#f6f7f9"
BAD, GOOD = "#d92d20", "#067647"
SHADES = ("#f2f4f7", "#fecdca", "#f97066", "#b42318")
TABLE = 'role="presentation" cellspacing="0" cellpadding="0" border="0"'


def _figures(d: dict) -> str:
    cells = ""
    for f in d["figures"]:
        color = BAD if f["change"] > 0 else GOOD if f["change"] < 0 else SOFT
        arrow = "▲ " if f["change"] > 0 else "▼ " if f["change"] < 0 else ""
        note = f"{arrow}usual {f['usual']}" if f["usual"] is not None else "yesterday"
        cells += (f'<td width="{round(100 / len(d["figures"]))}%" valign="top"><div style="font-size:12px;color:{SOFT}">{f["label"]}</div>'
                  f'<div style="font-size:28px;font-weight:700">{f["value"]}</div><div style="font-size:12px;color:{color}">{note}</div></td>')
    return f'<table {TABLE} width="100%" style="margin:18px 0"><tr>{cells}</tr></table>'


def _reply(r: dict | None) -> str:
    if not r:
        return ""
    return (f'<div style="font-size:13px;background:{PANEL};border-radius:8px;padding:8px 11px;margin-top:8px">'
            f'<b style="color:{GOOD}">{r["by"]}:</b> {e(r["text"])}</div>')


def _actions(d: dict) -> str:
    if not d["actions"]:
        return ""
    out = '<div style="font-size:15px;font-weight:700;margin:6px 0 8px">Needs action today</div>'
    for i, a in enumerate(d["actions"], 1):
        quote = f'<div style="font-size:13px;color:{SOFT};font-style:italic;margin:7px 0 0">“{e(a["quote"])}”</div>' if a["quote"] else ""
        if a["quote_dish"]:
            quote += f'<div style="font-size:12px;font-weight:700;margin-top:2px">Dish: {e(a["quote_dish"])}</div>'
        if a["order"]:
            quote += f'<div style="font-size:12px;color:{SOFT};margin-top:4px">{e(a["order"])}</div>'
        out += (f'<table {TABLE} width="100%" style="border-top:1px solid {RULE}"><tr><td width="32" valign="top" style="padding:14px 0">'
                f'<div style="width:22px;height:22px;border-radius:11px;background:{INK};color:#ffffff;font-size:12px;font-weight:700;text-align:center;line-height:22px">{i}</div></td>'
                f'<td style="padding:14px 0"><div style="font-size:11px;font-weight:700;letter-spacing:.8px;color:{SOFT}">{e(a["outlet"].upper())}</div>'
                f'<div style="font-size:17px;font-weight:700;margin:2px 0 3px">{e(a["title"])}</div>'
                + (f'<div style="font-size:14px;font-weight:700;margin-bottom:3px">{e(a["dish"])}</div>' if a["dish"] else "") +
                f'<div style="font-size:13px;color:{BAD};font-weight:700">{e(a["fact"])}</div>{quote}'
                f'{_reply(a["reply"])}</td></tr></table>')
    return out


def _written(d: dict) -> str:
    if not d["wrote"]:
        return ""
    out = '<div style="font-size:15px;font-weight:700;margin:20px 0 8px">What customers wrote yesterday</div>'
    for w in d["wrote"]:
        out += (f'<div style="border-top:1px solid {RULE};padding:8px 0"><div style="font-size:12px;color:{SOFT}"><b style="color:{BAD}">{w["stars"]} ★</b> {e(w["outlet"])} · {e(w["app"])}</div>'
                f'<div style="font-size:13px;margin-top:3px">“{e(w["text"])}”</div>'
                + (f'<div style="font-size:12px;font-weight:700;margin-top:2px">Dish: {e(w["dishes"])}</div>' if w["dishes"] else "")
                + (f'<div style="font-size:12px;color:{SOFT};margin-top:2px">{e(w["order"])}</div>' if w["order"] else "") + _reply(w["reply"]) + "</div>")
    return out


def _dishes(d: dict) -> str:
    if not d["dishes"]:
        return ""
    both = d["has_complaints"]
    label = f'align="right" style="font-size:11px;color:{SOFT};padding:0 0 4px 8px"'
    rows = f'<tr><td></td><td {label}>Reviews</td>' + (f"<td {label}>Complaints</td>" if both else "") + "</tr>"
    for x in d["dishes"]:
        cell = f"padding:8px 0 8px 8px;border-top:1px solid {RULE};font-size:17px;font-weight:700"
        rows += (f'<tr><td style="padding:8px 0;border-top:1px solid {RULE}"><div style="font-size:14px;font-weight:700">{e(x["name"])}</div>'
                 f'<div style="font-size:12px;color:{SOFT}">{e(x["note"])}</div></td><td align="right" style="{cell}">{x["reviews"]}</td>'
                 + (f'<td align="right" style="{cell};color:{BAD}">{x["complaints"]}</td>' if both else "") + "</tr>")
    return (f'<div style="font-size:15px;font-weight:700;margin:6px 0 8px">Food complained about <span style="font-size:12px;font-weight:400;color:{SOFT}">last 7 days</span></div>'
            f'<table {TABLE} width="100%" style="margin-bottom:16px">{rows}</table>')


def _outlets(d: dict) -> str:
    if not d["outlets"]:
        return ""
    top = max(max(o["days"]) for o in d["outlets"]) or 1
    both = d["has_complaints"]
    label = f'align="right" style="font-size:11px;color:{SOFT};padding:0 0 4px 8px"'
    rows = f'<tr><td></td><td></td><td {label}>Reviews</td>' + (f"<td {label}>Complaints</td>" if both else "") + "<td></td></tr>"
    for o in d["outlets"]:
        squares = "".join(f'<span style="display:inline-block;width:11px;height:11px;border-radius:2px;margin-right:2px;font-size:1px;'
                          f'background:{SHADES[0 if not n else min(3, 1 + int(2.999 * (n - 1) / top))]}">&nbsp;</span>' for n in o["days"])
        c = o["change"]
        change = "" if not c else f"{'▲' if c > 0 else '▼'} {abs(c)}"
        cell = f"padding:8px 0;border-top:1px solid {RULE}"
        rows += (f'<tr><td style="{cell};font-size:13px;font-weight:700">{e(o["name"])}</td><td style="{cell};white-space:nowrap">{squares}</td>'
                 f'<td align="right" style="{cell};font-size:14px;font-weight:700;padding-left:8px">{o["reviews"]}</td>'
                 + (f'<td align="right" style="{cell};font-size:14px;font-weight:700;padding-left:8px">{o["complaints"]}</td>' if both else "") +
                 f'<td align="right" width="48" style="{cell};font-size:12px;color:{BAD if (c or 0) > 0 else GOOD}">{change}</td></tr>')
    return (f'<div style="font-size:15px;font-weight:700;margin:20px 0 8px">Outlets <span style="font-size:12px;font-weight:400;color:{SOFT}">last 7 days, darker = more problems</span></div>'
            f'<table {TABLE} width="100%">{rows}</table>')


def html_body(d: dict, when: str, link: str) -> str:
    unsafe = ""
    if d["unsafe"]:
        times = "once" if d["unsafe"] == 1 else f"{d['unsafe']} times"
        unsafe = (f'<div style="background:#fdecec;color:{BAD};border-radius:8px;padding:10px 12px;margin-top:12px;font-size:13px">'
                  f'<b>Unsafe food reported {times} in 7 days.</b> Latest: {e(d["unsafe_at"])}</div>')
    better = (f'<div style="background:#ecfdf3;color:{GOOD};border-radius:8px;padding:10px 12px;font-size:13px"><b>Getting better:</b> {e(d["better"])}</div>'
              if d["better"] else "")
    return (f'<div style="font-family:Arial,Helvetica,sans-serif;background:#ffffff;color:{INK};max-width:520px;margin:0 auto;padding:16px">'
            f'<div style="font-size:12px;color:{SOFT};border-bottom:1px solid {RULE};padding-bottom:10px"><b style="color:{INK}">SocialSpork</b> · {e(d["brand"])} · {when}</div>'
            f'<div style="font-size:23px;line-height:29px;font-weight:700;margin:16px 0 5px">{e(d["headline"])}</div>'
            f'<div style="font-size:14px;color:{SOFT}">{e(d["summary"])}</div>{unsafe}{_figures(d)}{_dishes(d)}{_actions(d)}{better}{_written(d)}{_outlets(d)}'
            f'<div style="text-align:center;margin-top:22px"><a href="{e(link)}" style="display:inline-block;background:{INK};color:#ffffff;text-decoration:none;'
            f'padding:13px 26px;border-radius:8px;font-size:14px;font-weight:700">Open the report</a></div></div>')
