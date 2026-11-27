# Specialized in-store kiosk (portrait touch screen)

Lightweight, offline-friendly bike finder for Specialized Somerset West, powered by RetailHQ.

- `index.html` – the kiosk (open this on the screen)
- `preview.html` – testing aid: shows the kiosk as a 1080x1920 portrait screen on a landscape monitor
- `?store=Name&tag=Text&idle=90` – optional URL settings

Update prices and bikes: in `_src`, run `python fetch_catalog.py`, then `python build_catalog.py`
(and `python fetch_home.py` for the home-page banners), then commit and push.
