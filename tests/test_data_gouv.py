from french_campsites.sources.data_gouv import parse_resource_bytes


def test_parse_csv_resource_with_common_french_headers() -> None:
    payload = (
        "Nom;Adresse;Code postal;Commune;Latitude;Longitude;Téléphone;Site internet\n"
        "Camping du Château;1 Rue du Château;44000;Nantes;47.2184;-1.5536;"
        "02 00 00 00 00;example.fr\n"
    ).encode()

    records = parse_resource_bytes(payload, "csv", "data.gouv:test")

    assert len(records) == 1
    assert records[0].name == "Camping du Château"
    assert records[0].city == "Nantes"
    assert records[0].postal_code == "44000"
    assert records[0].website == "example.fr"


def test_parse_latin1_csv_resource_preserves_accents() -> None:
    payload = (
        "Nom;Adresse;Code postal;Commune;Latitude;Longitude\n"
        "Camping de l'Étang;1 Rue de l'Étang;44000;Nantes;47.2184;-1.5536\n"
    ).encode("cp1252")

    records = parse_resource_bytes(payload, "csv", "data.gouv:latin1")

    assert len(records) == 1
    assert records[0].name == "Camping de l'Étang"


def test_parse_geojson_resource() -> None:
    payload = b"""
    {
      "type": "FeatureCollection",
      "features": [
        {
          "type": "Feature",
          "geometry": {"type": "Point", "coordinates": [-1.5536, 47.2184]},
          "properties": {"nom": "Aire Municipale", "commune": "Nantes", "code_postal": "44000"}
        }
      ]
    }
    """

    records = parse_resource_bytes(payload, "geojson", "data.gouv:geo")

    assert len(records) == 1
    assert records[0].category == "Aire"
    assert records[0].latitude == 47.2184
    assert records[0].longitude == -1.5536
