"""Tests for reading MOA outputs and putting dates on them.

The MOA texts are real lines: the classification one from results/victims/victims_majority.txt and the
drift one from the lab 7 run ../session7/results/ex4_scd_nb.txt (SingleClassifierDrift + ADWIN).
"""

import math
from pathlib import Path

import pandas as pd
import pytest

from moa_results import (attach_dates, change_dates, class_metric, period_means, read_label_detections, read_moa_output,
                         read_predictions, stream_metrics)

PROJECT_ROOT = Path(__file__).resolve().parent.parent

CLASSIFICATION_OUTPUT = """\
TASK: EvaluatePrequential -l functions.MajorityClass -s (ArffFileStream -f data/streams/victims.arff) -e (WindowClassificationPerformanceEvaluator -w 1000 -p -r -f) -f 500 -o results/victims/victims_majority_predictions.csv

{M}assive {O}nline {A}nalysis
Version:  24.07 July 2024
Copyright: (C) 2007-2024 University of Waikato, Hamilton, New Zealand
Web: http://moa.cms.waikato.ac.nz/

- 0.00s [running] 0.06% Evaluating learner...
Task completed in 0.59s (CPU time)

learning evaluation instances,evaluation time (cpu seconds),model cost (RAM-Hours),classified instances,classifications correct (percent),Kappa Statistic (percent),Kappa Temporal Statistic (percent),Kappa M Statistic (percent),F1 Score for class 0 (percent),F1 Score for class 1 (percent),Precision for class 0 (percent),Precision for class 1 (percent),Recall for class 0 (percent),Recall for class 1 (percent),model training instances,model serialized size (bytes)
500.0,0.011608,6.126115719477335E-12,500.0,56.2,0.0,8.368200836820092,0.0,71.95902688860436,?,56.2,?,100.0,0.0,500.0,2040.0
WARNING: Failed to load implementation from: com.github.fommil.netlib.NativeSystemBLAS
1000.0,0.021539,1.1367195596297582E-11,1000.0,53.7,0.0,5.122950819672136,0.0,69.87638256343527,?,53.7,?,100.0,0.0,1000.0,2040.0
1500.0,0.0271,1.4302010337511698E-11,1500.0,49.8,0.0,-1.0060362173038238,0.19880715705765428,66.48865153538051,?,49.8,?,100.0,0.0,1500.0,2040.0
"""

DRIFT_OUTPUT = """\
TASK: EvaluatePrequential -l (drift.SingleClassifierDrift -l bayes.NaiveBayes -d ADWINChangeDetector)
learning evaluation instances,evaluation time (cpu seconds),model cost (RAM-Hours),classified instances,classifications correct (percent),Kappa Statistic (percent),Kappa Temporal Statistic (percent),Kappa M Statistic (percent),model training instances,model serialized size (bytes),Change detected,Warning detected
185000.0,0.271951,3.30045303950707E-10,185000.0,86.5,65.05596222937784,66.99266503667481,57.68025078369905,185000.0,192.0,0.0,0.0
190000.0,0.28834,3.4642806897560743E-10,190000.0,78.2,42.35854045478582,51.87637969094923,33.12883435582822,2193.0,192.0,7.0,0.0
195000.0,0.300065,3.5763901968797036E-10,195000.0,67.30000000000001,25.427594070695562,29.67741935483871,12.800000000000011,89.0,192.0,7.0,0.0
200000.0,0.306433,3.6455812553564696E-10,200000.0,67.60000000000001,23.639654587277057,33.60655737704919,16.062176165803123,4961.0,192.0,1.0,0.0
"""


def write(tmp_path, name: str, text: str):
    path = tmp_path / name
    path.write_text(text)
    return path


def make_index(rows: list[int]) -> pd.DataFrame:
    """stream_index.csv rows for the given instance numbers, one hour apart from 2020-01-01."""
    return pd.DataFrame({
        "row": rows,
        "accident_id": [f"2020S{row:06d}" for row in rows],
        "timestamp": pd.date_range("2020-01-01", periods=len(rows), freq="h"),
    })


