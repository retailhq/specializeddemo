"""Download the home-page banners (category tiles + hero) from specialized.com/za/en into ../home/."""
import re, json, urllib.request, pathlib
HERE = pathlib.Path(__file__).parent
OUT = HERE.parent / "home"; OUT.mkdir(exist_ok=True)
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131 Safari/537.36"

def flight(url):
    html = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=60).read().decode("utf-8")
    chunks = re.findall(r'self\.__next_f\.push\(\[1,"(.*?)"\]\)</script>', html, re.S)
    return "".join(json.loads('"' + c + '"') for c in chunks)

def card(t, header):
    i = t.find(f'"header":"{header}"')
    if i < 0:
        i = t.find(f'"headline":"{header}"')
    seg = t[i:i + 2000]
    return re.search(r'"url":"(https://[^"]+/images/[^"?]+)', seg).group(1)

bikes = flight("https://www.specialized.com/za/en/shop/bikes")
home = flight("https://www.specialized.com/za/en")
jobs = {"road": card(bikes, "Road"), "gravel": card(bikes, "Gravel"), "mountain": card(bikes, "Mountain"),
        "ebike": card(bikes, "Electric"), "kids": card(bikes, "Kids"),
        "hero": card(home, "One Bike to Rule Them All")}
for name, url in jobs.items():
    w = 1600 if name != "hero" else 2400
    data = urllib.request.urlopen(urllib.request.Request(url + f"?w={w}&q=80&fm=webp", headers={"User-Agent": UA}), timeout=60).read()
    (OUT / f"{name}_hd.webp").write_bytes(data)
    print(name, len(data) // 1024, "KB", url[-70:])
