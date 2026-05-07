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


def test_cli_defaults_to_excel_bom_for_direct_excel_open(tmp_path: Path, monkeypatch) -> None:
    output = tmp_path / "sample.csv"
    seen_excel_bom = None

    def fake_run_pipeline(**kwargs):
        nonlocal seen_excel_bom
        seen_excel_bom = kwargs["excel_bom"]
        kwargs["output_path"].write_text("", encoding="utf-8")
        report_path = kwargs["output_path"].with_name("run_report.json")
        report_path.write_text("{}", encoding="utf-8")
        return report_path

    monkeypatch.setattr("french_campsites.cli.run_pipeline", fake_run_pipeline)

    exit_code = main(["run", "--sample", "--output", str(output)])

    assert exit_code == 0
    assert seen_excel_bom is True


def test_cli_can_disable_excel_bom(tmp_path: Path, monkeypatch) -> None:
    output = tmp_path / "sample.csv"
    seen_excel_bom = None

    def fake_run_pipeline(**kwargs):
        nonlocal seen_excel_bom
        seen_excel_bom = kwargs["excel_bom"]
        kwargs["output_path"].write_text("", encoding="utf-8")
        report_path = kwargs["output_path"].with_name("run_report.json")
        report_path.write_text("{}", encoding="utf-8")
        return report_path

    monkeypatch.setattr("french_campsites.cli.run_pipeline", fake_run_pipeline)

    exit_code = main(["run", "--sample", "--output", str(output), "--no-excel-bom"])

    assert exit_code == 0
    assert seen_excel_bom is False
