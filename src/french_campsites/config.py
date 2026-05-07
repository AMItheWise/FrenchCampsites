from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from french_campsites.sources.osm import BoundingBox


def load_config(config_path: Path) -> dict[str, Any]:
    with config_path.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    if not isinstance(data, dict):
        raise ValueError(f"Invalid config file: {config_path}")
    return data


def bbox_from_config(data: dict[str, Any]) -> BoundingBox:
    return BoundingBox(
        south=float(data["south"]),
        west=float(data["west"]),
        north=float(data["north"]),
        east=float(data["east"]),
    )
