"""Tests for the offline parts of the accident downloader."""

import pytest

from download_data import parse_years, select_resource

PACKAGE = {
    "resources": [
        {"format": "XLSX", "description": "Accidentes de tráfico 2019", "url": "https://example.org/2019.xlsx"},
        {"format": "CSV", "description": "Accidentes de tráfico 2019", "url": "https://example.org/2019.csv"},
        {"format": "CSV", "description": "Accidentes de tráfico 2020", "url": "https://example.org/2020.csv"},
        {"format": "PDF", "description": "Estructura del fichero", "url": "https://example.org/doc.pdf"},
    ]
}


def test_select_resource_picks_the_csv_of_the_year():
    assert select_resource(PACKAGE, 2019)["url"] == "https://example.org/2019.csv"


def test_select_resource_fails_when_the_year_is_not_published():
    with pytest.raises(LookupError, match="2021"):
        select_resource(PACKAGE, 2021)


def test_parse_years_expands_an_inclusive_range():
    assert parse_years("2019-2026") == [2019, 2020, 2021, 2022, 2023, 2024, 2025, 2026]
    assert parse_years("2020") == [2020]
