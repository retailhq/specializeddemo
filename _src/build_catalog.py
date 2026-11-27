"""Turn catalog_raw.json (from fetch_catalog.py) into the kiosk's local data, photos and QR codes.

For every complete bike (framesets left out):
  - product page data: pitch, description, key specs, full component list,
    sizes, geometry, and every colour with all its photos
  - photos per colour: grid image (800px), HD gallery images (2000px) and thumbnails (320px), WebP
  - QR code to the bike's page on specialized.com/za/en
Writes ../data.js  (window.CATALOG = {...})

Product pages are cached gzipped in pdp_cache/; delete that folder to pick up site changes.
"""
import re, json, gzip, time, urllib.request, urllib.error, pathlib, concurrent.futures as cf
import qrcode

HERE = pathlib.Path(__file__).parent
ROOT = HERE.parent
IMG = ROOT / "img"; IMG.mkdir(exist_ok=True)
QR = ROOT / "qr"; QR.mkdir(exist_ok=True)
CACHE = HERE / "pdp_cache"; CACHE.mkdir(exist_ok=True)
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131 Safari/537.36"
SITE = "https://www.specialized.com/za/en"
IMGCDN = "https://resources.specialized.com/image/"
CAT_ORDER = ["road", "gravel", "mountain", "ebike", "kids"]
MAX_PHOTOS = 6          # per colour
DEC = json.JSONDecoder()


def get(url):
    for attempt in range(8):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=60).read()
        except urllib.error.HTTPError as e:
            if e.code != 429 or attempt == 7:
                raise
            time.sleep(5 * (attempt + 1))


def page_text(uid, url):
    """The page's embedded data stream (Next.js flight data), cached."""
    f = CACHE / f"{uid}.txt.gz"
    if f.exists():
        return gzip.decompress(f.read_bytes()).decode("utf-8")
    html = get(SITE + url).decode("utf-8")
    chunks = re.findall(r'self\.__next_f\.push\(\[1,"(.*?)"\]\)</script>', html, re.S)
    t = "".join(json.loads('"' + c + '"') for c in chunks)
    f.write_bytes(gzip.compress(t.encode("utf-8")))
    return t


def value_after(t, key, start=0):
    i = t.find(f'"{key}":', start)
    if i < 0:
        return None
    try:
        return DEC.raw_decode(t, i + len(key) + 3)[0]
    except ValueError:
        return None


