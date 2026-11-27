"""Pull the Specialized ZA bike catalogue (per category) into catalog_raw.json."""
import re, json, urllib.request, pathlib
HERE = pathlib.Path(__file__).parent
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131 Safari/537.36"
CATS = [("road", "road-bikes"), ("mountain", "mountain-bikes"), ("ebike", "electric-bikes"),
        ("gravel", "gravel-bikes"), ("kids", "kids-bikes"), ("city", "city-bikes")]

def page_data(url):
    html = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=60).read().decode("utf-8")
    chunks = re.findall(r'self\.__next_f\.push\(\[1,"(.*?)"\]\)</script>', html, re.S)
    text = "".join(json.loads('"' + c + '"') for c in chunks)
    key = '"initialProductData":'
    obj, _ = json.JSONDecoder().raw_decode(text, text.find(key) + len(key))
    return obj

out = {}
for cat, slug in CATS:
    items, page = [], 1
    while True:
        d = page_data(f"https://www.specialized.com/za/en/shop/bikes/{slug}?page={page}")
        items += d["results"]
        pg = d["pagination"]
        print(cat, "page", page, len(d["results"]), "of", pg["totalResults"])
        if page >= pg["totalPages"]:
            break
        page += 1
    out[cat] = items
json.dump(out, open(HERE / "catalog_raw.json", "w", encoding="utf-8"), indent=1)