def test_reader_skips_task_line_banner_and_warnings(tmp_path):
    samples = read_moa_output(write(tmp_path, "run.txt", CLASSIFICATION_OUTPUT))
    assert samples["learning evaluation instances"].tolist() == [500, 1000, 1500]
    assert samples.columns[0] == "learning evaluation instances"
    assert samples["Kappa Temporal Statistic (percent)"].iloc[2] == pytest.approx(-1.0060362173038238)


def test_reader_turns_question_marks_into_missing_values(tmp_path):
    samples = read_moa_output(write(tmp_path, "run.txt", CLASSIFICATION_OUTPUT))
    assert samples["F1 Score for class 1 (percent)"].isna().all()
    assert samples["F1 Score for class 0 (percent)"].dtype == float


def test_attach_dates_maps_instance_count_to_timestamp(tmp_path):
    samples = read_moa_output(write(tmp_path, "run.txt", CLASSIFICATION_OUTPUT))
    index = make_index(list(range(1, 1501)))
    dated = attach_dates(samples, index)
    at = index.set_index("row")["timestamp"]
    assert dated["timestamp"].tolist() == [at[500], at[1000], at[1500]]
    assert len(dated) == 3


def test_attach_dates_gives_the_first_accident_of_each_sampling_interval(tmp_path):
    samples = read_moa_output(write(tmp_path, "run.txt", CLASSIFICATION_OUTPUT))
    index = make_index(list(range(1, 1501)))
    at = index.set_index("row")["timestamp"]
    assert attach_dates(samples, index)["interval_start"].tolist() == [at[1], at[501], at[1001]]


def test_attach_dates_fails_when_a_sample_is_beyond_the_index(tmp_path):
    samples = read_moa_output(write(tmp_path, "run.txt", CLASSIFICATION_OUTPUT))
    with pytest.raises(ValueError, match="1500"):
        attach_dates(samples, make_index(list(range(1, 1001))))


def test_change_dates_keeps_only_positive_counts(tmp_path):
    samples = read_moa_output(write(tmp_path, "drift.txt", DRIFT_OUTPUT))
    index = make_index(list(range(1, 200001)))
    at = index.set_index("row")["timestamp"]
    changes = change_dates(attach_dates(samples, index))
    assert changes["n_changes"].tolist() == [7, 7, 1]
    assert changes["timestamp"].iloc[0] == at[190000]
    assert changes["interval_start"].iloc[0] == at[185001]  # the change happened somewhere in this interval
    assert list(changes.columns) == ["interval_start", "timestamp", "n_changes"]


def test_class_metric_reads_yes_column(tmp_path):
    samples = read_moa_output(write(tmp_path, "run.txt", CLASSIFICATION_OUTPUT))
    assert class_metric(samples, "Recall", 0).tolist() == [100.0, 100.0, 100.0]
    assert class_metric(samples, "Recall", 1).tolist() == [0.0, 0.0, 0.0]
    assert math.isnan(class_metric(samples, "F1 Score", 1).iloc[0])


def test_class_metric_rejects_unknown_metric_names(tmp_path):
    samples = read_moa_output(write(tmp_path, "run.txt", CLASSIFICATION_OUTPUT))
    with pytest.raises(ValueError, match="F1"):
        class_metric(samples, "F1", 1)


def test_stream_metrics_on_a_hand_computed_sequence():
    predictions = pd.DataFrame({"predicted": [1, 0, 0, 1, 1, 0], "actual": [1, 0, 1, 1, 0, 0]})
    metrics = stream_metrics(predictions)
    assert metrics["accuracy"] == pytest.approx(100 * 4 / 6)
    assert metrics["kappa"] == pytest.approx(100 / 3)         # chance agreement 0.5
    assert metrics["kappa_temporal"] == pytest.approx(50.0)   # previous label right 2/6 times (first compared with 0)
    assert metrics["kappa_m"] == pytest.approx(60.0)          # majority-so-far right 1/6 times
    assert metrics["precision_yes"] == pytest.approx(100 * 2 / 3)
    assert metrics["recall_yes"] == pytest.approx(100 * 2 / 3)
    assert metrics["f1_yes"] == pytest.approx(100 * 2 / 3)


