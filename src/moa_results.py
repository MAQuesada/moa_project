"""Read MOA's outputs (results/**) and put a date on every sample using the stream index files."""

import io
from pathlib import Path

import numpy as np
import pandas as pd

INSTANCES = "learning evaluation instances"
CLASS_METRICS = ("Precision", "Recall", "F1 Score")


def read_moa_output(path: Path) -> pd.DataFrame:
    """Return the CSV samples of a MOA run, skipping the TASK line, banner, progress and warning lines.

    MOA writes ``?`` for metrics that are undefined in a window; they become NaN. A run that is still going or
    that failed has no header yet, and raises ValueError.
    """
    lines = Path(path).read_text().splitlines()
    header_at = next((i for i, line in enumerate(lines) if line.startswith(INSTANCES)), None)
    if header_at is None:
        raise ValueError(f"{path} has no MOA samples: the run is unfinished or failed")
    header = lines[header_at]
    n_fields = header.count(",") + 1
    rows = [line for line in lines[header_at + 1:] if line[:1].isdigit() and line.count(",") + 1 == n_fields]
    samples = pd.read_csv(io.StringIO("\n".join([header, *rows])), na_values="?")
    samples[INSTANCES] = samples[INSTANCES].astype(int)
    return samples


def attach_dates(samples: pd.DataFrame, index: pd.DataFrame) -> pd.DataFrame:
    """Add the dates of each sampling interval.

    ``timestamp`` is the accident at position ``learning evaluation instances`` (1-based) of the stream, the
    last one the sample covers; ``interval_start`` is the first accident after the previous sample.
    """
    timestamps = pd.to_datetime(index.set_index("row")["timestamp"])
    instances = samples[INSTANCES].astype(int)
    beyond = instances[~instances.isin(timestamps.index)]
    if not beyond.empty:
        raise ValueError(f"samples at instances {beyond.tolist()[:5]} are not in the stream index")
    first_rows = instances.shift(1, fill_value=0) + 1
    return samples.assign(interval_start=first_rows.map(timestamps).to_numpy(),
                          timestamp=instances.map(timestamps).to_numpy())


def change_dates(samples: pd.DataFrame, column: str = "Change detected") -> pd.DataFrame:
    """Sampling intervals in which the detector fired, with how many changes it reported in each.

    MOA's ``Change detected`` counts the changes since the previous sample; it is not cumulative. The
    detection happened somewhere between ``interval_start`` and ``timestamp``: with a sample every 500
    accidents that is about 9 days, but up to 55 days during the 2020 lockdown, when few accidents happened.
    """
    fired = samples.loc[samples[column] > 0]
    return pd.DataFrame({
        "interval_start": fired["interval_start"],
        "timestamp": fired["timestamp"],
        "n_changes": fired[column].astype(int),
    }).reset_index(drop=True)


def class_metric(samples: pd.DataFrame, metric: str, class_index: int) -> pd.Series:
    """Per-class metric column as MOA names it, e.g. ``F1 Score for class 1 (percent)``; class 1 is "yes"."""
    if metric not in CLASS_METRICS:
        raise ValueError(f"metric must be one of {CLASS_METRICS}, got {metric!r}")
    return samples[f"{metric} for class {class_index} (percent)"]


def stream_metrics(predictions: pd.DataFrame) -> pd.Series:
    """Whole-stream metrics (percent) from the ``predicted, actual`` pairs of a run, as MOA's cumulative
    ``BasicClassificationPerformanceEvaluator`` computes them.

    The ``.txt`` samples come from a 1000-accident window, so their last row only describes the end of the
    stream. Kappa temporal compares with predicting the previous label (0 before the first instance) and
    Kappa M with predicting the majority class seen so far; precision, recall and F1 are for class 1 ("yes"),
    and precision is NaN when "yes" is never predicted, as MOA's ``?``.
    """
    predicted = predictions["predicted"].to_numpy()
    actual = predictions["actual"].to_numpy()
    accuracy = (predicted == actual).mean()
    chance = sum((predicted == k).mean() * (actual == k).mean() for k in (0, 1))
    no_change = (np.concatenate([[0], actual[:-1]]) == actual).mean()
    seen_yes = np.concatenate([[0], np.cumsum(actual)[:-1]])
    seen = np.arange(len(actual))
    majority_so_far = (seen_yes > seen - seen_yes).astype(int)  # ties go to class 0, like argmax
    majority = (majority_so_far == actual).mean()
    true_yes = ((predicted == 1) & (actual == 1)).sum()
    precision = true_yes / (predicted == 1).sum() if (predicted == 1).any() else np.nan
    recall = true_yes / (actual == 1).sum() if (actual == 1).any() else np.nan
    f1 = 2 * precision * recall / (precision + recall) if precision + recall > 0 else np.nan
    return 100 * pd.Series({
        "accuracy": accuracy,
        "kappa": (accuracy - chance) / (1 - chance),
        "kappa_temporal": (accuracy - no_change) / (1 - no_change),
        "kappa_m": (accuracy - majority) / (1 - majority),
        "precision_yes": precision,
        "recall_yes": recall,
        "f1_yes": f1,
    })


def read_predictions(path: Path) -> pd.DataFrame:
    """MOA's ``-o`` file: one ``predicted,actual`` line per instance, indexed from 1 like stream_index.csv."""
    predictions = pd.read_csv(path, header=None, names=["predicted", "actual"])
    predictions.index = range(1, len(predictions) + 1)
    return predictions


def read_label_detections(path: Path, index: pd.DataFrame) -> pd.DataFrame:
    """Output of java/LabelDetectors.java (``detector, direction, row``) with the date of the instance at ``row``.

    ``direction`` is ``rise`` when the rate of "yes" went up and ``fall`` when it went down.
    """
    detections = pd.read_csv(path)
    timestamps = pd.to_datetime(index.set_index("row")["timestamp"])
    beyond = detections.loc[~detections["row"].isin(timestamps.index), "row"]
    if not beyond.empty:
        raise ValueError(f"detections at rows {beyond.tolist()[:5]} are not in the stream index")
    return detections.assign(timestamp=detections["row"].map(timestamps).to_numpy())


def period_means(values: pd.Series, index: pd.DataFrame, freq: str) -> pd.DataFrame:
    """Count (``n``) and mean of a per-instance series, indexed by stream row, per calendar period.

    ``freq`` is a pandas frequency such as ``"W"`` or ``"MS"``; the result is indexed by the period label.
    """
    timestamps = pd.to_datetime(index.set_index("row")["timestamp"])
    dated = pd.Series(values.to_numpy(), index=values.index.map(timestamps))
    return dated.resample(freq).agg(["size", "mean"]).rename(columns={"size": "n"})
