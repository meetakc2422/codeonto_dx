"""Check, then fill, the Zomato and Swiggy ids of each brand's outlets from the ids sheet (a Google Sheet shared by link, or a CSV file).

    python manage.py map_from_sheet URL_OR_FILE                    # report only, changes nothing
    python manage.py map_from_sheet URL_OR_FILE --apply            # fill ids on outlets that already exist
    python manage.py map_from_sheet URL_OR_FILE --apply --create   # also create outlets the sheet has and the app does not

Only ids the collector has already found (catalog) are mapped. An id nobody owns yet is assigned to the brand's client; one owned by another client is left alone. Nothing is overwritten."""
import csv
import io
import re
import urllib.request

from django.core.management.base import BaseCommand, CommandError

from apps.outlets.models import Brand, BrandOutlet, SwiggyOutlet, ZomatoOutlet


def sheet_rows(source: str) -> list[dict]:
    """[{brand, outlet, zomato, swiggy}] from the sheet: brand in column A, outlet in B, Zomato id in C, Swiggy id in D."""
    if source.startswith("http"):
        m = re.search(r"/d/([\w-]+)", source)
        if not m:
            raise CommandError("Could not find the sheet id in that link.")
        gid = (re.search(r"gid=(\d+)", source) or [None, "0"])[1]
        url = f"https://docs.google.com/spreadsheets/d/{m.group(1)}/export?format=csv&gid={gid}"
        text = urllib.request.urlopen(url, timeout=30).read().decode("utf-8-sig")
    else:
        text = open(source, encoding="utf-8-sig").read()
    out = []
    for r in csv.reader(io.StringIO(text)):
        r = (r + [""] * 4)[:4]
        brand, outlet, z, s = (x.strip() for x in r)
        if not brand or brand.lower().startswith("total") or brand.lower() == "brand name":
            continue
        out.append({"brand": brand, "outlet": outlet, "zomato": z if z.isdigit() else "", "swiggy": s if s.isdigit() else ""})
    return out


def key(name: str) -> str:
    """Brand names compared without case, spaces or punctuation: Cake 'O' Clocks = cake o clocks."""
    return re.sub(r"[^a-z0-9]", "", (name or "").lower())


def plan(rows: list[dict], aliases: dict[str, str] | None = None) -> list[dict]:
    """One decision per sheet row: {row, status, note, outlet, set}. Changes nothing."""
    brands = {}
    for b in Brand.objects.select_related("client"):
        brands.setdefault(key(b.name), []).append(b)
    out = []
    for row in rows:
        def add(status, note="", outlet=None, set_=None, brand=None):
            out.append({"row": row, "status": status, "note": note, "outlet": outlet, "set": set_ or {}, "brand": brand})
        if not row["zomato"] and not row["swiggy"]:
            add("no ids", "closed or empty in the sheet")
            continue
        found = brands.get(key((aliases or {}).get(key(row["brand"]), row["brand"])), [])  # an alias points a sheet name at the brand the app already has
        if len(found) != 1:
            add("brand not found" if not found else "brand ambiguous", f"{len(found)} brands called '{row['brand']}'")
            continue
        brand = found[0]
        z = ZomatoOutlet.objects.filter(pk=row["zomato"]).first() if row["zomato"] else None
        s = SwiggyOutlet.objects.filter(pk=row["swiggy"]).first() if row["swiggy"] else None
        notes = []
        for label, wanted, item in (("Zomato", row["zomato"], z), ("Swiggy", row["swiggy"], s)):
            if wanted and not item:
                notes.append(f"{label} {wanted} not found by the collector yet")
            elif item and item.client_id not in (None, brand.client_id):
                notes.append(f"{label} {wanted} belongs to another client ({item.client})")
        # an id nobody owns yet is handed to this brand's client when applied; one owned by another client is never touched
        usable = {k: v for k, v in (("zomato", z), ("swiggy", s)) if v and v.client_id in (None, brand.client_id)}
        mine = BrandOutlet.objects.filter(brand=brand)
        existing = next((o for o in mine if (z and o.zomato_id == z.pk) or (s and o.swiggy_id == s.pk)), None)
        if existing:
            todo = {}
            for k, v in usable.items():
                have = getattr(existing, f"{k}_id")
                if have == v.pk:
                    continue
                if have:
                    notes.append(f"{k} already {have}, sheet says {v.pk}")
                elif v.brand_outlet if hasattr(v, "brand_outlet") else False:
                    notes.append(f"{k} {v.pk} is mapped to another outlet")
                else:
                    todo[k] = v
            add("fill" if todo else "already mapped", "; ".join(notes), existing, todo, brand)
        else:
            taken = [k for k, v in usable.items() if BrandOutlet.objects.filter(**{f"{k}_id": v.pk}).exists()]
            if taken:
                notes.append(f"{', '.join(taken)} id is mapped to another outlet")
                add("conflict", "; ".join(notes), None, {}, brand)
            elif usable:
                add("create", "; ".join(notes), None, usable, brand)
            else:
                add("blocked", "; ".join(notes), None, {}, brand)
    return out


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, parser):
        parser.add_argument("source")
        parser.add_argument("--apply", action="store_true")
        parser.add_argument("--create", action="store_true", help="with --apply: also create the outlets the app does not have")
        parser.add_argument("--alias", action="append", default=[], metavar="SHEET NAME=APP BRAND",
                            help="the sheet calls a brand something else than the app does, e.g. --alias \"Kendo Ramen Bar=Kendo\" (repeatable)")

    def handle(self, source, apply=False, create=False, alias=(), **opts):
        aliases = {}
        for a in alias:
            left, _, right = a.partition("=")
            if not right.strip():
                raise CommandError(f"--alias needs SHEET NAME=APP BRAND, got '{a}'")
            aliases[key(left)] = right.strip()
        decisions = plan(sheet_rows(source), aliases)
        counts = {}
        for d in decisions:
            counts[d["status"]] = counts.get(d["status"], 0) + 1
            if d["status"] != "already mapped":
                r = d["row"]
                self.stdout.write(f"{d['status']:<15} {r['brand']} · {r['outlet']}  (Z {r['zomato'] or '-'}, S {r['swiggy'] or '-'})  {d['note']}")
        self.stdout.write("")
        self.stdout.write("  ".join(f"{k}: {v}" for k, v in sorted(counts.items())))
        if not apply:
            self.stdout.write("Report only. Nothing changed. Add --apply to fill ids" + " (and --create to add new outlets)." )
            return
        done = made = 0
        for d in decisions:
            if d["status"] == "fill":
                for k, v in d["set"].items():
                    if v.client_id is None:
                        v.client = d["brand"].client
                        v.save(update_fields=["client"])
                    setattr(d["outlet"], k, v)
                d["outlet"].save()
                done += 1
            elif d["status"] == "create" and create:
                for v in d["set"].values():
                    if v.client_id is None:
                        v.client = d["brand"].client
                        v.save(update_fields=["client"])
                o = d["set"].get("zomato") or d["set"].get("swiggy")
                BrandOutlet.objects.create(brand=d["brand"], outlet_name=d["row"]["outlet"] or o.name, area=o.area, city=o.city,
                                           zomato=d["set"].get("zomato"), swiggy=d["set"].get("swiggy"))
                made += 1
        self.stdout.write(f"Filled ids on {done} outlets, created {made}.")
