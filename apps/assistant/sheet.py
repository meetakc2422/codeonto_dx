"""The Excel behind an answer: the tables written in it, and every row of the queries it came from.

Made from the rows the answer itself was written from, so the file and the answer always agree. `build` returns None when there is
nothing worth a file (an explanation, a single figure), and the page then shows no download button."""

import json
import re
from datetime import date, datetime
from io import BytesIO
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
SHEETS = 6  # data sheets at most
# our own row numbers, which mean nothing outside the database (order ids and Zomato / Swiggy ids stay)
HIDDEN = {"id", "client_id", "brand_id", "outlet_id", "review_id", "reply_id", "alert_id", "episode_id", "stock_out_id", "cycle_id", "payout_order_id"}
WORDS = {"kpi": "KPI", "utr": "UTR", "id": "ID", "aov": "AOV", "roas": "ROAS", "pct": "%"}

_NUMBER = re.compile(r"^([+\-−]?)\s*(₹|Rs\.?\s?)?\s*([+\-−]?)(\d[\d,]*)(\.\d+)?\s*(%?)$")
_RULE = re.compile(r"^\s*\|[\s:|-]+\|\s*$")
_LINE = re.compile(r"^\s*\|.*\|\s*$")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_STAMP = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}")


def plain(text: str) -> str:
    """The text without the marks the chat turns into bold, italics and code."""
    return re.sub(r"\*\*(.+?)\*\*|`([^`]+)`|(?<![*\w])\*(\S[^*\n]*?)\*(?![*\w])", lambda m: m[1] or m[2] or m[3], text).strip()


def tables(answer: str) -> list[list[list[str]]]:
    """The markdown tables of an answer, each as its rows with the headings first."""
    cells = lambda line: [plain(c) for c in re.sub(r"^\||\|$", "", line.strip()).split("|")]
    lines, out, i = answer.split("\n"), [], 0
    while i < len(lines) - 1:
        if _LINE.match(lines[i]) and _RULE.match(lines[i + 1]):
            head, i = cells(lines[i]), i + 2
            rows = []
            while i < len(lines) and _LINE.match(lines[i]):
                rows.append(cells(lines[i]))
                i += 1
            if rows:
                out.append([head, *rows])
        else:
            i += 1
    return out


def typed(text: str):
    """(value, number format) of a table cell: '₹1,23,456' is a number Excel can add up. Anything not plainly a number stays as written."""
    m = _NUMBER.match(text)
    if not m or (m[1] and m[3]) or (len(m[4]) > 1 and m[4][0] == "0"):
        return text, None
    digits, dec = m[4].replace(",", ""), m[5] or ""
    if len(digits) > 14:  # Excel keeps 15 digits: a long id would lose its end
        return text, None
    value = float(digits + dec) if dec or m[6] else int(digits)
    if (m[1] or m[3]) in ("-", "−"):
        value = -value
    places = "." + "0" * (len(dec) - 1) if dec else ""
    if m[6]:
        return round(value / 100, 8), f"0{places}%"
    if m[2]:
        return value, f'"₹"#,##0{places}'
    return value, (f"#,##0{places}" if places or "," in m[4] else "0" if len(digits) > 6 else "#,##0")


def heading(column: str) -> str:
    words = [WORDS.get(w, w) for w in column.replace("_", " ").split()]
    text = " ".join(words)
    return text[:1].upper() + text[1:]


def value_of(v, column: str):
    """(value, number format) of a value from the database."""
    if v is None:
        return None, None
    if isinstance(v, bool):
        return ("Yes" if v else "No"), None
    if isinstance(v, (int, float)):
        if abs(v) >= 1e15:
            return str(v), None
        name = column.lower()
        if isinstance(v, int) or float(v).is_integer():
            return v, "0" if name.endswith("id") or name in ("year", "month", "day", "week") else "#,##0"
        return v, "#,##0.00"
    if isinstance(v, (dict, list)):
        return json.dumps(v, ensure_ascii=False, default=str), None
    if isinstance(v, str) and _DATE.match(v):
        try:
            return date.fromisoformat(v), "dd mmm yyyy"
        except ValueError:
            return v, None
    if isinstance(v, str) and _STAMP.match(v):
        try:
            at = datetime.fromisoformat(v)
        except ValueError:
            return v, None
        return (at.astimezone(IST).replace(tzinfo=None) if at.tzinfo else at), "dd mmm yyyy hh:mm"
    return str(v), None


