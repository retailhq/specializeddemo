"""Import the Oakley cycling eyewear into the Specialized kiosk.

Input: oakley_images.zip, built in Chrome from the oakley.com cycling sunglasses pages
       (oakley_raw.json + img/*.webp product photos, 1000px).
Output: ../oakley/*.webp, ../qr/oakley_*.png and ../oakley.js  (window.OAKLEY = {...})

Usage:  python import_oakley.py "C:/Users/<you>/Downloads/oakley_images.zip"
No prices are included on purpose (shown as "Ask in store").
"""
import sys, re, json, zipfile, pathlib, html
import qrcode

HERE = pathlib.Path(__file__).parent
ROOT = HERE.parent
OUT = ROOT / "oakley"; OUT.mkdir(exist_ok=True)
QR = ROOT / "qr"
MAX_VARIANTS = 8
PRODUCT_URL = "https://www.oakley.com/en-us/product/"

# Display names from the oakley.com cycling list (the product data leaves many blank)
NAMES = {
    "W0OW8001": "Oakley Meta Vanguard", "W0OW8002": "Oakley Meta HSTN", "W0OO9208": "Radar EV Path",
    "W0OO9208TRS": "Radar EV Path Transitions", "W0OO9188": "Flak 2.0 XL", "W0OO9488": "Flak 2.0 XXL",
    "W0OO9511": "Flak 2.0 S", "W0OO9403": "Sphaera", "W0OO9499": "Sphaera Slash", "W0OO9531": "Sphaera Strike",
    "W0OO9531GI": "Sphaera Strike Giro d'Italia Collection", "W0OO9531TDF": "Sphaera Strike 2026 Tour de France",
    "W0OO9400": "BiSphaera", "W0OO9406": "Sutro", "W0OO9406A": "Sutro (Low Bridge Fit)", "W0OO9462": "Sutro S",
    "W0OO9463": "Sutro Lite", "W0OO9463TRS": "Sutro Lite Transitions", "W0OO9496": "Sutro Lite S",
    "W0OO9465": "Sutro Lite Sweep", "W0OO9465MVDP": "Sutro Lite Sweep Mathieu van der Poel Signature Series",
    "W0OO9465TDF": "Sutro Lite Sweep 2027 Tour de France", "W0OO6025": "Sutro TI Sweep",
    "W0OO9235": "Encoder Strike", "W0OO9290": "Jawbreaker", "W0OO9455M": "Kato", "W0OO9481D": "QNTM Kato",
    "W0OO9501": "Velo Kato", "W0OO9501TDF": "Velo Kato 2027 Tour de France", "W0OO9484D": "RSLV",
    "W0OO9524D": "RSLV 141", "W0OO9527D": "RSLV Lite", "W0OO9510": "Radar EV S Path", "W0OO9541": "Radar EV Heater",
    "W0OO9242TDF": "HSTN 2026 Tour de France", "W0OJ9010": "Resistor (Youth Fit)", "W0OJ9015": "Resistor Sweep (Youth Fit)",
    "W0OO7107M": "Airbrake MTB Goggles", "W0OO7117M": "O-Frame 2.0 PRO MTB Goggles",
}
# Shelf order on the kiosk: performance first
ORDER = ["W0OO9208", "W0OO9465", "W0OO9406", "W0OO9501", "W0OO9531", "W0OO9403", "W0OO9188", "W0OO9463",
         "W0OO9484D", "W0OO9527D", "W0OO9541", "W0OO9481D", "W0OO9400", "W0OO9499", "W0OO9290", "W0OO9235",
         "W0OW8001", "W0OW8002"]


TRYON_PAGE = "https://retailhq.github.io/specializeddemo/tryon.html"
# Option 1 try-on: Oakley Meta glasses are sold (and tried on) on meta.com, not oakley.com
TRYON_LINKS = {"W0OW8001": "https://www.meta.com/ai-glasses/oakley-meta-vanguard/",
               "W0OW8002": "https://www.meta.com/ai-glasses/oakley-meta-hstn/"}
# straight-on product shot: __fr / __cfr (sunglasses), _000A (goggles), main_010 (Jawbreaker set)
FRONT = re.compile(r"(__fr|__cfr|_000A|main_010)\.webp$")


def make_qr(url, path):
    q = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=10, border=2)
    q.add_data(url); q.make(fit=True)
    q.make_image(fill_color="black", back_color="white").save(path)


