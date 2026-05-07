from __future__ import annotations

import json
from collections import Counter
from dataclasses import replace
from pathlib import Path
from typing import Any, Literal

import requests

from french_campsites.cleaning import clean_raw_record
from french_campsites.config import bbox_from_config, load_config
from french_campsites.dedupe import dedupe_records
from french_campsites.geocoding import ReverseGeocoder
from french_campsites.models import CleanRecord, RawRecord
from french_campsites.output import write_csv
from french_campsites.sources.data_gouv import (
    discover_resources,
    fetch_resource_bytes,
    parse_resource_bytes,
)
from french_campsites.sources.osm import fetch_overpass_records, parse_pbf_records, tiled_bboxes

OsmMode = Literal["auto", "pbf", "overpass"]


def run_pipeline(
    *,
    sample: bool,
    output_path: Path,
    cache_dir: Path,
    osm_mode: OsmMode,
    excel_bom: bool,
    config_path: Path,
    session: requests.Session | None = None,
) -> Path:
    config = load_config(config_path)
    client = session or requests.Session()
    raw_records: list[RawRecord] = []
    skipped_resources: list[dict[str, str]] = []
    notes: list[str] = []

    osm_records, osm_notes = _collect_osm_records(
        config=config,
        cache_dir=cache_dir,
        osm_mode=osm_mode,
        sample=sample,
        session=client,
    )
    raw_records.extend(osm_records)
    notes.extend(osm_notes)

    data_gouv_records, data_gouv_skipped = _collect_data_gouv_records(
        config=config,
        sample=sample,
        session=client,
    )
    raw_records.extend(data_gouv_records)
    skipped_resources.extend(data_gouv_skipped)

    geocoder = _build_geocoder(config, cache_dir, client)
    clean_records = _clean_records(raw_records, geocoder)
    deduped_records, duplicate_count = dedupe_records(clean_records)
    write_csv(deduped_records, output_path, excel_bom=excel_bom)

    if len(deduped_records) < 50_000:
        notes.append(
            "Accuracy-first mode produced fewer than 50,000 unique facility-level records; "
            "rows were not inflated with pitches or duplicate amenities."
        )

    report = _build_report(
        raw_records=raw_records,
        clean_records=clean_records,
        deduped_records=deduped_records,
        duplicate_count=duplicate_count,
        skipped_resources=skipped_resources,
        notes=notes,
        output_path=output_path,
    )
    report_path = output_path.with_name("run_report.json")
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8"
    )
    return report_path


def _collect_osm_records(
    *,
    config: dict[str, Any],
    cache_dir: Path,
    osm_mode: OsmMode,
    sample: bool,
    session: requests.Session,
) -> tuple[list[RawRecord], list[str]]:
    osm_config = config["osm"]
    notes: list[str] = []
    if sample:
        bbox = bbox_from_config(osm_config["sample_bbox"])
        return (
            fetch_overpass_records(
                overpass_url=str(osm_config["overpass_url"]),
                bbox=bbox,
                session=session,
            ),
            notes,
        )

    pbf_path = cache_dir / "osm" / "france-latest.osm.pbf"
    if osm_mode in {"auto", "pbf"} and pbf_path.exists():
        return parse_pbf_records(pbf_path), notes
    if osm_mode == "pbf":
        raise FileNotFoundError(
            f"PBF mode requires {pbf_path}. Download {osm_config['geofabrik_pbf_url']} first."
        )
    if osm_mode == "auto":
        notes.append(
            f"Cached PBF not found at {pbf_path}; using tiled Overpass fallback. "
            f"Download {osm_config['geofabrik_pbf_url']} for repeatable full runs."
        )

    records: list[RawRecord] = []
    full_bbox = bbox_from_config(osm_config["full_bbox"])
    tile_size = float(osm_config["tile_size_degrees"])
    for bbox in tiled_bboxes(full_bbox, tile_size):
        records.extend(
            fetch_overpass_records(
                overpass_url=str(osm_config["overpass_url"]),
                bbox=bbox,
                session=session,
            )
        )
    return records, notes


