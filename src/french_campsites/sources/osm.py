from __future__ import annotations

import itertools
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import requests

from french_campsites.models import Category, RawRecord


@dataclass(frozen=True)
class BoundingBox:
    south: float
    west: float
    north: float
    east: float

    def to_overpass(self) -> str:
        return f"{self.south},{self.west},{self.north},{self.east}"


def map_osm_element(
    *,
    element_type: str,
    element_id: int,
    tags: Mapping[str, Any],
    latitude: float | None,
    longitude: float | None,
) -> RawRecord | None:
    category = _category_from_tags(tags)
    if category is None:
        return None
    is_dump_station = tags.get("amenity") == "sanitary_dump_station"
    source_id = f"osm:{element_type}:{element_id}"
    return RawRecord(
        source="osm",
        source_id=source_id,
        category=category,
        name=_first_tag(tags, "name", "official_name", "operator", "brand"),
        latitude=latitude,
        longitude=longitude,
        street_number=_first_tag(tags, "addr:housenumber"),
        street=_first_tag(tags, "addr:street", "addr:place"),
        city=_first_tag(tags, "addr:city", "addr:municipality"),
        postal_code=_first_tag(tags, "addr:postcode"),
        website=_first_tag(tags, "website", "contact:website", "url"),
        phone=_first_tag(tags, "phone", "contact:phone"),
        is_dump_station=is_dump_station,
        raw=dict(tags),
    )


def build_overpass_query(bbox: BoundingBox) -> str:
    bbox_text = bbox.to_overpass()
    return f"""
[out:json][timeout:180];
(
  nwr["tourism"="camp_site"]({bbox_text});
  nwr["tourism"="caravan_site"]({bbox_text});
  nwr["amenity"="sanitary_dump_station"]({bbox_text});
);
out center tags;
""".strip()


def fetch_overpass_records(
    *,
    overpass_url: str,
    bbox: BoundingBox,
    session: requests.Session | None = None,
    timeout_seconds: int = 240,
) -> list[RawRecord]:
    client = session or requests.Session()
    response = client.post(
        overpass_url,
        data={"data": build_overpass_query(bbox)},
        timeout=timeout_seconds,
        headers={"User-Agent": "french-campsites/0.1"},
    )
    response.raise_for_status()
    payload = response.json()
    return parse_overpass_payload(payload)


def parse_overpass_payload(payload: Mapping[str, Any]) -> list[RawRecord]:
    records: list[RawRecord] = []
    for element in payload.get("elements", []):
        if not isinstance(element, dict):
            continue
        tags = element.get("tags") or {}
        if not isinstance(tags, dict):
            continue
        lat, lon = _coordinates_from_overpass_element(element)
        element_id = element.get("id")
        element_type = element.get("type")
        if not isinstance(element_id, int) or not isinstance(element_type, str):
            continue
        record = map_osm_element(
            element_type=element_type,
            element_id=element_id,
            tags=tags,
            latitude=lat,
            longitude=lon,
        )
        if record is not None:
            records.append(record)
    return records


def tiled_bboxes(full_bbox: BoundingBox, tile_size_degrees: float) -> Iterable[BoundingBox]:
    lat_steps = _steps(full_bbox.south, full_bbox.north, tile_size_degrees)
    lon_steps = _steps(full_bbox.west, full_bbox.east, tile_size_degrees)
    for (south, north), (west, east) in itertools.product(lat_steps, lon_steps):
        yield BoundingBox(south=south, west=west, north=north, east=east)


def parse_pbf_records(pbf_path: Path) -> list[RawRecord]:
    try:
        import osmium
    except ImportError as exc:
        raise RuntimeError(
            "PBF parsing requires the optional osmium dependency. Install with .[pbf]."
        ) from exc

    class CampsiteHandler(osmium.SimpleHandler):
        def __init__(self) -> None:
            super().__init__()
            self.records: list[RawRecord] = []

        def node(self, node: Any) -> None:
            tags = dict(node.tags)
            record = map_osm_element(
                element_type="node",
                element_id=int(node.id),
                tags=tags,
                latitude=float(node.location.lat) if node.location.valid() else None,
                longitude=float(node.location.lon) if node.location.valid() else None,
            )
            if record is not None:
                self.records.append(record)

        def way(self, way: Any) -> None:
            tags = dict(way.tags)
            coords = [
                (float(node.location.lat), float(node.location.lon))
                for node in way.nodes
                if node.location.valid()
            ]
            lat = sum(item[0] for item in coords) / len(coords) if coords else None
            lon = sum(item[1] for item in coords) / len(coords) if coords else None
            record = map_osm_element(
                element_type="way",
                element_id=int(way.id),
                tags=tags,
                latitude=lat,
                longitude=lon,
            )
            if record is not None:
                self.records.append(record)

    handler = CampsiteHandler()
    handler.apply_file(str(pbf_path), locations=True)
    return handler.records


def _category_from_tags(tags: Mapping[str, Any]) -> Category | None:
    tourism = tags.get("tourism")
    amenity = tags.get("amenity")
    if tourism == "camp_pitch":
        return None
    if tourism == "camp_site":
        return "Camping"
    if tourism == "caravan_site" or amenity == "sanitary_dump_station":
        return "Aire"
    return None


def _first_tag(tags: Mapping[str, Any], *names: str) -> str:
    for name in names:
        value = tags.get(name)
        if value:
            return str(value)
    return ""


def _coordinates_from_overpass_element(
    element: Mapping[str, Any],
) -> tuple[float | None, float | None]:
    lat = element.get("lat")
    lon = element.get("lon")
    if isinstance(lat, int | float) and isinstance(lon, int | float):
        return float(lat), float(lon)
    center = element.get("center")
    if isinstance(center, dict):
        center_lat = center.get("lat")
        center_lon = center.get("lon")
        if isinstance(center_lat, int | float) and isinstance(center_lon, int | float):
            return float(center_lat), float(center_lon)
    return None, None


def _steps(start: float, end: float, step: float) -> list[tuple[float, float]]:
    values: list[tuple[float, float]] = []
    current = start
    while current < end:
        next_value = min(current + step, end)
        values.append((current, next_value))
        current = next_value
    return values