def queries(trace: list) -> list[dict]:
    """The results the answer gives the user (run_sql's excel_sheet names them), without failed or empty ones, and each result once."""
    out, seen = {}, set()
    for q in trace:
        columns = [c for c in q.get("columns") or [] if c.lower() not in HIDDEN]
        rows = q.get("rows") or []
        if not q.get("sheet") or q.get("error") or not any(r.get(c) is not None for r in rows for c in columns):
            continue
        filled = sum(r.get(c) is not None for r in rows for c in columns)
        key = json.dumps([columns, [[r.get(c) for c in columns] for r in rows]], default=str)
        if filled < 2 or key in seen:  # one lone figure is already in the answer
            continue
        seen.add(key)
        title = re.sub(r"[\\[\]:*?/\\\\]", " ", q["sheet"]).strip(" '")[:28].rstrip() or "Full data"
        out[title.lower()] = {"title": title, "columns": columns, "rows": rows, "truncated": bool(q.get("truncated"))}  # the same title again: a corrected try
    return list(out.values())[-SHEETS:]


def build(question: str, answer: str, trace: list) -> dict | None:
    """{'name': file name, 'content': the .xlsx bytes} or None."""
    from openpyxl import Workbook
    from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    shown, data = tables(answer), queries(trace)
    if not shown and not data:
        return None
    wb = Workbook()
    wb.remove(wb.active)
    bold, head_fill, grey = Font(bold=True), PatternFill("solid", fgColor="E8F0FF"), Font(color="64748B")

    def put(ws, row, col, value, fmt=None):
        cell = ws.cell(row=row, column=col)
        if isinstance(value, str):
            cell.value = ILLEGAL_CHARACTERS_RE.sub("", value)[:32000]
            cell.data_type = "s"  # a review that starts with "=" is text, never a formula
        else:
            cell.value = value
        if fmt:
            cell.number_format = fmt
        return cell

    def table(ws, top, head, rows):
        """rows: lists of (value, format). Returns the row after the table."""
        for c, h in enumerate(head, 1):
            cell = put(ws, top, c, h)
            cell.font, cell.fill = bold, head_fill
            cell.alignment = Alignment(vertical="top", wrap_text=True)
        for r, row in enumerate(rows, top + 1):
            for c, (v, fmt) in enumerate(row, 1):
                cell = put(ws, r, c, v, fmt)
                if isinstance(v, str) and len(v) > 50:
                    cell.alignment = Alignment(vertical="top", wrap_text=True)
        return top + 1 + len(rows)

    def widths(ws, top):
        for col in range(1, ws.max_column + 1):
            size = max((14 if isinstance(v, (date, datetime)) else len(f"{v:,.0f}") + 4 if isinstance(v, (int, float)) else len(str(v)) + 2
                        for (v,) in ws.iter_rows(min_row=top, min_col=col, max_col=col, values_only=True) if v is not None), default=10)
            ws.column_dimensions[get_column_letter(col)].width = min(max(size, 10), 60)

    now = datetime.now(IST).strftime("%d %b %Y, %I:%M %p")
    if shown:
        ws = wb.create_sheet("Answer")
        put(ws, 1, 1, question).font = Font(bold=True, size=13)
        put(ws, 2, 1, f"Figures as of {now}").font = grey
        row = 4
        for t in shown:
            row = table(ws, row, t[0], [[typed(c) for c in r] for r in t[1:]]) + 2
        widths(ws, 4)
    for n, q in enumerate(data, 1):
        ws = wb.create_sheet(q["title"])  # openpyxl numbers a name already taken, such as "Answer"
        top = 1
        if not shown and n == 1:
            put(ws, 1, 1, question).font = Font(bold=True, size=13)
            put(ws, 2, 1, f"Figures as of {now}").font = grey
            top = 4
        if q["truncated"]:
            put(ws, top, 1, f"Only the first {len(q['rows']):,} rows are here. Ask for a shorter period or one outlet to get the rest.").font = Font(color="B42318")
            top += 1
        table(ws, top, [heading(c) for c in q["columns"]], [[value_of(r.get(c), c) for c in q["columns"]] for r in q["rows"]])
        ws.freeze_panes = f"A{top + 1}"
        widths(ws, top)
    out = BytesIO()
    wb.save(out)
    slug = re.sub(r"[^a-z0-9]+", "-", question.lower())[:50].strip("-") or "answer"
    return {"name": f"{slug}-{datetime.now(IST):%Y-%m-%d}.xlsx", "content": out.getvalue()}
