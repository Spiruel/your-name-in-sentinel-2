# Your Name in Sentinel-2

Type any name or word and see it spelled out in real Earth features captured by ESA's Copernicus Sentinel-2 satellites at 10 m resolution.

![SENTINEL2 animated tile banner](./assets/sentinel2_popup.gif)

Inspired by NASA and USGS's [Your Name in Landsat](https://science.nasa.gov/specials/your-name-in-landsat/).

## Features

- All 26 letters (A–Z) and digits (0–9) framed in vertical 5:12 strips from verified Sentinel-2 L2A scenes.
- Hover or click any letter to inspect the location name (linked to Copernicus Browser at the exact date and coordinates) and coordinates (linked to Google Maps).
- PNG export and shareable URLs with QR code (`?img1=...&img2=...`), plus `?mode=kiosk`, `?mode=embed`, and `?mode=hyperwall` display modes.

## Tile Locations

Most tiles were discovered by POSTing JSON directly to SkyCLIP's search endpoint (https://research.cloudferro.com/similarity-search-demo/api/search):

```
{
  "query": "highway ramp or road loop shaped like number 9 or 6",
  "top_k": 8,                                                                                                                                                                
  "aoi": null                                                                                                                                                                
}
```

![World map of Sentinel-2 letter and number tile locations](./assets/world_map.png)

## Regenerating Letter Tiles

Tiles in `images/` are fetched from the Microsoft Planetary Computer STAC archive (`sentinel-2-l2a`) with no API credentials required:

```bash
uv sync --python 3.12
uv run --python 3.12 python scripts/download_tiles.py --write-config
```

To fetch a single letter or build a visual contact sheet:

```bash
uv run --python 3.12 python scripts/download_tiles.py --letter s
uv run --python 3.12 python scripts/download_tiles.py --skip-existing --contact-sheet /tmp/contact_sheet.png
```

## Credits

- Satellite imagery: Copernicus Sentinel-2 data processed by ESA, accessed via [Microsoft Planetary Computer](https://planetarycomputer.microsoft.com/).
- Inspired by [Your Name in Landsat](https://science.nasa.gov/specials/your-name-in-landsat/) (NASA / USGS).
