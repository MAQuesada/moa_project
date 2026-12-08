"""Tests for the person-to-accident table that feeds every stream."""

import math

import pandas as pd

from accident_features import build_accidents, load_accidents

RAW_DEFAULTS = {
    "fecha": "01/02/2020",
    "hora": "10:00:00",
    "localizacion": "CALL. ALBERTO AGUILERA, 1",
    "numero": "1",
    "cod_distrito": "1",
    "distrito": "CENTRO",
    "tipo_accidente": "Alcance",
    "estado_meteorologico": "Despejado",
    "tipo_vehiculo": "Turismo",
    "tipo_persona": "Conductor",
    "rango_edad": "De 30 a 34 años",
    "sexo": "Hombre",
    "cod_lesividad": "14",
    "lesividad": "Sin asistencia sanitaria",
    "coordenada_x_utm": "440068",
    "coordenada_y_utm": "4475679",
    "positiva_alcohol": "N",
    "positiva_droga": "NULL",
}


def make_persons(**columns: list[str]) -> pd.DataFrame:
    """Raw person rows as ``read_raw_year`` returns them; each row is its own accident unless given an id."""
    n_rows = len(next(iter(columns.values())))
    frame = {name: [value] * n_rows for name, value in RAW_DEFAULTS.items()}
    frame["num_expediente"] = [f"2020S{i:06d}" for i in range(n_rows)]
    frame.update(columns)
    return pd.DataFrame(frame)


def test_victim_labels_follow_injury_codes():
    acc = build_accidents(make_persons(cod_lesividad=["1", "7", "3", "4", "14", "NULL", "77"]))
    assert acc["has_victims"].tolist() == [True, True, True, True, False, False, False]
    assert acc["is_ksi"].tolist() == [False, False, True, True, False, False, False]


def test_one_row_per_accident_counts_persons():
    acc = build_accidents(make_persons(num_expediente=["2020S000001"] * 3, tipo_persona=["Conductor", "Pasajero", "Pasajero"]))
    assert len(acc) == 1
    assert acc.loc[0, "n_persons"] == 3


def test_rows_sorted_by_timestamp_then_id():
    acc = build_accidents(make_persons(
        num_expediente=["2020S000003", "2020S000002", "2020S000001"],
        hora=["23:00:00", "9:10:00", "23:00:00"],
    ))
    assert acc["accident_id"].tolist() == ["2020S000002", "2020S000001", "2020S000003"]
    assert acc.loc[0, "timestamp"] == pd.Timestamp("2020-02-01 09:10:00")


def test_duplicate_expediente_across_files_kept_once():
    from_2019_file = make_persons(num_expediente=["2019S040008"], fecha=["31/12/2019"], hora=["23:50:00"])
    from_2020_file = make_persons(num_expediente=["2019S040008"], fecha=["01/01/2020"], hora=["0:10:00"])
    acc = build_accidents(pd.concat([from_2020_file, from_2019_file], ignore_index=True))
    assert len(acc) == 1
    assert acc.loc[0, "n_persons"] == 2
    assert acc.loc[0, "timestamp"] == pd.Timestamp("2019-12-31 23:50:00")


def test_conflicting_rows_take_earliest_timestamp():
    acc = build_accidents(make_persons(
        num_expediente=["2020S000001", "2020S000001"],
        hora=["12:00:00", "8:00:00"],
        cod_distrito=["5", "7"],
    ))
    assert acc.loc[0, "district"] == "chamberi"
    assert acc.loc[0, "hour_band"] == "morning_7_14"


def test_involves_flags_ignore_pedestrians():
    acc = build_accidents(make_persons(
        num_expediente=["2020S000001", "2020S000001"],
        tipo_persona=["Conductor", "Peatón"],
        tipo_vehiculo=["Turismo", "Bicicleta"],
    ))
    assert not acc.loc[0, "involves_bicycle"]
    assert acc.loc[0, "involves_pedestrian"]


def test_coordinates_in_km_and_outliers_missing():
    acc = build_accidents(make_persons(coordenada_x_utm=["440068,5", "0"], coordenada_y_utm=["4475679", "4475679"]))
    assert acc.loc[0, "x_km"] == 440.0685
    assert acc.loc[0, "y_km"] == 4475.679
    assert math.isnan(acc.loc[1, "x_km"])


def test_hour_bands_use_the_eda_limits():
    acc = build_accidents(make_persons(hora=["6:59:00", "7:00:00", "15:00:00", "21:00:00"]))
    assert acc["hour_band"].tolist() == ["night_0_6", "morning_7_14", "afternoon_15_20", "evening_21_23"]


def test_load_accidents_reads_files_and_cuts_at_the_study_period(tmp_path):
    rows = make_persons(fecha=["31/12/2018", "01/01/2019", "30/09/2026", "01/10/2026"])
    raw = rows.rename(columns={"estado_meteorologico": "estado_meteorológico"})
    for year in (2019, 2026):
        (tmp_path / str(year)).mkdir()
        raw.to_csv(tmp_path / str(year) / "accidents.csv", sep=";", index=False, encoding="utf-8-sig")
    acc = load_accidents(tmp_path, [2019, 2026])
    assert acc["timestamp"].dt.date.astype(str).tolist() == ["2019-01-01", "2026-09-30"]
    assert acc["weather"].tolist() == ["clear", "clear"]
