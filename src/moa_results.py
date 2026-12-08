"""Read MOA's outputs (results/**) and put a date on every sample using the stream index files."""

import io
from pathlib import Path

import pandas as pd

INSTANCES = "learning evaluation instances"
CLASS_METRICS = ("Precision", "Recall", "F1 Score")


def read_moa_output(path: Path) -> pd.DataFrame:
    """Return the CSV samples of a MOA run, skipping the TASK line, banner, progress and warning lines.

    MOA writes ``?`` for metrics that are undefined in a window; they become NaN.
    """
    lines = Path(path).read_text().splitlines()
    header_at = next(i for i, line in enumerate(lines) if line.startswith(INSTANCES))
    header = lines[header_at]
    n_fields = header.count(",") + 1
    rows = [line for line in lines[header_at + 1:] if line[:1].isdigit() and line.count(",") + 1 == n_fields]
    samples = pd.read_csv(io.StringIO("\n".join([header, *rows])), na_values="?")
    samples[INSTANCES] = samples[INSTANCES].astype(int)
    return samples


def attach_dates(samples: pd.DataFrame, index: pd.DataFrame) -> pd.DataFrame:
    """Add the timestamp of the accident at position ``learning evaluation instances`` (1-based) of the stream."""
    timestamps = pd.to_datetime(index.set_index("row")["timestamp"])
    instances = samples[INSTANCES].astype(int)
    beyond = instances[~instances.isin(timestamps.index)]
    if not beyond.empty:
        raise ValueError(f"samples at instances {beyond.tolist()[:5]} are not in the stream index")
    return samples.assign(timestamp=instances.map(timestamps).to_numpy())


def change_dates(samples: pd.DataFrame, column: str = "Change detected") -> pd.DataFrame:
    """Samples where the detector fired, with how many changes it reported in that sampling interval.

    MOA's ``Change detected`` counts the changes since the previous sample; it is not cumulative.
    """
    fired = samples.loc[samples[column] > 0]
    return pd.DataFrame({"timestamp": fired["timestamp"], "n_changes": fired[column].astype(int)}).reset_index(drop=True)


def class_metric(samples: pd.DataFrame, metric: str, class_index: int) -> pd.Series:
    """Per-class metric column as MOA names it, e.g. ``F1 Score for class 1 (percent)``; class 1 is "yes"."""
    if metric not in CLASS_METRICS:
        raise ValueError(f"metric must be one of {CLASS_METRICS}, got {metric!r}")
    return samples[f"{metric} for class {class_index} (percent)"]


def read_predictions(path: Path) -> pd.DataFrame:
    """MOA's ``-o`` file: one ``predicted,actual`` line per instance, indexed from 1 like stream_index.csv."""
    predictions = pd.read_csv(path, header=None, names=["predicted", "actual"])
    predictions.index = range(1, len(predictions) + 1)
    return predictions
