from __future__ import annotations

import math
import re
import unicodedata
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import replace

from rapidfuzz import fuzz

from french_campsites.models import Category, CleanRecord

EARTH_RADIUS_M = 6_371_000.0
NAME_RADIUS_M = 120.0
DUMP_STATION_RADIUS_M = 160.0
COORD_BUCKET_DEGREES = 0.002


class UnionFind:
    def __init__(self, size: int) -> None:
        self.parent = list(range(size))

    def find(self, item: int) -> int:
        parent = self.parent[item]
        if parent != item:
            self.parent[item] = self.find(parent)
        return self.parent[item]

    def union(self, left: int, right: int) -> None:
        root_left = self.find(left)
        root_right = self.find(right)
        if root_left != root_right:
            self.parent[root_right] = root_left


def dedupe_records(records: Iterable[CleanRecord]) -> tuple[list[CleanRecord], int]:
    record_list = list(records)
    union_find = UnionFind(len(record_list))
    _union_by_exact_key(record_list, union_find)
    _union_by_nearby_name(record_list, union_find)

    groups: dict[int, list[CleanRecord]] = defaultdict(list)
    for index, record in enumerate(record_list):
        groups[union_find.find(index)].append(record)

    merged = [_merge_group(group) for group in groups.values()]
    merged.sort(
        key=lambda item: (
            item.category,
            item.business_name.casefold(),
            item.latitude,
            item.longitude,
        )
    )
    duplicate_count = len(record_list) - len(merged)
    return merged, duplicate_count


def _union_by_exact_key(records: list[CleanRecord], union_find: UnionFind) -> None:
    seen: dict[tuple[str, str], int] = {}
    for index, record in enumerate(records):
        keys = []
        if record.website_url:
            keys.append(("website", record.website_url))
        if record.phone_number:
            keys.append(("phone", record.phone_number))
        for source_id in record.source_ids:
            keys.append(("source_id", source_id))
        for key in keys:
            previous = seen.get(key)
            if previous is None:
                seen[key] = index
            else:
                union_find.union(previous, index)


def _union_by_nearby_name(records: list[CleanRecord], union_find: UnionFind) -> None:
    buckets: dict[tuple[int, int], list[int]] = defaultdict(list)
    for index, record in enumerate(records):
        lat_bucket = math.floor(record.latitude / COORD_BUCKET_DEGREES)
        lon_bucket = math.floor(record.longitude / COORD_BUCKET_DEGREES)
        for d_lat in (-1, 0, 1):
            for d_lon in (-1, 0, 1):
                for previous_index in buckets[(lat_bucket + d_lat, lon_bucket + d_lon)]:
                    if _records_match_by_proximity(records[previous_index], record):
                        union_find.union(previous_index, index)
        buckets[(lat_bucket, lon_bucket)].append(index)


def _records_match_by_proximity(left: CleanRecord, right: CleanRecord) -> bool:
    distance = haversine_m(left.latitude, left.longitude, right.latitude, right.longitude)
    if _is_dump_station_child(left, right) and distance <= DUMP_STATION_RADIUS_M:
        return True
    if distance > NAME_RADIUS_M:
        return False
    left_name = normalize_for_match(left.business_name)
    right_name = normalize_for_match(right.business_name)
    if not left_name or not right_name:
        return False
    return fuzz.token_set_ratio(left_name, right_name) >= 90


def _is_dump_station_child(left: CleanRecord, right: CleanRecord) -> bool:
    if left.category == right.category:
        return False
    if left.is_dump_station or right.is_dump_station:
        return True
    left_name = normalize_for_match(left.business_name)
    right_name = normalize_for_match(right.business_name)
    return (
        "vidange" in left_name
        or "vidange" in right_name
        or "dump" in left_name
        or "dump" in right_name
    )


def _merge_group(group: list[CleanRecord]) -> CleanRecord:
    best = max(group, key=_quality_score)
    business_name = _pick_text(group, "business_name", default=best.business_name)
    category = _pick_category(group)
    full_address = _pick_text(group, "full_address", default=best.full_address)
    city = _pick_text(group, "city", default=best.city)
    postal_code = _pick_text(group, "postal_code", default=best.postal_code)
    website_url = _pick_text(group, "website_url", default=best.website_url)
    phone_number = _pick_text(group, "phone_number", default=best.phone_number)
    source_ids = tuple(sorted({source_id for record in group for source_id in record.source_ids}))
    return replace(
        best,
        business_name=business_name,
        category=category,
        full_address=full_address,
        city=city,
        postal_code=postal_code,
        website_url=website_url,
        phone_number=phone_number,
        source_ids=source_ids,
        is_dump_station=all(record.is_dump_station for record in group),
    )


def _pick_text(group: list[CleanRecord], field_name: str, *, default: str) -> str:
    values = [str(getattr(record, field_name)) for record in group if getattr(record, field_name)]
    if not values:
        return default
    return max(values, key=lambda value: (bool(_contains_accent(value)), len(value)))


def _contains_accent(value: str) -> bool:
    return any(unicodedata.category(char) == "Mn" for char in unicodedata.normalize("NFD", value))


def _pick_category(group: list[CleanRecord]) -> Category:
    if any(record.category == "Camping" for record in group):
        return "Camping"
    return "Aire"


def _quality_score(record: CleanRecord) -> tuple[int, int]:
    populated_fields = sum(
        bool(value)
        for value in [
            record.business_name,
            record.full_address,
            record.city,
            record.postal_code,
            record.website_url,
            record.phone_number,
        ]
    )
    return populated_fields, len(record.business_name)


def normalize_for_match(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value)
    ascii_text = "".join(char for char in decomposed if not unicodedata.combining(char))
    ascii_text = ascii_text.casefold()
    return re.sub(r"[^a-z0-9]+", " ", ascii_text).strip()


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.atan2(math.sqrt(a), math.sqrt(1 - a))
