from __future__ import annotations

import csv
import io
import json
import re
import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

import openpyxl
import requests

from french_campsites.models import Category, RawRecord


@dataclass(frozen=True)
class DataGouvResource:
    dataset_title: str
    resource_id: str
    title: str
    url: str
    format: str


FIELD_ALIASES: dict[str, tuple[str, ...]] = {
    "name": ("nom", "name", "raison_sociale", "enseigne", "libelle", "titre", "etablissement"),
    "address": ("adresse", "address", "adresse_complete", "adresse1", "adresse_postale"),
    "street": ("rue", "street", "voie", "nom_voie", "adresse_voie"),
    "street_number": ("numero", "num", "housenumber", "numero_voie", "addr:housenumber"),
    "city": ("commune", "ville", "city", "localite", "nom_commune"),
    "postal_code": ("code_postal", "cp", "postal_code", "postcode", "codepostal"),
    "latitude": ("latitude", "lat", "y", "geo_lat"),
    "longitude": ("longitude", "lon", "lng", "x", "geo_lon"),
    "website": ("site_internet", "site internet", "website", "url", "web", "site_web"),
    "phone": ("telephone", "phone", "tel", "portable"),
    "category": ("categorie", "category", "type", "classement", "type_equipement"),
}


def discover_resources(
    *,
    api_url: str,
    search_terms: Iterable[str],
    supported_formats: set[str],
    max_datasets_per_term: int,
    sample_max_resources: int | None,
    session: requests.Session | None = None,
) -> tuple[list[DataGouvResource], list[dict[str, str]]]:
    client = session or requests.Session()
    resources: list[DataGouvResource] = []
    skipped: list[dict[str, str]] = []
    for term in search_terms:
        params: list[tuple[str, str | int]] = [
            ("q", term),
            ("page_size", max_datasets_per_term),
        ]
        response = client.get(
            api_url,
            params=params,
            timeout=30,
            headers={"User-Agent": "french-campsites/0.1"},
        )
        response.raise_for_status()
        for dataset in response.json().get("data", []):
            dataset_title = str(dataset.get("title") or "")
            for resource in dataset.get("resources", []):
                resource_format = str(resource.get("format") or "").lower()
                resource_id = str(resource.get("id") or resource.get("url") or "")
                title = str(resource.get("title") or "")
                url = str(resource.get("latest") or resource.get("url") or "")
                if resource_format == "json" and "geojson" in title.casefold():
                    resource_format = "geojson"
                if resource_format not in supported_formats or not url:
                    skipped.append(
                        {
                            "source": "data.gouv.fr",
                            "resource": resource_id or title,
                            "reason": f"unsupported format: {resource_format or 'unknown'}",
                        }
                    )
                    continue
                resources.append(
                    DataGouvResource(
                        dataset_title=dataset_title,
                        resource_id=resource_id,
                        title=title,
                        url=url,
                        format=resource_format,
                    )
                )
                if sample_max_resources is not None and len(resources) >= sample_max_resources:
                    return resources, skipped
    return resources, skipped


def fetch_resource_bytes(
    resource: DataGouvResource, session: requests.Session | None = None
) -> bytes:
    client = session or requests.Session()
    response = client.get(
        resource.url,
        timeout=90,
        headers={"User-Agent": "french-campsites/0.1"},
    )
    response.raise_for_status()
    return response.content


def parse_resource_bytes(
    payload: bytes, resource_format: str, source_prefix: str
) -> list[RawRecord]:
    normalized_format = resource_format.lower()
    if normalized_format == "csv":
        return _parse_csv(payload, source_prefix)
    if normalized_format in {"json", "geojson"}:
        return _parse_json(payload, source_prefix, is_geojson=normalized_format == "geojson")
    if normalized_format == "xlsx":
        return _parse_xlsx(payload, source_prefix)
    return []


def _parse_csv(payload: bytes, source_prefix: str) -> list[RawRecord]:
    text = _decode_text_payload(payload)
    sample = text[:2048]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
        dialect.delimiter = ";"
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    return _records_from_rows(reader, source_prefix)


