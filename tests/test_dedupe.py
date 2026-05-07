from french_campsites.dedupe import dedupe_records
from french_campsites.models import CleanRecord


def make_record(
    name: str,
    category: str = "Camping",
    website: str = "",
    phone: str = "",
    lat: float = 48.0,
    lon: float = -2.0,
    source: str = "source:1",
) -> CleanRecord:
    return CleanRecord(
        business_name=name,
        category=category,
        full_address="",
        city="",
        postal_code="",
        latitude=lat,
        longitude=lon,
        website_url=website,
        phone_number=phone,
        source_ids=(source,),
    )


def test_dedupe_merges_records_with_same_website() -> None:
    records, duplicate_count = dedupe_records(
        [
            make_record("Camping du Château", website="https://example.fr", source="osm:1"),
            make_record(
                "Camping du Chateau",
                website="https://example.fr",
                phone="+33200000000",
                source="data:1",
            ),
        ]
    )

    assert duplicate_count == 1
    assert len(records) == 1
    assert set(records[0].source_ids) == {"osm:1", "data:1"}
    assert records[0].business_name == "Camping du Château"
    assert records[0].phone_number == "+33200000000"


def test_dedupe_merges_nearby_fuzzy_accented_names() -> None:
    records, duplicate_count = dedupe_records(
        [
            make_record("Camping du Château", lat=48.0000, lon=-2.0000, source="osm:1"),
            make_record("Camping du Chateau", lat=48.0003, lon=-2.0003, source="data:1"),
        ]
    )

    assert duplicate_count == 1
    assert len(records) == 1


def test_dedupe_merges_dump_station_child_into_nearby_parent() -> None:
    records, duplicate_count = dedupe_records(
        [
            make_record(
                "Camping Bellevue",
                category="Camping",
                lat=48.0,
                lon=-2.0,
                source="osm:camp",
            ),
            make_record(
                "Aire de vidange Camping Bellevue",
                category="Aire",
                lat=48.0002,
                lon=-2.0002,
                source="osm:dump",
            ),
        ]
    )

    assert duplicate_count == 1
    assert len(records) == 1
    assert records[0].category == "Camping"
    assert set(records[0].source_ids) == {"osm:camp", "osm:dump"}
