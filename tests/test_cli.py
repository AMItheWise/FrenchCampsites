import json
from pathlib import Path

from french_campsites.cli import main


def test_cli_sample_writes_csv_and_report_with_mocked_pipeline(tmp_path: Path, monkeypatch) -> None:
    output = tmp_path / "sample.csv"

    def fake_run_pipeline(**kwargs):
        header = ",".join(
            [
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
        )
        kwargs["output_path"].write_text(f"{header}\n", encoding="utf-8")
        report_path = kwargs["output_path"].with_name("run_report.json")
        report_path.write_text(json.dumps({"total_clean_records": 0}), encoding="utf-8")
        return report_path

    monkeypatch.setattr("french_campsites.cli.run_pipeline", fake_run_pipeline)

    exit_code = main(["run", "--sample", "--output", str(output)])

    assert exit_code == 0
    assert output.exists()
    assert output.with_name("run_report.json").exists()