def _decode_text_payload(payload: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return payload.decode(encoding)
        except UnicodeDecodeError:
            continue
    return payload.decode("utf-8", errors="replace")


def _parse_xlsx(payload: bytes, source_prefix: str) -> list[RawRecord]:
    workbook = openpyxl.load_workbook(io.BytesIO(payload), read_only=True, data_only=True)
    sheet = workbook.active
    if sheet is None:
        return []
    rows = list(sheet.iter_rows(values_only=True))
    if not rows:
        return []
    headers = [str(value or "") for value in rows[0]]
    dict_rows = [dict(zip(headers, row, strict=False)) for row in rows[1:]]
    return _records_from_rows(dict_rows, source_prefix)


def _parse_json(payload: bytes, source_prefix: str, *, is_geojson: bool) -> list[RawRecord]:
    data = json.loads(payload.decode("utf-8-sig"))
    if is_geojson or (isinstance(data, dict) and data.get("type") == "FeatureCollection"):
        features = data.get("features", []) if isinstance(data, dict) else []
        rows: list[dict[str, Any]] = []
        for feature in features:
            if not isinstance(feature, dict):
                continue
            properties = feature.get("properties") or {}
            if not isinstance(properties, dict):
                properties = {}
            row = dict(properties)
            geometry = feature.get("geometry") or {}
            if isinstance(geometry, dict) and geometry.get("type") == "Point":
                coords = geometry.get("coordinates")
                if isinstance(coords, list | tuple) and len(coords) >= 2:
                    row["longitude"] = coords[0]
                    row["latitude"] = coords[1]
            rows.append(row)
        return _records_from_rows(rows, source_prefix)
    if isinstance(data, list):
        return _records_from_rows([row for row in data if isinstance(row, dict)], source_prefix)
    if isinstance(data, dict):
        for key in ("data", "records", "results"):
            candidate_rows = data.get(key)
            if isinstance(candidate_rows, list):
                return _records_from_rows(
                    [row for row in candidate_rows if isinstance(row, dict)], source_prefix
                )
    return []


def _records_from_rows(rows: Iterable[Mapping[str, Any]], source_prefix: str) -> list[RawRecord]:
    records: list[RawRecord] = []
    for index, row in enumerate(rows, start=1):
        normalized = {_normalize_header(key): value for key, value in row.items()}
        name = _pick(normalized, "name")
        category = _infer_category(_pick(normalized, "category"), name, source_prefix)
        latitude, longitude = _pick_coordinates(normalized)
        record = RawRecord(
            source="data.gouv.fr",
            source_id=f"{source_prefix}:{index}",
            category=category,
            name=name,
            latitude=latitude,
            longitude=longitude,
            full_address=_pick(normalized, "address"),
            street_number=_pick(normalized, "street_number"),
            street=_pick(normalized, "street"),
            city=_pick(normalized, "city"),
            postal_code=_pick(normalized, "postal_code"),
            website=_pick(normalized, "website"),
            phone=_pick(normalized, "phone"),
            is_dump_station="vidange" in _matchable(name),
            raw=dict(row),
        )
        if record.name or (record.latitude is not None and record.longitude is not None):
            records.append(record)
    return records


def _normalize_header(header: object) -> str:
    text = str(header or "").strip().casefold()
    text = unicodedata.normalize("NFKD", text)
    text = "".join(char for char in text if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9]+", "_", text).strip("_")


def _pick(row: Mapping[str, Any], field: str) -> str:
    for alias in FIELD_ALIASES[field]:
        value = row.get(_normalize_header(alias))
        if value not in (None, ""):
            return str(value).strip()
    return ""


def _pick_coordinates(row: Mapping[str, Any]) -> tuple[float | None, float | None]:
    latitude = _to_float(_pick(row, "latitude"))
    longitude = _to_float(_pick(row, "longitude"))
    if latitude is not None and longitude is not None:
        return latitude, longitude
    for key in ("geo_point_2d", "coordonnees", "coordinates", "geolocalisation"):
        value = row.get(_normalize_header(key))
        parsed = _parse_coordinate_pair(value)
        if parsed is not None:
            return parsed
    return None, None


def _parse_coordinate_pair(value: Any) -> tuple[float, float] | None:
    if isinstance(value, dict):
        lat = _to_float(value.get("lat") or value.get("latitude"))
        lon = _to_float(value.get("lon") or value.get("lng") or value.get("longitude"))
        if lat is not None and lon is not None:
            return lat, lon
    if isinstance(value, list | tuple) and len(value) >= 2:
        first = _to_float(value[0])
        second = _to_float(value[1])
        if first is not None and second is not None:
            return first, second
    if isinstance(value, str):
        pieces = [piece.strip() for piece in re.split(r"[,;]", value) if piece.strip()]
        if len(pieces) >= 2:
            first = _to_float(pieces[0])
            second = _to_float(pieces[1])
            if first is not None and second is not None:
                return first, second
    return None


def _to_float(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(str(value).replace(",", "."))
    except ValueError:
        return None


def _infer_category(raw_category: str, name: str, source_prefix: str) -> Category:
    text = _matchable(" ".join([raw_category, name, source_prefix]))
    if "aire" in text or "camping car" in text or "campingcar" in text:
        return "Aire"
    return "Camping"


def _matchable(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", value.casefold()).strip()
