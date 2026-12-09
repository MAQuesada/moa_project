"""Tests for java/LabelDetectors.java: MOA's change detectors fed the class label instead of the classifier error.

The class is compiled into a temporary folder and run on small synthetic streams whose rate of "yes" jumps at
instance 1000. Skipped when javac or the MOA binary is not available.
"""

import os
import shutil
import subprocess
from pathlib import Path

import pandas as pd
import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MOA_LIB = Path(os.environ.get("MOA_HOME", PROJECT_ROOT.parent / "moa-release-2024.07.0")) / "lib"
DETECTORS = ["ADWINChangeDetector", "DDM", "PageHinkleyDM"]
JUMP_AT = 1000

pytestmark = pytest.mark.skipif(shutil.which("javac") is None or not (MOA_LIB / "moa.jar").exists(),
                                reason="needs javac and the MOA binary")


@pytest.fixture(scope="module")
def classes(tmp_path_factory):
    target = tmp_path_factory.mktemp("classes")
    subprocess.run(["javac", "-cp", f"{MOA_LIB}/*", "-d", str(target), str(PROJECT_ROOT / "java/LabelDetectors.java")],
                   check=True, capture_output=True)
    return target


def write_stream(path: Path, rate_before: float, rate_after: float, n: int = 2000) -> Path:
    """ARFF with one dummy attribute and a {no,yes} class; "yes" every 1/rate instances, rate changing at JUMP_AT."""
    lines = ["@relation synthetic", "@attribute x numeric", "@attribute class {no,yes}", "@data"]
    for i in range(n):
        rate = rate_before if i < JUMP_AT else rate_after
        is_yes = int((i + 1) * rate) > int(i * rate)
        lines.append(f"{i % 7},{'yes' if is_yes else 'no'}")
    path.write_text("\n".join(lines) + "\n")
    return path


def run_detectors(classes: Path, arff: Path, out: Path) -> pd.DataFrame:
    subprocess.run(["java", "-cp", f"{classes}:{MOA_LIB}/*", "LabelDetectors", str(arff), str(out)],
                   check=True, capture_output=True)
    return pd.read_csv(out)


def test_output_has_one_row_per_detection(classes, tmp_path):
    detections = run_detectors(classes, write_stream(tmp_path / "s.arff", 0.1, 0.9), tmp_path / "out.csv")
    assert list(detections.columns) == ["detector", "direction", "row"]
    assert set(detections["detector"]) == set(DETECTORS)


@pytest.mark.parametrize("rate_before, rate_after, direction", [(0.1, 0.9, "rise"), (0.9, 0.1, "fall")])
def test_every_detector_sees_the_jump_in_its_direction_only(classes, tmp_path, rate_before, rate_after, direction):
    detections = run_detectors(classes, write_stream(tmp_path / "s.arff", rate_before, rate_after), tmp_path / "out.csv")
    assert (detections["row"] > JUMP_AT).all()  # nothing fires while the rate is constant
    assert set(detections["direction"]) == {direction}
    first = detections.groupby("detector")["row"].min()
    assert first.index.tolist() == sorted(DETECTORS)
    assert (first <= JUMP_AT + 300).all()
