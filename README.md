# Madrid traffic accidents as a stream with real changes

Final project of the Online Learning course (Aprendizaje Online, group 4). The traffic accidents of Madrid from 2019 to September 2026 are treated as a data stream in MOA:

- **Prequential classification:** will the accident have victims? Will anybody be killed or seriously injured (KSI)?
- **Change detection:** the 2020 lockdown and the gradual changes.
- **Stream clustering of accident hotspots.**

The delivery report is [report.md](report.md), also as [report.pdf](report.pdf), and the full analysis is in `final_project.ipynb`. Both are written in Spanish, the language of the course; code, comments and the rest of the documentation are in English. The approved proposal is in [docs/proposal.md](docs/proposal.md) (kept in Spanish, as it was posted and answered in the course forum) and the work plan in [docs/plan.md](docs/plan.md).

## What the computer needs before starting

| What | Version | What for | How to check |
| --- | --- | --- | --- |
| [git](https://git-scm.com) | any recent one | clone and version | `git --version` |
| [uv](https://docs.astral.sh/uv/getting-started/installation/) | recent (tested with 0.11) | creates the environment with Python 3.13 (pinned in `.python-version`) and installs the libraries of `uv.lock`; if Python 3.13 is missing, it downloads it | `uv --version` |
| Java **JDK** (the JRE is not enough: `javac` is needed) | 21 or later | run MOA and compile the Java classes of the project | `java -version` and `javac -version` |
| bash | the system one | the experiment script (`experiments.sh`) | `bash --version` |
| MOA | 2024.07.0, the binary release ([67 MB zip](https://github.com/Waikato/moa/releases/download/2024.07.0/moa-release-2024.07.0-bin.zip)) | the experiments | `ls ../moa-release-2024.07.0/lib/moa.jar` |
| Internet connection | — | download the data from [datos.madrid.es](https://datos.madrid.es/dataset/300228-0-accidentes-trafico-detalle) | — |

**Where MOA goes.** The zip is unpacked **next to** this folder, not inside it:

```text
aprendizaje online/
  moa-release-2024.07.0/   <- MOA binary (bin/, lib/, ...)
  final_project/           <- this repository
```

**How to install Java:**

- **macOS (Homebrew):** `brew install openjdk@21`. This version is not linked into the `PATH` on its own, so add these two lines to `~/.zshrc` and open a new terminal:

  ```bash
  export JAVA_HOME="$(brew --prefix openjdk@21)/libexec/openjdk.jdk/Contents/Home"
  export PATH="$JAVA_HOME/bin:$PATH"
  ```

- **Linux (Debian/Ubuntu):** `sudo apt install openjdk-21-jdk`.
- **Windows:** use [WSL 2](https://learn.microsoft.com/windows/wsl/install) with Ubuntu and follow the Linux steps inside WSL. The scripts are bash, and the Java classpath uses `:`, which would be `;` on native Windows.

**Disk space:** about 215 MB for the Python environment (`.venv/`) and about 70 MB for the downloaded data (`data/raw/`).

Paths with spaces are not a problem: every command uses paths relative to this folder.

## Getting started

From this folder:

```bash
uv sync                                            # create .venv with the exact versions in uv.lock
uv run python src/download_data.py --years 2019-2026   # data/raw/<year>/accidents.csv + manifest.csv
uv run python src/build_streams.py                # data/streams/*.arff + index files (153646 accidents)
uv run pytest -q                                   # tests (the Java ones are skipped without MOA or javac)
./experiments.sh                                   # MOA runs -> results/ (only the missing ones; see below)
uv run jupyter nbconvert --to notebook --execute --inplace final_project.ipynb   # notebook + figures/
```

**Experiments.** `experiments.sh` launches five groups of runs:

- **Supervised** (30): each one leaves in `results/<target>/` the file `<run>.txt` with the samples and `<run>_predictions.csv` with the prediction for every accident. The metrics and the CPU time come from here.
- **Memory** (`<run>_memory`, another 30): the same configurations, measuring the model size every 10000 accidents, in `results/memory/`. They are separate because, with Java 21, measuring the model properly requires `--add-opens`, and measuring a large ensemble every 500 accidents costs more than training it: MOA would add that cost to the time.
- **Detectors on the label** (`victims_labels`, `ksi_labels`): they compile `java/LabelDetectors.java` into `classes/` and write to `results/drift/` where ADWIN, DDM and Page-Hinkley fire. They take seconds.
- **Clustering** (`clustream_default`, `clustream_horizon5000`, `denstream_default`, `denstream_eps03`): `EvaluateClustering` on the accident coordinates, with the SSQ, the silhouette and the number of clusters every 1000 accidents, in `results/clustering/`. They take seconds.
- **Hotspots** (`clustream_hotspots`, `denstream_hotspots`): they compile `java/HotspotSnapshots.java` into `classes/` and save in `results/hotspots/` the micro-clusters of CluStream and DenStream (centre, radius and weight) every 2000 accidents. They take seconds.

More details:

- `results/` is versioned, so the runs do not need to be repeated. The script skips the ones that already have a result.
- To repeat one run: `./experiments.sh victims_ht` (or `victims_ht_memory`, `victims_labels`). A name that does not exist stops the script with an error before anything is launched. A repeated run deletes its previous result first; if it fails, `git restore results/` brings back the versioned one.
- The supervised runs take about 70 minutes in total (measured on 2026-12-08). Five of them take almost all that time: SMOTE Bagging (24 min), Under-Over Bagging (17 min) and the three Adaptive Random Forest runs (11 min each). The rest take seconds. The memory runs take about 170 more minutes (measured on 2026-12-09), 100 of them in SMOTE Bagging.
- The memory runs need a lot of RAM: they are launched with a 24 GB heap, because measuring the 1000 trees of SMOTE Bagging does not fit in the default 9 GB. On a computer with less memory: `MEMORY_HEAP=12g ./experiments.sh`, and if one of them fails, its results are already in `results/memory/`.
- The supervised runs use Java's default heap (a quarter of the RAM). If one fails for lack of memory: `SUPERVISED_HEAP=8g ./experiments.sh <run>`.
- MOA exits successfully even when its task fails, so the script checks every output: if a run does not reach the last accident of the stream, it prints `FAILED` and, once the other runs are done, exits with an error.
- If MOA is not next to the repository: `MOA_HOME=/path/to/moa-release-2024.07.0 ./experiments.sh`. A relative path is taken from this folder.

**Notebook.** `final_project.ipynb` reads `results/` and `data/streams/`, does not launch MOA, and saves the figures in `figures/`. The command above runs it end to end from the terminal in about 10 seconds (measured on 2026-12-09); to read it, any notebook viewer can open the `.ipynb`. Section 2 compares the accident table with the exploratory analysis made with the same data in another course of the master, which needs that project at `../../Visual Data analisis/visual-eda-copilot/`; without it, that cell says so and the rest of the notebook does not change.

`data/` is not versioned: it is rebuilt with the commands above. The streams are written to `data/streams/`. There are three classification ARFF files (`victims`, `ksi` and `victims_alcohol`) and one with the coordinates for clustering, each with an index that gives the date of every instance. The 2026 file on the portal changes every month, so the stream is cut on 2026-09-30 to keep the results reproducible.

## Status

| Task of the plan | Status |
| --- | --- |
| 1. Environment and download of 2019–2026 | Done |
| 2. One row per accident | Done: matches the exploratory analysis of the other course for 2021–2026 |
| 3. ARFF files for MOA | Done: MOA reads the 153646 accidents |
| 4. Supervised experiments in MOA | Done: 30 runs in `results/`, all of them reach 153646 instances |
| 5. Reading the results with dates | Done: `src/moa_results.py` |
| 6. Notebook, supervised part and changes | Done: sections 1–6 of `final_project.ipynb`, with the detectors also on the label |
| 7. Clustering with metrics in MOA | Done: 4 runs in `results/clustering/` |
| 8. Hotspots over time | Done: `java/HotspotSnapshots.java`, `src/hotspots.py` and section 7 of `final_project.ipynb` |
| 9. Conclusions and delivery | Done: `report.md`, `report.pdf` and section 8 of the notebook. A clean reproduction from empty `data/` and `results/` folders is still to be run |
