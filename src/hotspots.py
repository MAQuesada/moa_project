"""Match the micro-clusters of consecutive snapshots to see which hotspots persist, appear or disappear.

The snapshots come from java/HotspotSnapshots.java: one row per micro-cluster with its centre (x_km, y_km), radius
and weight. MOA does not keep cluster ids from one snapshot to the next, so two clusters are taken as the same
hotspot when their centres are close enough.
"""

import numpy as np
import pandas as pd

MATCH_COLUMNS = ["status", "cluster", "previous_cluster", "distance_km", "x_km", "y_km", "weight"]


def match_snapshots(previous: pd.DataFrame, current: pd.DataFrame, max_distance_km: float = 0.5) -> pd.DataFrame:
    """Pair the clusters of two snapshots one to one, from the closest pair of centres to the farthest.

    Both frames have the columns cluster, x_km, y_km and weight. Pairs whose centres are at most max_distance_km
    apart are taken in order of distance, skipping any cluster already paired. A current cluster with a pair
    "persists", one without is "new", and a previous cluster left without a pair is "gone".

    Returns one row per current cluster, in their order, then one per gone cluster, with MATCH_COLUMNS. The
    centre and weight are those of the current cluster, or of the previous one when it is gone.
    """
    previous_xy = previous[["x_km", "y_km"]].to_numpy(dtype=float)
    current_xy = current[["x_km", "y_km"]].to_numpy(dtype=float)
    distances = np.linalg.norm(current_xy[:, None, :] - previous_xy[None, :, :], axis=2)

    current_at, previous_at = np.nonzero(distances <= max_distance_km)
    order = np.argsort(distances[current_at, previous_at], kind="stable")
    partner: dict[int, int] = {}  # position in current -> position in previous
    paired: set[int] = set()  # positions in previous that already have a partner
    for c, p in zip(current_at[order], previous_at[order]):
        if c not in partner and p not in paired:
            partner[c] = p
            paired.add(p)

    rows = []
    for c, cluster in enumerate(current.itertuples(index=False)):
        p = partner.get(c)
        rows.append({
            "status": "new" if p is None else "persists",
            "cluster": cluster.cluster,
            "previous_cluster": None if p is None else previous["cluster"].iloc[p],
            "distance_km": np.nan if p is None else distances[c, p],
            "x_km": cluster.x_km, "y_km": cluster.y_km, "weight": cluster.weight,
        })
    for p, cluster in enumerate(previous.itertuples(index=False)):
        if p not in paired:
            rows.append({
                "status": "gone", "cluster": None, "previous_cluster": cluster.cluster, "distance_km": np.nan,
                "x_km": cluster.x_km, "y_km": cluster.y_km, "weight": cluster.weight,
            })
    matches = pd.DataFrame(rows, columns=MATCH_COLUMNS)
    return matches.astype({"cluster": "Int64", "previous_cluster": "Int64", "distance_km": float})