def _collect_data_gouv_records(
    *,
    config: dict[str, Any],
    sample: bool,
    session: requests.Session,
) -> tuple[list[RawRecord], list[dict[str, str]]]:
    data_config = config["data_gouv"]
    max_datasets = int(
        data_config["sample_max_datasets_per_term" if sample else "full_max_datasets_per_term"]
    )
    sample_max_resources = int(data_config["sample_max_resources"]) if sample else None
    resources, skipped = discover_resources(
        api_url=str(data_config["api_url"]),
        search_terms=[str(term) for term in data_config["search_terms"]],
        supported_formats={str(fmt).lower() for fmt in data_config["supported_formats"]},
        max_datasets_per_term=max_datasets,
        sample_max_resources=sample_max_resources,
        session=session,
    )
    records: list[RawRecord] = []
    for resource in resources:
        try:
            payload = fetch_resource_bytes(resource, session=session)
            records.extend(
                parse_resource_bytes(
                    payload,
                    resource.format,
                    f"data.gouv:{resource.resource_id or resource.title}",
                )
            )
        except (requests.RequestException, UnicodeDecodeError, ValueError) as exc:
            skipped.append(
                {
                    "source": "data.gouv.fr",
                    "resource": resource.resource_id or resource.title,
                    "reason": f"download/parse failed: {exc}",
                }
            )
    return records, skipped


def _build_geocoder(
    config: dict[str, Any], cache_dir: Path, session: requests.Session
) -> ReverseGeocoder:
    geocoding_config = config["geocoding"]
    return ReverseGeocoder(
        reverse_url=str(geocoding_config["reverse_url"]),
        cache_path=cache_dir / "geocoding" / "reverse_cache.json",
        enabled=bool(geocoding_config.get("enabled", True)),
        timeout_seconds=int(geocoding_config.get("timeout_seconds", 20)),
        session=session,
    )


def _clean_records(raw_records: list[RawRecord], geocoder: ReverseGeocoder) -> list[CleanRecord]:
    clean_records: list[CleanRecord] = []
    for raw_record in raw_records:
        enriched = raw_record
        if (
            raw_record.latitude is not None
            and raw_record.longitude is not None
            and (not raw_record.city or not raw_record.postal_code or not raw_record.full_address)
        ):
            geocoded = geocoder.lookup(raw_record.latitude, raw_record.longitude)
            enriched = replace(
                raw_record,
                full_address=raw_record.full_address or geocoded.get("full_address", ""),
                city=raw_record.city or geocoded.get("city", ""),
                postal_code=raw_record.postal_code or geocoded.get("postal_code", ""),
            )
        clean_record = clean_raw_record(enriched)
        if clean_record is not None:
            clean_records.append(clean_record)
    return clean_records


def _build_report(
    *,
    raw_records: list[RawRecord],
    clean_records: list[CleanRecord],
    deduped_records: list[CleanRecord],
    duplicate_count: int,
    skipped_resources: list[dict[str, str]],
    notes: list[str],
    output_path: Path,
) -> dict[str, Any]:
    source_counts = Counter(record.source for record in raw_records)
    category_counts = Counter(record.category for record in deduped_records)
    missing_field_counts = {
        "Business Name": sum(not record.business_name for record in deduped_records),
        "Full Address": sum(not record.full_address for record in deduped_records),
        "City": sum(not record.city for record in deduped_records),
        "Postal Code": sum(not record.postal_code for record in deduped_records),
        "Website URL": sum(not record.website_url for record in deduped_records),
        "Phone Number": sum(not record.phone_number for record in deduped_records),
    }
    return {
        "output_csv": str(output_path),
        "raw_records": len(raw_records),
        "clean_records_before_dedupe": len(clean_records),
        "total_clean_records": len(deduped_records),
        "duplicate_records_removed": duplicate_count,
        "source_counts": dict(source_counts),
        "category_counts": dict(category_counts),
        "missing_field_counts": missing_field_counts,
        "skipped_resources": skipped_resources,
        "notes": notes,
    }
