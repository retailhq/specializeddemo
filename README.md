# Specialized in-store kiosk (portrait touch screen)

Lightweight, offline-friendly bike finder for Specialized Somerset West, powered by RetailHQ.

- `index.html` – the kiosk (open this on the screen)
- `preview.html` – testing aid: shows the kiosk as a 1080x1920 portrait screen on a landscape monitor
- `?store=Name&tag=Text&idle=90` – optional URL settings

Oakley eyewear: build `oakley_images.zip` in Chrome from oakley.com (see `_src/import_oakley.py`), then `python _src/import_oakley.py <zip>`.

Update prices and bikes: in `_src`, run `python fetch_catalog.py`, then `python build_catalog.py`
(and `python fetch_home.py` for the home-page banners), then commit and push.
