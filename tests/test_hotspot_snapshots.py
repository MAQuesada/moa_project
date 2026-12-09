"""Tests for java/HotspotSnapshots.java: the micro-clusters of a MOA clusterer, dumped every N instances.

The class is compiled into a temporary folder and run on a synthetic stream of two clouds of accidents 6 km apart.
Skipped when javac or the MOA binary is not available.
"""

import os
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MOA_LIB = Path(os.environ.get("MOA_HOME", PROJECT_ROOT.parent / "moa-release-2024.07.0")) / "lib"
CLOUDS = np.array([[440.0, 4474.0], [446.0, 4470.0]])  # km, inside Madrid
CLUSTERERS = ["clustream.Clustream -h 5000", "denstream.WithDBSCAN -e 0.3"]  # the Task 8 configurations

pytestmark = pytest.mark.skipif(shutil.which("javac") is None or not (MOA_LIB / "moa.jar").exists(),
                                reason="needs javac and the MOA binary")


@pytest.fixture(scope="module")
def classes(tmp_path_factory):
    target = tmp_path_factory.mktemp("classes")
    subprocess.run(["javac", "-cp", f"{MOA_LIB}/*", "-d", str(target), str(PROJECT_ROOT / "java/HotspotSnapshots.java")],
                   check=True, capture_output=True)
    return target


@pytest.fixture(scope="module")
def stream(tmp_path_factory) -> Path:
    """2100 accidents alternating between the two clouds (sd 0.1 km), with the constant class of coordinates.arff."""
    rng = np.random.default_rng(0)
    points = CLOUDS[np.arange(2100) % 2] + rng.normal(0, 0.1, size=(2100, 2))
    path = tmp_path_factory.mktemp("stream") / "coordinates.arff"
    lines = ["@relation synthetic", "@attribute x_km numeric", "@attribute y_km numeric", "@attribute class {all}",
             "@data", *(f"{x:.4f},{y:.4f},all" for x, y in points)]
    path.write_text("\n".join(lines) + "\n")
    return path


def run_snapshots(classes: Path, stream: Path, clusterer: str, every: int, out: Path) -> pd.DataFrame:
    subprocess.run(["java", "-cp", f"{classes}:{MOA_LIB}/*", "HotspotSnapshots", str(stream), clusterer, str(every),
                    str(out)], check=True, capture_output=True)
    return pd.read_csv(out)


@pytest.mark.parametrize("clusterer", CLUSTERERS)
def test_a_snapshot_every_n_instances(classes, stream, tmp_path, clusterer):
    snapshots = run_snapshots(classes, stream, clusterer, 500, tmp_path / "out.csv")
    assert list(snapshots.columns) == ["snapshot", "instances", "cluster", "x_km", "y_km", "radius_km", "weight"]
    assert (snapshots["instances"] == 500 * snapshots["snapshot"]).all()
    # The last 100 instances are not dumped. DenStream has no micro-clusters before its 1000 initial points, and a
    # snapshot without micro-clusters writes no line.
    assert set(snapshots["snapshot"]) == ({1, 2, 3, 4} if clusterer.startswith("clustream") else {2, 3, 4})
    assert (snapshots.groupby("snapshot")["cluster"].apply(list)
            == snapshots.groupby("snapshot")["cluster"].apply(lambda c: list(range(len(c))))).all()


@pytest.mark.parametrize("clusterer", CLUSTERERS)
def test_micro_clusters_sit_on_the_clouds(classes, stream, tmp_path, clusterer):
    last = run_snapshots(classes, stream, clusterer, 500, tmp_path / "out.csv").query("snapshot == 4")
    distance_to_cloud = np.linalg.norm(last[["x_km", "y_km"]].to_numpy()[:, None, :] - CLOUDS[None, :, :], axis=2)
    assert (distance_to_cloud.min(axis=1) < 0.5).all()  # every centre is on a cloud
    assert set(distance_to_cloud.argmin(axis=1)) == {0, 1}  # and both clouds have micro-clusters
    assert (last["weight"] > 0).all() and (last["radius_km"] >= 0).all()