def test_stream_metrics_precision_is_missing_without_yes_predictions():
    metrics = stream_metrics(pd.DataFrame({"predicted": [0, 0, 0], "actual": [0, 1, 0]}))
    assert math.isnan(metrics["precision_yes"])
    assert metrics["recall_yes"] == 0.0


@pytest.mark.skipif(not (PROJECT_ROOT / "results/victims/victims_ht_predictions.csv").exists(),
                    reason="needs the versioned MOA results")
def test_stream_metrics_match_moa_cumulative_evaluator():
    # Reference: EvaluatePrequential HT on victims.arff with BasicClassificationPerformanceEvaluator -p -r -f
    metrics = stream_metrics(read_predictions(PROJECT_ROOT / "results/victims/victims_ht_predictions.csv"))
    assert metrics["accuracy"] == pytest.approx(77.22166538666806)
    assert metrics["kappa"] == pytest.approx(53.53453071699934)
    assert metrics["kappa_temporal"] == pytest.approx(53.23686214775325)
    assert metrics["kappa_m"] == pytest.approx(49.344333478072095)
    assert metrics["precision_yes"] == pytest.approx(77.53974408685536)
    assert metrics["recall_yes"] == pytest.approx(69.46591402518453)
    assert metrics["f1_yes"] == pytest.approx(73.28111401218452)


def test_read_predictions_parses_moa_format(tmp_path):
    predictions = read_predictions(write(tmp_path, "run_predictions.csv", "0,0\n0,1\n1,1\n"))
    assert predictions["predicted"].tolist() == [0, 0, 1]
    assert predictions["actual"].tolist() == [0, 1, 1]
    assert predictions.index.tolist() == [1, 2, 3]  # 1-based, like stream_index.csv


LABEL_DETECTIONS = "detector,direction,row\nDDM,fall,3\nADWINChangeDetector,rise,5\n"


def test_read_label_detections_dates_the_instance_where_each_detector_fired(tmp_path):
    index = make_index([1, 2, 3, 4, 5])
    at = index.set_index("row")["timestamp"]
    detections = read_label_detections(write(tmp_path, "labels.csv", LABEL_DETECTIONS), index)
    assert list(detections.columns) == ["detector", "direction", "row", "timestamp"]
    assert detections["timestamp"].tolist() == [at[3], at[5]]
    assert detections["direction"].tolist() == ["fall", "rise"]


def test_read_label_detections_fails_when_a_row_is_beyond_the_index(tmp_path):
    with pytest.raises(ValueError, match="5"):
        read_label_detections(write(tmp_path, "labels.csv", LABEL_DETECTIONS), make_index([1, 2, 3, 4]))


def test_period_means_groups_instances_by_calendar_period():
    index = pd.DataFrame({"row": [1, 2, 3, 4], "accident_id": list("abcd"),
                          "timestamp": pd.to_datetime(["2020-01-01 08:00", "2020-01-31 23:00", "2020-02-01 00:30", "2020-02-03 12:00"])})
    values = pd.Series([1, 0, 1, 1], index=[1, 2, 3, 4])
    monthly = period_means(values, index, "MS")
    assert monthly.index.tolist() == [pd.Timestamp("2020-01-01"), pd.Timestamp("2020-02-01")]
    assert monthly["n"].tolist() == [2, 2]
    assert monthly["mean"].tolist() == [0.5, 1.0]


def test_reader_names_the_file_when_the_run_has_no_samples(tmp_path):
    unfinished = write(tmp_path, "unfinished.txt", CLASSIFICATION_OUTPUT.split("learning evaluation instances")[0])
    with pytest.raises(ValueError, match="unfinished.txt"):
        read_moa_output(unfinished)
