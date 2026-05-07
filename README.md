# French Campsites

Python pipeline for collecting French campsite and motorhome stopover records from
OpenStreetMap and French open-data resources, cleaning/deduplicating them, and exporting a
UTF-8 CSV for import.

## Setup

This machine has `python` pointing to Python 2.7, so use the Python launcher and the virtualenv:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e ".[dev,pbf]"
```

## Sample Run

```powershell
.\.venv\Scripts\french-campsites.exe run --sample --output outputs/sample_campsites.csv
```

This performs a small end-to-end run and writes:

- `outputs/sample_campsites.csv`
- `outputs/run_report.json`

## Full Run

```powershell
.\.venv\Scripts\french-campsites.exe run --output outputs/french_campsites.csv --osm-mode auto
```

`--osm-mode auto` uses `data/cache/osm/france-latest.osm.pbf` when present and falls back to
tiled Overpass queries. To use the PBF path, place the Geofabrik metropolitan France extract at:

```text
data/cache/osm/france-latest.osm.pbf
```

CSV output is UTF-8 with BOM by default so Excel opens French accents correctly when the
file is double-clicked. Add `--no-excel-bom` for strict UTF-8 without BOM.
