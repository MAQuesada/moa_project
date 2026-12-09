"""Tests for src/hotspots.py: matching the micro-clusters of two consecutive snapshots."""

import pandas as pd

from hotspots import match_snapshots


def snapshot(*centres: tuple[float, float]) -> pd.DataFrame:
    """One cluster per (x_km, y_km) centre, numbered from 0 in the given order."""
    return pd.DataFrame({
        "cluster": range(len(centres)),
        "x_km": [x for x, _ in centres],
        "y_km": [y for _, y in centres],
        "weight": [10.0 * (i + 1) for i in range(len(centres))],
    })


def test_identical_centres_persist():
    previous = snapshot((440.0, 4474.0), (445.0, 4470.0))
    matches = match_snapshots(previous, previous.copy())
    assert list(matches["status"]) == ["persists", "persists"]
    assert matches.set_index("cluster")["previous_cluster"].to_dict() == {0: 0, 1: 1}
    assert list(matches["distance_km"]) == [0.0, 0.0]


def test_centre_moved_600m_is_new_and_old_is_gone():
    previous = snapshot((440.0, 4474.0))
    current = snapshot((440.6, 4474.0))
    matches = match_snapshots(previous, current, max_distance_km=0.5).set_index("status")
    assert sorted(matches.index) == ["gone", "new"]
    assert matches.loc["new", "cluster"] == 0 and pd.isna(matches.loc["new", "previous_cluster"])
    assert matches.loc["gone", "previous_cluster"] == 0 and pd.isna(matches.loc["gone", "cluster"])
    # A gone cluster keeps the centre it had in the previous snapshot.
    assert matches.loc["new", "x_km"] == 440.6 and matches.loc["gone", "x_km"] == 440.0


def test_matching_is_one_to_one():
    previous = snapshot((440.0, 4474.0))
    current = snapshot((440.3, 4474.0), (440.1, 4474.0))  # both within 0.5 km; cluster 1 is the closer one
    matches = match_snapshots(previous, current)
    assert matches.set_index("cluster")["status"].to_dict() == {0: "new", 1: "persists"}
    assert matches.loc[matches["cluster"] == 1, "previous_cluster"].item() == 0
    assert "gone" not in set(matches["status"])


def test_first_snapshot_is_all_new():
    current = snapshot((440.0, 4474.0), (445.0, 4470.0))
    matches = match_snapshots(snapshot(), current)
    assert list(matches["status"]) == ["new", "new"]
    assert list(matches["weight"]) == [10.0, 20.0]
