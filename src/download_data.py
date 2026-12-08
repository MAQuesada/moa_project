"""Download the Madrid traffic-accident CSVs (dataset 300228) from the city's open-data portal.

Usage:
    uv run python src/download_data.py [--years 2019-2026] [--force]

Each year is saved untouched as ``data/raw/<year>/accidents.csv`` and every download is
recorded in ``data/raw/manifest.csv``.
"""

import argparse
import json
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

CKAN_API = "https://datos.madrid.es/api/3/action/package_show"
ACCIDENTS_PACKAGE = "300228-0-accidentes-trafico-detalle"
PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = PROJECT_ROOT / "data" / "raw"
USER_AGENT = "madrid-accidents-stream/0.1 (course project)"


def parse_years(text: str) -> list[int]:
    """Turn ``"2019-2026"`` or ``"2020"`` into the inclusive list of years."""
    first, _, last = text.partition("-")
    return list(range(int(first), int(last or first) + 1))


def select_resource(package: dict, year: int) -> dict:
    """Return the CSV resource described as ``Accidentes de tráfico <year>``."""
    description = f"Accidentes de tráfico {year}"
    for resource in package["resources"]:
        if (resource.get("format") or "").upper() == "CSV" and resource.get("description") == description:
            return resource
    raise LookupError(f"No CSV resource published for {year}")


def fetch_package(name: str) -> dict:
    """Return the CKAN metadata of the package ``name``."""
    url = f"{CKAN_API}?{urllib.parse.urlencode({'id': name})}"
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response:
        payload = json.load(response)
    if not payload.get("success"):
        raise RuntimeError(f"CKAN returned an error for {name}: {payload}")
    return payload["result"]


def download_file(url: str, target: Path) -> int:
    """Download ``url`` into ``target`` through a temporary file and return its size in bytes."""
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(target.suffix + ".part")
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=300) as response, open(partial, "wb") as handle:
        while chunk := response.read(1 << 16):
            handle.write(chunk)
    partial.rename(target)
    return target.stat().st_size


def download_accidents(years: list[int], raw_dir: Path, force: bool = False) -> pd.DataFrame:
    """Download one accidents CSV per year into ``raw_dir`` and return the manifest."""
    package = fetch_package(ACCIDENTS_PACKAGE)
    rows = []
    for year in years:
        resource = select_resource(package, year)
        target = raw_dir / str(year) / "accidents.csv"
        if target.exists() and not force:
            size = target.stat().st_size
        else:
            size = download_file(resource["url"], target)
        rows.append({
            "year": year,
            "url": resource["url"],
            "bytes": size,
            "downloaded_at": datetime.fromtimestamp(target.stat().st_mtime, timezone.utc).isoformat(timespec="seconds"),
        })
    manifest = pd.DataFrame(rows)
    manifest.to_csv(raw_dir / "manifest.csv", index=False)
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--years", default="2019-2026", help="inclusive range, e.g. 2019-2026")
    parser.add_argument("--force", action="store_true", help="download again files that already exist")
    args = parser.parse_args()
    manifest = download_accidents(parse_years(args.years), RAW_DIR, force=args.force)
    print(manifest.to_string(index=False))


if __name__ == "__main__":
    main()