def clean(s):
    s = str(s or "").replace(" ", " ").replace("�", "'").replace("’", "'")
    s = re.sub(r"</p>\s*<p>", "\n\n", s)
    s = re.sub(r"<br\s*/?>", " / ", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = re.sub(r"[ \t]+", " ", s)
    return s.strip()


def parse_pdp(t, uid):
    ov = value_after(t, "overviewData") or {}
    # This bike's own description sits right before "elevatorPitch"/"endOfLife" in its record;
    # other "description" keys on the page belong to accessories, UI text or spec rows.
    m = re.search(r'"description":("(?:[^"\\]|\\.)*"),"(?:elevatorPitch|endOfLife)"', t)
    desc = json.loads(m.group(1)) if m else (ov.get("overviewSummary") or "")

    # The bike's own colour list: colour codes end in "-<product id>" and carry photos.
    # (The page also holds colour lists for suggested accessories, e.g. helmets: skip those.)
    colours = []
    for m in re.finditer(r'"colors":\[\{"code":"[^"]*-' + re.escape(uid) + r'",', t):
        try:
            cand = DEC.raw_decode(t, m.start() + len('"colors":'))[0]
        except ValueError:
            continue
        cand = [c for c in cand if str(c.get("code", "")).endswith("-" + uid) and c.get("images")]
        if cand:
            colours = cand
            break

    specs_block = value_after(t, "productSpecs") or {}
    groups = []
    for g in specs_block.get("specs", []):
        if g.get("headline") in ("Product Details",):
            continue
        rows = [[clean(s.get("name")), clean(s.get("description"))] for s in g.get("specs", []) if s.get("description")]
        rows = [r for r in rows if r[0] not in ("Weight Size",)]
        if rows:
            groups.append([clean(g.get("headline")), rows])

    geo = (value_after(t, "productGeos") or {}).get("geos") or {}
    trims = ((value_after(t, "trimData") or {}).get("references")) or []
    i = t.find('"addOns":{"references"')
    addons = (DEC.raw_decode(t, i + len('"addOns":'))[0].get("references") or []) if i >= 0 else []
    return {
        "trims": [{"id": x.get("code"), "title": clean(x.get("trimTitle")), "desc": clean(x.get("trimDescription"))}
                  for x in trims if x.get("code")],
        "addons": [{"id": a.get("code"), "name": clean(a.get("name")), "group": clean(a.get("group")),
                    "description": clean(a.get("description")), "img": a.get("scene7Id"), "url": a.get("url"),
                    "price": next(((c.get("colorPrices") or {}).get("minPrice") for c in a.get("colors") or []
                                   if (c.get("colorPrices") or {}).get("minPrice")), None)}
                   for a in addons if a.get("code") and a.get("scene7Id")],
        "pitch": clean(value_after(t, "elevatorPitch")),
        "subheadline": clean(value_after(t, "subheadline")),
        "description": clean(desc),
        "isEbike": value_after(t, "isEbike"),
        "callouts": [[clean(c.get("headline")), clean(c.get("text"))] for c in (ov.get("callouts") or []) if c.get("text")],
        "components": groups,
        "colours": colours,
        "geo": {"sizes": geo.get("sizeHeaders") or [],
                "rows": [[clean(r["name"]), r["value"]] for r in geo.get("rows", []) if r.get("value")]},
    }


def key_specs(d):
    if d["callouts"]:
        return d["callouts"]
    flat = {n: v for _, rows in d["components"] for n, v in rows}
    want = [("Frame", "Frame"), ("Fork", "Fork"), ("Motor", "Motor"), ("Battery", "Battery"),
            ("Rear Derailleur", "Drivetrain"), ("Front Brake", "Brakes"), ("Rear Tire", "Tyres"), ("Weight", "Weight")]
    return [[label, flat[k]] for k, label in want if flat.get(k)]


def title(s):
    return re.sub(r"(^|[\s/(-])([a-z])", lambda m: m.group(1) + m.group(2).upper(), str(s or "").lower())


def safe(code):
    """Image code -> file-name-safe stem."""
    return re.sub(r"[^A-Za-z0-9_-]+", "_", code)[:120]


def fetch(job):
    src, dst = job
    if not dst.exists():
        dst.write_bytes(get(src))


def main():
    raw = json.load(open(HERE / "catalog_raw.json", encoding="utf-8"))
    bikes = {}
    for cat in CAT_ORDER:
        for r in raw.get(cat, []):
            n = r["name"].lower()
            if re.search(r"\bframe(set)?\b|module", n):  # complete bikes only
                continue
            b = bikes.setdefault(r["uid"], {"r": r, "cats": []})
            if cat not in b["cats"]:
                b["cats"].append(cat)

    with cf.ThreadPoolExecutor(2) as ex:
        texts = dict(zip(bikes, ex.map(lambda u: page_text(u, bikes[u]["r"]["url"]), bikes)))

    jobs, out = [], []
    for uid, b in bikes.items():
        r, d = b["r"], parse_pdp(texts[uid], uid)
        swatch_by_code = {s["id"]: s for s in r["swatchesJSON"]}
        colours = []
        for ci, c in enumerate(d["colours"]):
            imgs = sorted(c.get("images") or [], key=lambda i: i.get("displayOrder", 0))
            codes = [i["code"] for i in imgs if i.get("code")][:MAX_PHOTOS]
            if not codes:
                continue
            # Files are named after Specialized's image code, so a cached file can never
            # end up shown for a different product.
            photos = []
            for code in codes:
                base = IMGCDN + code + "?bg=ffffff&fm=webp"
                f = safe(code)
                jobs.append((base + "&w=2000&h=2000&q=80", IMG / f"{f}_hd.webp"))
                jobs.append((base + "&w=320&h=320&q=75", IMG / f"{f}_th.webp"))
                photos.append({"l": f"img/{f}_hd.webp", "t": f"img/{f}_th.webp"})
            grid_code = c.get("plpImageID") or codes[0]
            jobs.append((IMGCDN + grid_code + "?bg=ffffff&fm=webp&w=800&h=800&q=78", IMG / f"{safe(grid_code)}_g.webp"))
            stem = safe(grid_code)
            sw = swatch_by_code.get(c.get("code"), {})
            vals = c.get("colorValues") or []
            swatch = "::".join(vals[:2]) if vals else (sw.get("swatch") or "#999999")
            price = (c.get("colorPrices") or {}).get("minPrice")
            colours.append({"name": title(c.get("colorName") or c.get("displayName")), "swatch": swatch,
                            "s": f"img/{stem}_g.webp", "photos": photos, "price": price,
                            "sizes": [s.get("name") for s in c.get("sizes") or [] if s.get("name")]})
        if not colours:
            print("skipped (no photos):", r["name"])
            continue

        qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=10, border=2)
        qr.add_data(SITE + r["url"]); qr.make(fit=True)
        qr.make_image(fill_color="black", back_color="white").save(QR / f"{uid}.png")

        addons = []
        for a in d["addons"]:
            f = safe(a["img"])
            jobs.append((IMGCDN + a["img"] + "?bg=ffffff&fm=webp&w=600&h=600&q=78", IMG / f"{f}_a.webp"))
            addons.append({k: a[k] for k in ("id", "name", "group", "description", "price")} | {"img": f"img/{f}_a.webp"})

        cats = b["cats"]
        if d["isEbike"] and "ebike" not in cats:
            cats.append("ebike")
        out.append({
            "id": uid, "name": clean(r["name"]).replace("  ", " "), "family": r.get("productFamily") or "",
            "year": r.get("modelYear"), "price": r.get("price") or r.get("msrp"), "cats": cats,
            "sworks": r["name"].startswith("S-Works"),
            "pitch": d["pitch"], "subheadline": d["subheadline"], "description": d["description"],
            "specs": key_specs(d), "components": d["components"], "geo": d["geo"],
            "trims": d["trims"], "addons": addons,
            "colors": colours, "qr": f"qr/{uid}.png"})

    print(len(out), "bikes,", len(jobs), "image files to check/download")
    with cf.ThreadPoolExecutor(8) as ex:
        list(ex.map(fetch, jobs))

    # remove photos no longer referenced
    keep = {pathlib.Path(dst).name for _, dst in jobs}
    for f in IMG.iterdir():
        if f.name not in keep:
            f.unlink()

    # builds (trims) only link to bikes the kiosk actually has
    have = {b["id"] for b in out}
    for b in out:
        b["trims"] = [t for t in b["trims"] if t["id"] in have]
        if len(b["trims"]) < 2:
            b["trims"] = []
    # Where Specialized gives no build list, group the same model's builds ourselves:
    # "S-Works Epic 9", "Epic 9 Pro", "Epic 9 Comp" ... -> model "Epic 9", builds S-Works / Pro / Comp
    TRIM_WORDS = ["S-Works", "S-Level", "LTD", "Pro", "Expert", "Comp", "Sport", "Base", "Elite"]
    def split_model(b):
        head, _, groupset = b["name"].partition(" - ")
        words, trim = head.split(), []
        kept = []
        for w in words:
            (trim if w in TRIM_WORDS else kept).append(w)
        return " ".join(kept), " ".join(trim) or "Standard", groupset.strip()
    groups = {}
    for b in out:
        model, trim, groupset = split_model(b)
        groups.setdefault((model, b["year"]), []).append((b, trim, groupset))
    rank = {w: i for i, w in enumerate(TRIM_WORDS)}
    for members in groups.values():
        if len(members) < 2:
            continue
        members.sort(key=lambda m: -(m[0]["price"] or 0))
        trims = [{"id": b["id"], "title": trim, "desc": groupset or ""} for b, trim, groupset in members]
        if len({t["title"] + t["desc"] for t in trims}) < len(trims):
            continue          # can't tell the builds apart by name, leave them separate
        for b, _, _ in members:
            if not b["trims"]:
                b["trims"] = trims
    out.sort(key=lambda b: -(b["price"] or 0))
    data = {"categories": [["road", "Road"], ["gravel", "Gravel"], ["mountain", "Mountain"], ["ebike", "E-Bikes"], ["kids", "Kids"]],
            "bikes": out}
    (ROOT / "data.js").write_text("window.CATALOG = " + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n", encoding="utf-8")
    print("done")


if __name__ == "__main__":
    main()
