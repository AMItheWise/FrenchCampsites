import csv
from pathlib import Path

from french_campsites.models import FINAL_COLUMNS, CleanRecord
from french_campsites.output import write_csv


def test_final_columns_match_requested_deliverable() -> None:
    assert FINAL_COLUMNS == [
        "Business Name",
        "Category",
        "Full Address",
        "City",
        "Postal Code",
        "Latitude",
        "Longitude",
        "Website URL",
        "Phone Number",
    ]


def test_write_csv_uses_requested_column_order_and_utf8(tmp_path: Path) -> None:
    output = tmp_path / "records.csv"
    record = CleanRecord(
        business_name="Camping du Château",
        category="Camping",
        full_address="1 Rue du Château",
        city="Nantes",
        postal_code="44000",
        latitude=47.2184,
        longitude=-1.5536,
        website_url="https://example.fr",
        phone_number="+33200000000",
        source_ids=("osm:way:1",),
    )

    write_csv([record], output, excel_bom=False)

    with output.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))

    assert rows[0]["Business Name"] == "Camping du Château"
    assert list(rows[0].keys()) == FINAL_COLUMNS
