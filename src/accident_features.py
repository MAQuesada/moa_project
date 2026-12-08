"""Turn the raw person-level accident files into one row per accident, in time order.

The category groupings are the ones of the Visual Data Analysis EDA
(``visual-eda-copilot/notebooks/madrid_traffic_accidents_eda.ipynb``, cells 3, 5 and 10),
so both projects describe the same accidents with the same words.
"""

import re
import unicodedata
from collections.abc import Iterable
from pathlib import Path

import pandas as pd

STUDY_START = pd.Timestamp("2019-01-01")
STUDY_END = pd.Timestamp("2026-10-01")  # exclusive: September 2026 is the last published month

# Injury code -> rank: 0 uninjured, 1 slight, 2 serious, 3 fatal. Any other code (77 = unknown) ranks -1.
INJURY_RANK = {"": 0, "14": 0, "1": 1, "2": 1, "5": 1, "6": 1, "7": 1, "3": 2, "4": 3}
ACCIDENT_TYPE = {
    "alcance": "rear_end", "colision fronto-lateral": "side_collision", "colision lateral": "side_collision",
    "colision frontal": "head_on_collision", "colision multiple": "multiple_collision",
    "choque contra obstaculo fijo": "fixed_obstacle", "atropello a persona": "pedestrian_hit", "caida": "fall",
}
PERSON_TYPE = {"conductor": "driver", "pasajero": "passenger", "peaton": "pedestrian",
               "peaton (atropello sc)": "pedestrian"}
WEATHER = {"despejado": "clear", "nublado": "cloudy", "lluvia debil": "rain", "lluvia intensa": "rain",
           "nevando": "snow_hail", "granizando": "snow_hail"}
VEHICLE_RULES = [
    ("unknown", ("sin especificar",)),
    ("bicycle", ("bicicleta",)),
    ("pmv", ("vmu", "patinete")),
    ("moped", ("ciclomotor", "ciclo de motor")),
    ("motorcycle", ("moto",)),
    ("car", ("turismo", "todo terreno", "cuadriciclo", "autocaravana")),
    ("van", ("furgoneta",)),
    ("bus", ("autobus", "microbus")),
    ("other", ("bomberos", "ambulancia", "maquinaria", "tren", "tranvia", "caravana", "otros")),
    ("truck", ("camion", "tractocamion", "articulado", "remolque")),
]
INVOLVED_VEHICLES = ["bicycle", "motorcycle", "moped", "pmv", "bus", "truck"]
DISTRICTS = {
    1: "centro", 2: "arganzuela", 3: "retiro", 4: "salamanca", 5: "chamartin", 6: "tetuan", 7: "chamberi",
    8: "fuencarral_el_pardo", 9: "moncloa_aravaca", 10: "latina", 11: "carabanchel", 12: "usera",
    13: "puente_de_vallecas", 14: "moratalaz", 15: "ciudad_lineal", 16: "hortaleza", 17: "villaverde",
    18: "villa_de_vallecas", 19: "vicalvaro", 20: "san_blas_canillejas", 21: "barajas",
}
HOUR_BANDS = ["night_0_6", "morning_7_14", "afternoon_15_20", "evening_21_23"]
WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
MADRID_BBOX_UTM = {"x": (420_000, 460_000), "y": (4_460_000, 4_500_000)}  # ETRS89 / UTM 30N
ACCIDENT_COLUMNS = [
    "accident_id", "timestamp", "hour_band", "weekday", "month", "district", "accident_type", "weather",
    "n_persons", "involves_pedestrian", *[f"involves_{group}" for group in INVOLVED_VEHICLES],
    "alcohol_any", "x_km", "y_km", "has_victims", "is_ksi",
]


def norm(value) -> str:
    """Lowercase, accent-free, single-spaced text used as a lookup key; missing and NULL give ''."""
    if pd.isna(value):
        return ""
    text = "".join(c for c in unicodedata.normalize("NFKD", str(value)) if not unicodedata.combining(c))
    text = re.sub(r"\s+", " ", text.strip().lower())
    return "" if text == "null" else text


def map_vehicle(raw_value) -> str:
    """Group the 40 raw vehicle types into the EDA's 10 groups."""
    key = norm(raw_value)
    if not key:
        return "unknown"
    if key == "ciclo":
        return "bicycle"
    for group, keywords in VEHICLE_RULES:
        if any(keyword in key for keyword in keywords):
            return group
    return "other"


def map_distinct(series: pd.Series, mapper) -> pd.Series:
    """Apply ``mapper`` once per distinct value instead of once per row."""
    uniques = series.drop_duplicates()
    return series.map(dict(zip(uniques, uniques.map(mapper))))


