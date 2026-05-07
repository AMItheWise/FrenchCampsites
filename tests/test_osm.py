from french_campsites.sources.osm import map_osm_element


def test_map_osm_camp_site_to_raw_record() -> None:
    record = map_osm_element(
        element_type="way",
        element_id=123,
        tags={
            "tourism": "camp_site",
            "name": "Camping Les Pins",
            "addr:city": "Pornic",
            "addr:postcode": "44210",
            "phone": "02 40 00 00 00",
        },
        latitude=47.12,
        longitude=-2.1,
    )

    assert record is not None
    assert record.source_id == "osm:way:123"
    assert record.category == "Camping"
    assert record.name == "Camping Les Pins"


def test_map_osm_caravan_site_to_aire_record() -> None:
    record = map_osm_element(
        element_type="node",
        element_id=456,
        tags={"tourism": "caravan_site", "name": "Aire Municipale"},
        latitude=48.1,
        longitude=-1.7,
    )

    assert record is not None
    assert record.category == "Aire"


def test_map_osm_ignores_camp_pitch_as_independent_record() -> None:
    record = map_osm_element(
        element_type="node",
        element_id=789,
        tags={"tourism": "camp_pitch", "name": "Pitch 12"},
        latitude=48.1,
        longitude=-1.7,
    )

    assert record is None
