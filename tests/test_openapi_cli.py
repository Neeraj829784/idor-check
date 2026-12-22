"""Test the import-openapi CLI command."""

from pathlib import Path

import yaml
from typer.testing import CliRunner

from idor_check.cli import app

FIXTURES = Path(__file__).with_name("fixtures")


def test_import_openapi_writes_cases_section(tmp_path: Path) -> None:
    """The CLI writes a YAML cases section with placeholders for human input."""
    out = tmp_path / "cases.yaml"
    result = CliRunner().invoke(
        app,
        [
            "import-openapi",
            str(FIXTURES / "sample_openapi.yaml"),
            "--out",
            str(out),
        ],
    )

    assert result.exit_code == 0
    assert "Imported 2 candidate path(s)" in result.output
    data = yaml.safe_load(out.read_text())
    assert "cases" in data
    assert len(data["cases"]) == 2
    for case in data["cases"]:
        assert case["resource_id"] == "FILL_IN"
        assert case["owner"] == "FILL_IN"
        assert case["is_public"] is False


def test_import_openapi_missing_file_reports_error() -> None:
    """A missing spec file exits with a readable error and no output file."""
    result = CliRunner().invoke(
        app,
        ["import-openapi", "does_not_exist.yaml", "--out", "out.yaml"],
    )

    assert result.exit_code == 1
    assert "Cannot read" in result.output


def test_import_openapi_bad_spec_reports_error(tmp_path: Path) -> None:
    """An invalid spec exits with a readable error and no output file."""
    spec = tmp_path / "bad.yaml"
    spec.write_text("not valid: [", encoding="utf-8")
    out = tmp_path / "out.yaml"

    result = CliRunner().invoke(
        app,
        ["import-openapi", str(spec), "--out", str(out)],
    )

    assert result.exit_code == 1
    assert out.exists() is False