def parse_coordinate_km(series: pd.Series, axis: str) -> pd.Series:
    """UTM metres (decimal comma or point) to km; zero or outside Madrid becomes NaN."""
    values = pd.to_numeric(series.astype(str).str.replace(",", ".", regex=False), errors="coerce")
    low, high = MADRID_BBOX_UTM[axis]
    return values.where(values.between(low, high)) / 1000


def read_raw_year(path: Path) -> pd.DataFrame:
    """Read one raw accidents CSV as text, with the column names of the 2019+ schema without accents."""
    frame = pd.read_csv(path, sep=";", encoding="utf-8-sig", dtype=str)
    rename = {column: norm(column).replace(" ", "_") for column in frame.columns}
    return frame.rename(columns=rename)


def person_rows(raw: pd.DataFrame) -> pd.DataFrame:
    """Map the raw columns of each involved person to the categories used by the streams."""
    timestamp = pd.to_datetime(raw["fecha"].str[:10] + " " + raw["hora"], format="%d/%m/%Y %H:%M:%S")
    district_code = pd.to_numeric(raw["cod_distrito"], errors="coerce")
    person_type = map_distinct(raw["tipo_persona"], lambda v: PERSON_TYPE.get(norm(v), "unknown"))
    vehicle = map_distinct(raw["tipo_vehiculo"], map_vehicle)
    road_user = person_type.isin(["driver", "passenger"])
    persons = pd.DataFrame({
        "accident_id": raw["num_expediente"],
        "timestamp": timestamp,
        "district": district_code.map(DISTRICTS).fillna("unknown"),
        "accident_type": map_distinct(raw["tipo_accidente"],
                                      lambda v: ACCIDENT_TYPE.get(norm(v), "other" if norm(v) else "unknown")),
        "weather": map_distinct(raw["estado_meteorologico"], lambda v: WEATHER.get(norm(v), "unknown")),
        "is_pedestrian": person_type.eq("pedestrian"),
        "injury_rank": map_distinct(raw["cod_lesividad"], lambda v: INJURY_RANK.get(norm(v), -1)),
        "alcohol": raw["positiva_alcohol"].map(norm).map({"s": True, "n": False}).astype("boolean"),
        "x_km": parse_coordinate_km(raw["coordenada_x_utm"], "x"),
        "y_km": parse_coordinate_km(raw["coordenada_y_utm"], "y"),
    })
    for group in INVOLVED_VEHICLES:
        persons[f"vehicle_{group}"] = road_user & vehicle.eq(group)
    return persons


def build_accidents(raw: pd.DataFrame) -> pd.DataFrame:
    """One row per accident, sorted by timestamp and id.

    Accident-level fields come from the involved person with the earliest timestamp (later rows only fill
    gaps), so an expediente split across two yearly files is a single accident dated by its first row.
    """
    persons = person_rows(raw).sort_values(["accident_id", "timestamp"], kind="stable")
    by_accident = persons.groupby("accident_id", sort=False)
    accidents = by_accident[["timestamp", "district", "accident_type", "weather", "x_km", "y_km"]].first()
    accidents["n_persons"] = by_accident.size()
    accidents["involves_pedestrian"] = by_accident["is_pedestrian"].any()
    for group in INVOLVED_VEHICLES:
        accidents[f"involves_{group}"] = by_accident[f"vehicle_{group}"].any()
    tested = by_accident["alcohol"].count() > 0
    accidents["alcohol_any"] = by_accident["alcohol"].any().astype("boolean").where(tested)
    worst = by_accident["injury_rank"].max()
    accidents["has_victims"] = worst >= 1
    accidents["is_ksi"] = worst >= 2
    accidents["hour_band"] = pd.cut(accidents["timestamp"].dt.hour, bins=[-1, 6, 14, 20, 23],
                                    labels=HOUR_BANDS).astype(str)
    accidents["weekday"] = accidents["timestamp"].dt.day_of_week.map(dict(enumerate(WEEKDAYS)))
    accidents["month"] = (accidents["timestamp"].dt.month - 1).map(dict(enumerate(MONTHS)))
    accidents = accidents.reset_index().sort_values(["timestamp", "accident_id"], kind="stable")
    return accidents[ACCIDENT_COLUMNS].reset_index(drop=True)


def load_accidents(raw_dir: Path, years: Iterable[int]) -> pd.DataFrame:
    """Read every yearly file, build the accident table and keep the study period (2019-01 to 2026-09)."""
    raw = pd.concat([read_raw_year(raw_dir / str(year) / "accidents.csv") for year in years], ignore_index=True)
    accidents = build_accidents(raw)
    in_period = accidents["timestamp"].ge(STUDY_START) & accidents["timestamp"].lt(STUDY_END)
    return accidents.loc[in_period].reset_index(drop=True)
