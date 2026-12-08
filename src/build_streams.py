"""Write the accident table as ARFF streams for MOA, plus index files that map each instance to its accident.

Usage:
    uv run python src/build_streams.py

Outputs in ``data/streams/``:
    victims.arff          alert-time features + has_victims
    ksi.arff              alert-time features + is_ksi
    victims_alcohol.arff  alert-time features + alcohol_any + has_victims (extra experiment)
    stream_index.csv      row -> accident_id, timestamp for the three files above
    coordinates.arff      x_km, y_km of the accidents with coordinates (clustering)
    coordinates_index.csv row -> accident_id, timestamp for coordinates.arff
"""

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from accident_features import ACCIDENT_TYPE, DISTRICTS, HOUR_BANDS, MONTHS, WEATHER, WEEKDAYS, load_accidents

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = PROJECT_ROOT / "data" / "raw"
STREAMS_DIR = PROJECT_ROOT / "data" / "streams"
YEARS = range(2019, 2027)

NOMINAL_FEATURES = ["hour_band", "weekday", "month", "district", "accident_type", "weather"]
FLAG_FEATURES = ["involves_pedestrian", "involves_bicycle", "involves_motorcycle", "involves_moped",
                 "involves_pmv", "involves_bus", "involves_truck"]
FEATURES = [*NOMINAL_FEATURES, "n_persons", *FLAG_FEATURES]
BINARY_DOMAIN = ["no", "yes"]
ALCOHOL_DOMAIN = ["no", "yes", "unknown"]
KNOWN_DOMAINS = {
    "hour_band": HOUR_BANDS,
    "weekday": WEEKDAYS,
    "month": MONTHS,
    "district": list(DISTRICTS.values()),
    "accident_type": [*dict.fromkeys(ACCIDENT_TYPE.values()), "other"],
    "weather": list(dict.fromkeys(WEATHER.values())),
}
# "unknown" here means the police report left the field blank. It is written as an ARFF missing value (?)
# rather than as a category: unknown weather goes with 3 % of accidents with victims against ~50 % for the
# rest, because it records how the report was filled in, not something known when the alert comes in.
UNKNOWN_AS_MISSING = ["district", "accident_type", "weather"]
COORDINATES_CLASS = "all"  # EvaluateClustering needs a nominal class; a constant one adds no information


@dataclass
class ArffHeader:
    """Attribute names in file order and the value list of each nominal attribute."""

    attributes: list[str]
    domains: dict[str, list[str]]


def stream_domains(accidents: pd.DataFrame) -> dict[str, list[str]]:
    """Known categories first, then any other value found in the data, so the header covers every row."""
    domains = {}
    for column, known in KNOWN_DOMAINS.items():
        extra = sorted(set(accidents[column].dropna().astype(str)) - set(known))
        domains[column] = [*known, *extra]
    return domains


def write_arff(frame: pd.DataFrame, path: Path, relation: str, nominal_domains: dict[str, list[str]],
               class_column: str | None) -> None:
    """Write ``frame`` as ARFF with ``class_column`` last.

    Boolean columns become nominal ``{no,yes}``; columns in ``nominal_domains`` are nominal with that value
    list; the rest are numeric. Missing values are written as ``?``. A value missing from its declared list
    raises ``ValueError`` instead of producing a file that MOA would reject halfway through the stream.
    """
    columns = [c for c in frame.columns if c != class_column] + ([class_column] if class_column else [])
    data = pd.DataFrame(index=frame.index)
    header = [f"@relation {relation}", ""]
    for column in columns:
        values = frame[column]
        if pd.api.types.is_bool_dtype(values) and column not in nominal_domains:
            values = values.map({True: "yes", False: "no"})
            domain = BINARY_DOMAIN
        else:
            domain = nominal_domains.get(column)
        if domain is None:
            header.append(f"@attribute {column} numeric")
        else:
            undeclared = sorted(set(values.dropna().astype(str)) - set(domain))
            if undeclared:
                raise ValueError(f"{column}: values {undeclared} are not declared in the ARFF header")
            header.append(f"@attribute {column} {{{','.join(domain)}}}")
        data[column] = values
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join([*header, "", "@data", ""]))
        data.to_csv(handle, header=False, index=False, float_format="%.4f", na_rep="?", lineterminator="\n")


def read_arff_header(path: Path) -> ArffHeader:
    """Read the attribute names and nominal value lists of an ARFF file."""
    attributes, domains = [], {}
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            if line.strip().lower() == "@data":
                break
            if line.lower().startswith("@attribute"):
                _, name, kind = line.strip().split(maxsplit=2)
                attributes.append(name)
                if kind.startswith("{"):
                    domains[name] = [value.strip() for value in kind.strip("{}").split(",")]
    return ArffHeader(attributes, domains)


def write_index(accidents: pd.DataFrame, path: Path) -> None:
    """Map each ARFF instance (1-based, as MOA counts them) to its accident and timestamp."""
    index = accidents[["accident_id", "timestamp"]].reset_index(drop=True)
    index.insert(0, "row", range(1, len(index) + 1))
    index.to_csv(path, index=False)


def build_streams(accidents: pd.DataFrame, streams_dir: Path) -> None:
    """Write the four ARFF streams and their indexes, in timestamp order."""
    accidents = accidents.sort_values(["timestamp", "accident_id"], kind="stable").reset_index(drop=True)
    for column in UNKNOWN_AS_MISSING:
        accidents[column] = accidents[column].mask(accidents[column].eq("unknown"))
    domains = stream_domains(accidents)
    write_arff(accidents[[*FEATURES, "has_victims"]], streams_dir / "victims.arff",
               "madrid_accidents_victims", domains, "has_victims")
    write_arff(accidents[[*FEATURES, "is_ksi"]], streams_dir / "ksi.arff",
               "madrid_accidents_ksi", domains, "is_ksi")
    alcohol = accidents["alcohol_any"].map({True: "yes", False: "no"}).fillna("unknown")
    write_arff(accidents[FEATURES].assign(alcohol_any=alcohol, has_victims=accidents["has_victims"]),
               streams_dir / "victims_alcohol.arff", "madrid_accidents_victims_alcohol",
               {**domains, "alcohol_any": ALCOHOL_DOMAIN}, "has_victims")
    write_index(accidents, streams_dir / "stream_index.csv")
    located = accidents.loc[accidents["x_km"].notna() & accidents["y_km"].notna()]
    write_arff(located[["x_km", "y_km"]].assign(**{"class": COORDINATES_CLASS}), streams_dir / "coordinates.arff",
               "madrid_accidents_coordinates", {"class": [COORDINATES_CLASS]}, "class")
    write_index(located, streams_dir / "coordinates_index.csv")


def main() -> None:
    accidents = load_accidents(RAW_DIR, YEARS)
    build_streams(accidents, STREAMS_DIR)
    located = accidents["x_km"].notna() & accidents["y_km"].notna()
    print(f"{len(accidents)} accidents written to {STREAMS_DIR}; {located.sum()} with coordinates")


if __name__ == "__main__":
    main()
