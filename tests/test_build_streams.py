"""Tests for the ARFF streams and their index files."""

import pandas as pd
import pytest

from build_streams import build_streams, read_arff_header, write_arff


def make_accidents() -> pd.DataFrame:
    """Four accidents out of time order; the last one in time has no coordinates and a new weather value."""
    return pd.DataFrame({
        "accident_id": ["2020S000004", "2020S000001", "2020S000002", "2020S000003"],
        "timestamp": pd.to_datetime(["2020-03-04 10:00", "2020-03-01 10:00", "2020-03-02 10:00", "2020-03-03 10:00"]),
        "hour_band": ["morning_7_14"] * 4,
        "weekday": ["wed", "sun", "mon", "tue"],
        "month": ["mar"] * 4,
        "district": ["centro", "retiro", "usera", "latina"],
        "accident_type": ["fall", "rear_end", "side_collision", "pedestrian_hit"],
        "weather": ["fog", "clear", "rain", "cloudy"],
        "n_persons": [1, 2, 3, 2],
        "involves_pedestrian": [False, False, False, True],
        "involves_bicycle": [False, True, False, False],
        "involves_motorcycle": [True, False, False, False],
        "involves_moped": [False] * 4,
        "involves_pmv": [False] * 4,
        "involves_bus": [False] * 4,
        "involves_truck": [False] * 4,
        "alcohol_any": pd.array([None, False, True, False], dtype="boolean"),
        "x_km": [float("nan"), 441.0, 440.5, 439.25],
        "y_km": [float("nan"), 4474.0, 4470.125, 4472.5],
        "has_victims": [True, False, True, True],
        "is_ksi": [True, False, False, False],
    })


@pytest.fixture
def streams_dir(tmp_path):
    build_streams(make_accidents(), tmp_path)
    return tmp_path


def data_rows(path) -> list[str]:
    lines = path.read_text().splitlines()
    return lines[lines.index("@data") + 1:]


def test_header_declares_every_value_in_data(streams_dir):
    header = read_arff_header(streams_dir / "victims.arff")
    assert "fog" in header.domains["weather"]
    assert {"clear", "cloudy", "rain", "snow_hail"} <= set(header.domains["weather"])


def test_unknown_categories_are_written_as_missing(tmp_path):
    accidents = make_accidents()
    accidents.loc[1, ["weather", "district", "accident_type"]] = "unknown"  # earliest accident in time
    build_streams(accidents, tmp_path)
    header = read_arff_header(tmp_path / "victims.arff")
    assert "unknown" not in header.domains["weather"]
    assert data_rows(tmp_path / "victims.arff")[0].startswith("morning_7_14,sun,mar,?,?,?,2,")


def test_write_arff_writes_missing_values_as_question_marks(tmp_path):
    frame = pd.DataFrame({"weather": ["clear", None], "n_persons": [1.0, None], "has_victims": [True, False]})
    write_arff(frame, tmp_path / "x.arff", "x", {"weather": ["clear"]}, "has_victims")
    assert data_rows(tmp_path / "x.arff") == ["clear,1.0000,yes", "?,?,no"]


def test_write_arff_rejects_an_undeclared_value(tmp_path):
    frame = pd.DataFrame({"weather": ["clear", "fog"], "has_victims": [True, False]})
    with pytest.raises(ValueError, match="fog"):
        write_arff(frame, tmp_path / "x.arff", "x", {"weather": ["clear"]}, "has_victims")


def test_victims_arff_has_no_label_or_outcome_columns(streams_dir):
    header = read_arff_header(streams_dir / "victims.arff")
    assert not {"n_victims", "n_ksi", "worst_severity", "is_ksi", "alcohol_any"} & set(header.attributes)
    assert header.attributes[-1] == "has_victims"
    assert header.domains["has_victims"] == ["no", "yes"]
    assert header.attributes[:7] == ["hour_band", "weekday", "month", "district", "accident_type", "weather", "n_persons"]


def test_ksi_arff_excludes_has_victims(streams_dir):
    header = read_arff_header(streams_dir / "ksi.arff")
    assert "has_victims" not in header.attributes
    assert header.attributes[-1] == "is_ksi"


def test_alcohol_stream_adds_only_alcohol_before_the_class(streams_dir):
    victims = read_arff_header(streams_dir / "victims.arff").attributes
    alcohol = read_arff_header(streams_dir / "victims_alcohol.arff")
    assert alcohol.attributes == [*victims[:-1], "alcohol_any", "has_victims"]
    assert alcohol.domains["alcohol_any"] == ["no", "yes", "unknown"]


def test_rows_follow_timestamp_order(streams_dir):
    index = pd.read_csv(streams_dir / "stream_index.csv", parse_dates=["timestamp"])
    assert index["accident_id"].tolist() == ["2020S000001", "2020S000002", "2020S000003", "2020S000004"]
    assert index["row"].tolist() == [1, 2, 3, 4]
    assert data_rows(streams_dir / "victims.arff")[0].startswith("morning_7_14,sun,mar,retiro,rear_end,clear,2,")
    assert data_rows(streams_dir / "victims_alcohol.arff")[3].endswith(",unknown,yes")


def test_coordinates_index_matches_arff_rows(streams_dir):
    index = pd.read_csv(streams_dir / "coordinates_index.csv")
    rows = data_rows(streams_dir / "coordinates.arff")
    assert index["accident_id"].tolist() == ["2020S000001", "2020S000002", "2020S000003"]
    assert rows == ["441.0000,4474.0000,all", "440.5000,4470.1250,all", "439.2500,4472.5000,all"]


def test_coordinates_arff_has_a_constant_nominal_class_for_moa_clustering(streams_dir):
    header = read_arff_header(streams_dir / "coordinates.arff")
    assert header.attributes == ["x_km", "y_km", "class"]
    assert header.domains["class"] == ["all"]


def test_ksi_class_is_last_with_no_yes_order(streams_dir):
    header = read_arff_header(streams_dir / "ksi.arff")
    assert header.domains["is_ksi"] == ["no", "yes"]
    assert data_rows(streams_dir / "ksi.arff")[3].endswith(",yes")  # 2020S000004 is the only KSI
