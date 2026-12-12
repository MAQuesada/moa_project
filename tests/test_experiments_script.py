"""experiments.sh rejects unknown run names and does not accept a MOA run that stops before the end of the stream."""

import os
import shutil
import stat
import subprocess
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
SCRIPT = PROJECT / "experiments.sh"

FAKE_JAVA = """#!/bin/bash
# Stand-in for java: prints MOA's CSV header and one sample per instance up to $FAKE_LAST_INSTANCE.
echo "learning evaluation instances,classified instances"
for ((i = 1; i <= FAKE_LAST_INSTANCE; i++)); do echo "$i.0,$i"; done
"""


def run_script(*names: str, cwd: Path = PROJECT, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(["bash", str(cwd / "experiments.sh"), *names], cwd=cwd, env=env,
                          capture_output=True, text=True, timeout=60)


def fake_project(tmp_path: Path, last_instance: int) -> tuple[Path, dict]:
    """A copy of experiments.sh next to a 3-instance stream index, an empty MOA folder and a fake java."""
    project = tmp_path / "project"
    (project / "data" / "streams").mkdir(parents=True)
    shutil.copy(SCRIPT, project / "experiments.sh")
    (project / "data" / "streams" / "stream_index.csv").write_text(
        "row,accident_id,timestamp\n1,a,2019-01-01 00:00:00\n2,b,2019-01-01 01:00:00\n3,c,2019-01-01 02:00:00\n")
    moa_lib = tmp_path / "moa" / "lib"
    moa_lib.mkdir(parents=True)
    (moa_lib / "moa.jar").touch()
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    java = bin_dir / "java"
    java.write_text(FAKE_JAVA)
    java.chmod(java.stat().st_mode | stat.S_IEXEC)
    env = {**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}", "MOA_HOME": str(tmp_path / "moa"),
           "FAKE_LAST_INSTANCE": str(last_instance)}
    return project, env


def test_unknown_run_name_is_rejected():
    result = run_script("victims_hts")
    assert result.returncode == 2
    assert "Unknown run: victims_hts" in result.stderr


def test_a_run_that_stops_before_the_end_of_the_stream_fails(tmp_path):
    project, env = fake_project(tmp_path, last_instance=2)
    result = run_script("victims_nochange", cwd=project, env=env)
    assert result.returncode == 1
    assert "FAILED: results/victims/victims_nochange.txt" in result.stderr


def test_a_run_that_reaches_the_end_of_the_stream_passes(tmp_path):
    project, env = fake_project(tmp_path, last_instance=3)
    result = run_script("victims_nochange", cwd=project, env=env)
    assert result.returncode == 0, result.stderr
    assert (project / "results" / "victims" / "victims_nochange.txt").read_text().splitlines()[-1] == "3.0,3"