def alpha_box(path):
    """Bounding box of the glasses (non-transparent pixels, ignoring the soft shadow) as fractions of the image."""
    from PIL import Image
    im = Image.open(path).convert("RGBA")
    a = im.getchannel("A").point(lambda x: 255 if x > 150 else 0)
    l, t, r, b = a.getbbox() or (0, 0, im.width, im.height)
    return [round(l / im.width, 4), round(t / im.height, 4), round(r / im.width, 4), round(b / im.height, 4)]


def kind(code, name):
    if code.startswith("W0OW"):
        return "smart", "Smart glasses"
    if "Goggles" in name:
        return "goggles", "MTB goggles"
    if code.startswith("W0OJ") or "Youth" in name:
        return "youth", "Youth"
    return "sun", "Sunglasses"


def clean(s):
    s = html.unescape(str(s or "")).replace("\u00a0", " ")
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def lens_tags(variants):
    text = " ".join(v.get("lens", "") for v in variants).lower()
    tags = []
    if "prizm" in text: tags.append("Prizm")
    if "polar" in text: tags.append("Polarized")
    if "photochrom" in text or "transitions" in text: tags.append("Photochromic")
    return tags


def main(zip_path):
    z = zipfile.ZipFile(zip_path)
    raw = json.loads(z.read("oakley_raw.json"))
    names_in_zip = set(z.namelist())
    for old in OUT.glob("*.webp"):
        old.unlink()

    products = []
    for p in raw:
        code = p["code"]
        name = NAMES.get(code) or clean(p.get("name")) or code
        k, klabel = kind(code, name)
        variants = []
        for v in p["variants"][:MAX_VARIANTS]:
            photos = []
            for u in v["imgs"]:
                member = "img/" + u.split("/")[-1].rsplit(".", 1)[0] + ".webp"
                if member in names_in_zip:
                    (OUT / member[4:]).write_bytes(z.read(member))
                    photos.append("oakley/" + member[4:])
            # 3/4 view first (it shows the lens best), then side, then front
            photos.sort(key=lambda f: 0 if "__qt" in f else 1 if "__lt" in f else 2)
            if photos:
                var = {"frame": clean(v.get("frame")).title(), "lens": clean(v.get("lens")), "photos": photos}
                front = next((f for f in photos if FRONT.search(f)), None)
                if front:   # straight-on cut-out used by the phone try-on page, plus where the glasses sit in it
                    var["front"] = front
                    var["fb"] = alpha_box(ROOT / front)
                variants.append(var)
        if not variants:
            continue
        make_qr(TRYON_LINKS.get(code, PRODUCT_URL + code), QR / f"oakley_{code}.png")
        for i, var in enumerate(variants):          # option 2: our own try-on page, one QR per colourway
            if var.get("front"):
                make_qr(f"{TRYON_PAGE}?p={code}&v={i}", QR / f"tryon_{code}_{i}.png")
        badge = clean(p.get("badge")).title()
        if re.search(r"deal|clearance|sale", badge, re.I):   # oakley.com US promotions don't apply in store
            badge = ""
        products.append({"id": code, "name": name, "kind": k, "kindLabel": klabel, "badge": badge,
                         "desc": clean(p.get("desc")), "lens": lens_tags(p["variants"]), "colours": len(p["variants"]),
                         "variants": variants, "qr": f"qr/oakley_{code}.png"})

    rank = {c: i for i, c in enumerate(ORDER)}
    products.sort(key=lambda x: (rank.get(x["id"], 100), {"sun": 0, "smart": 1, "goggles": 2, "youth": 3}[x["kind"]], x["name"]))
    kinds = [[k, lbl] for k, lbl in [("sun", "Sunglasses"), ("smart", "Smart glasses"), ("goggles", "MTB goggles"), ("youth", "Youth")]
             if any(p["kind"] == k for p in products)]
    (ROOT / "oakley.js").write_text("window.OAKLEY = " + json.dumps({"kinds": kinds, "products": products}, ensure_ascii=False,
                                    separators=(",", ":")) + ";\n", encoding="utf-8")
    print(len(products), "products,", sum(len(p["variants"]) for p in products), "colourways,",
          len(list(OUT.glob("*.webp"))), "photos")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else str(pathlib.Path.home() / "Downloads" / "oakley_images.zip"))
