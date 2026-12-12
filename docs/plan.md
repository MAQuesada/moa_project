# Final project · Madrid accidents as a stream · Implementation plan

> **For agents:** REQUIRED SUB-SKILL: superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to run this plan task by task. The steps use checkboxes (`- [ ]`) for tracking.

**Goal:** build the Madrid accident stream (2019 to September 2026), analyse it in MOA and deliver it as a notebook with its report. The analysis has three parts: prequential classification (with victims and KSI), change detection and hotspot clustering.

**Architecture:**

- Python (pandas) downloads the CSVs from the portal and builds one table with one row per accident, in temporal order. Four ARFF files come out of that table.
- A bash script launches all the MOA tasks with the 2024.07.0 binary and leaves the outputs in `results/`.
- A small Java class uses the MOA API to dump the micro-clusters every given number of accidents.
- The notebook reads the results, attaches a date to each sample and plots.

**Stack:** MOA 2024.07.0 (binary in `../moa-release-2024.07.0/lib`), Java 21 (`openjdk@21`, already installed) and Python 3.13 with uv (pandas, matplotlib, ipykernel, nbconvert, pytest).

**Spec:** [proposal.md](proposal.md), which collects the proposal from the forum and the professor's reply of 23-Nov-2026.

## Global constraints

- **Period:** from 2019-01-01 to 2026-09-30. September is the last published month (file of 5-Nov-2026). 2010–2018 is out of scope: the professor rules it out "in principle", so it is only recovered if there is time left at the end.
- **Instance:** one instance is one accident (`num_expediente`), in order of `fecha` + `hora`. Ties are ordered by `num_expediente`.
- **Labels:**
  - `has_victims` = any person involved with `cod_lesividad` ∈ {1, 2, 3, 4, 5, 6, 7}.
  - `is_ksi` = any person involved with `cod_lesividad` 3 or 4.
  - Codes 14, empty/`NULL` and 77 do not count as a victim.
- **Attributes:** only those known at the time of the call, and no others:
  - `hour_band` (night 0–6, morning 7–14, afternoon 15–20, evening 21–23), `weekday`, `month`, `district`, `accident_type`, `weather`, `n_persons`.
  - The vehicle flags: `involves_pedestrian`, `involves_bicycle`, `involves_motorcycle`, `involves_moped`, `involves_pmv`, `involves_bus`, `involves_truck`.
  - `alcohol_any` is only used in the extra experiment: the test is done on site, after the call.
- **Categories:** the same groupings as the Visual Data EDA (`../../Visual Data analisis/visual-eda-copilot/notebooks/madrid_traffic_accidents_eda.ipynb`):
  - Cell 3: `norm`, `read_raw`.
  - Cell 5: `SEVERITY`, `ACCIDENT_TYPE`, `WEATHER`, `map_accident_type`, `map_vehicle`, `parse_coordinate`, `MADRID_BBOX_UTM`.
  - Cell 10: `involves_*`, which only counts drivers and passengers.
- **Unknowns as missing:** an `unknown` in `district`, `accident_type` or `weather` is written in the ARFF as `?` (missing value), not as a category.
  - Reason, measured on 2026-12-08: with unknown weather only 3 % of the accidents have victims (n = 19346), against ~50 % for the rest. It reflects how the report is filled in, not something known at the time of the call.
  - As a category it raised the HT Kappa on `victims` from 53.53 to 56.32 without the model knowing anything else.
- **Coordinates:** in km (UTM / 1000). A 0 or a value outside `MADRID_BBOX_UTM` counts as no coordinates.
- **MOA:** the binary is used, without Maven. The ARFF paths inside the tasks are relative to `final_project/`, because MOA splits the task on spaces and the absolute path has spaces.
- **Language:**
  - Code, file names, comments and logs, in English.
  - The notebook and the report, in Spanish, in the impersonal form and a casual tone.
  - Numbers with 2 decimals at most, decimal point and no thousands separator.
- **Installations:** everything that gets installed is noted in `../INSTALACIONES.md`, with how to remove it.
- **Git:** the folder is a git repository. When each task is finished a commit is proposed, and it is made when the user asks for it.

## Review Focus

1. **Repeated expediente in two yearly files.** The 2019 file contains `2018S…` expedientes. Each accident must appear only once, with its earliest date-time. Test in Task 2.
2. **Persons involved in one accident with a different time or district.** The data is taken from the row with the earliest date-time, not from the first one that appears in the file. Test in Task 2.
3. **A category that only appears at the end of the stream** (for example, a new weather text in 2026). It must be declared in the ARFF header; otherwise MOA stops halfway through the stream. Test in Task 3.
4. **Launching `experiments.sh` from another folder.** It must give the same result as launching it from its own. Verification step in Task 4.
5. **Reading the wrong class column in the per-class metrics.** `yes` is class 1 because the header declares `{no,yes}`. Test in Task 5.

## File structure

```text
final_project/
  pyproject.toml, uv.lock          environment (uv)
  README.md                        how to reproduce from scratch
  docs/proposal.md                 spec
  docs/plan.md                     this plan
  src/download_data.py             portal CSVs 2019-2026 -> data/raw/<year>/accidents.csv + manifest
  src/accident_features.py         raw persons -> one row per accident (mappings, labels, order)
  src/build_streams.py             accidents -> data/streams/*.arff + *_index.csv
  src/moa_results.py               read MOA outputs, attach dates, per-class metrics
  src/hotspots.py                  match micro-clusters between snapshots
  java/HotspotSnapshots.java       MOA API: dump micro-clusters every N instances
  experiments.sh                   every MOA run -> results/
  tests/                           pytest
  final_project.ipynb              analysis notebook (deliverable)
  report.md -> report.pdf          report (deliverable)
  data/  results/  figures/  classes/   generated
```

## Split between the two

- **First, Tasks 1 to 3:** together, or a single person. Everything else depends on them.
- **Then, in parallel:**
  - Person A: Tasks 4, 5 and 6 (supervised part and changes).
  - Person B: Tasks 7 and 8 (clustering).
- **At the end, Task 9:** together.

---

### Task 1: Environment and download of 2019–2026

**Files:**
- Create: `pyproject.toml`, `src/download_data.py`, `README.md`
- Modify: `../INSTALACIONES.md`

**Interfaces:**
- Produces: `data/raw/<year>/accidents.csv` for 2019…2026, exactly as they come from the portal, and `data/raw/manifest.csv` (`year, url, bytes, downloaded_at`).

- [ ] **Step 1:** in `final_project/`, run `uv init --bare`, `uv add pandas matplotlib ipykernel nbconvert` and `uv add --dev pytest`. Note in `INSTALACIONES.md` the `.venv` with its size and that it is removed with `rm -rf final_project/.venv`.
- [ ] **Step 2:** implement `download_accidents(years: list[int], raw_dir: Path) -> pd.DataFrame`, which returns the manifest.
  - It queries the CKAN `https://datos.madrid.es/api/3/action/package_show?id=300228-0-accidentes-trafico-detalle`.
  - For each year, it picks the resource with `format == "CSV"` and `description == f"Accidentes de tráfico {year}"`.
  - It can start from `fetch_package` in `visual-eda-copilot/src/download_data.py`.
  - CLI: `uv run python src/download_data.py --years 2019-2026`.
- [ ] **Step 3:** run it and check:
  - 8 files are produced.
  - Data rows without the header: 2019 = 51811 and 2020 = 32433 (measured on 2026-10-19).
  - The 2026 one is `accidentes-trafico-pmm-septiembre-2026.csv`.

### Task 2: Table per accident

**Files:**
- Create: `src/accident_features.py`, `tests/test_accident_features.py`

**Interfaces:**
- Consumes: `data/raw/<year>/accidents.csv`
- Produces:
  - `read_raw_year(path: Path) -> pd.DataFrame`: everything as `str`, with the column names normalised as in `read_raw` of the EDA.
  - `build_accidents(persons: pd.DataFrame) -> pd.DataFrame`: one row per accident, sorted by `timestamp` and then `accident_id`. Columns: `accident_id, timestamp, hour_band, weekday, month, district, accident_type, weather, n_persons, involves_pedestrian, involves_bicycle, involves_motorcycle, involves_moped, involves_pmv, involves_bus, involves_truck, alcohol_any, x_km, y_km, has_victims, is_ksi`.
  - `load_accidents(raw_dir: Path, years: range) -> pd.DataFrame`: reads, concatenates, builds and filters from 2019-01-01 to 2026-09-30.

- [ ] **Step 1:** write the tests. Each one starts from a small DataFrame in raw format, created with a `make_persons(**columns)` helper inside the test file itself.

```python
def test_victim_labels_follow_injury_codes():
    acc = build_accidents(make_persons(cod_lesividad=["1", "7", "3", "4", "14", "NULL", "77"]))  # one accident each
    assert acc["has_victims"].tolist() == [True, True, True, True, False, False, False]
    assert acc["is_ksi"].tolist() == [False, False, True, True, False, False, False]

def test_one_row_per_accident_counts_persons():          # 3 persons, same expediente -> 1 row, n_persons == 3
def test_rows_sorted_by_timestamp_then_id():             # "23:00:00" and "9:10:00" same day -> 9:10 first
def test_duplicate_expediente_across_files_kept_once():  # same id in 2019 and 2020 files -> 1 row, earliest timestamp
def test_conflicting_rows_take_earliest_timestamp():     # district and hour_band come from the earliest person row
def test_involves_flags_ignore_pedestrians():            # pedestrian with tipo_vehiculo "Bicicleta" -> involves_bicycle False, involves_pedestrian True
def test_coordinates_in_km_and_outliers_missing():       # "440068,5" -> 440.0685; "0" -> NaN
```

- [ ] **Step 2:** run `uv run pytest tests/test_accident_features.py -q`. Expected: FAIL, because the module does not exist.
- [ ] **Step 3:** implement by copying the mappings from cells 3, 5 and 10 of the EDA. An empty weather or "Se desconoce" becomes `unknown`, and so does an empty district.
- [ ] **Step 4:** run `uv run pytest tests/test_accident_features.py -q`. Expected: PASS.
- [ ] **Step 5:** compare against the EDA, which is the baseline. For 2021–2025, the accidents per year and the `has_victims` rate must match `visual-eda-copilot/data/processed/accidents_2021_2026.csv.gz`: exact counts and rates to 3 decimals.
  - If there is any difference, it is explained before going on.
  - Expected total: around 153600 accidents. They are 21934 in 2019, 14172 in 2020 and 117540 from 2021 to September 2026, measured on 2026-12-08.

### Task 3: ARFF for MOA

**Files:**
- Create: `src/build_streams.py`, `tests/test_build_streams.py`

**Interfaces:**
- Consumes: `load_accidents` (Task 2)
- Produces:
  - `write_arff(frame: pd.DataFrame, path: Path, relation: str, nominal_domains: dict[str, list[str]], class_column: str | None) -> None`
  - `read_arff_header(path: Path) -> ArffHeader`, with `ArffHeader` as a dataclass of `attributes: list[str]` and `domains: dict[str, list[str]]` (nominal ones only). The tests use it.
  - In `data/streams/`:
    - The ARFF files `victims.arff`, `ksi.arff`, `victims_alcohol.arff` and `coordinates.arff`.
    - The index `stream_index.csv` (`row, accident_id, timestamp`), which is valid for the first three ARFF files.
    - The index `coordinates_index.csv`, for the fourth.
  - Encoding:
    - `n_persons` is numeric; the rest are nominal.
    - Booleans go as `{no,yes}`.
    - The class is the last attribute, also `{no,yes}`.
    - `coordinates.arff` has `x_km, y_km` and a constant class `class {all}`, and only the rows with coordinates.
      - The class is needed because `EvaluateClustering` requires a nominal class: without it, it fails with `Class attribute 'y_km' is not nominal!`.
      - A constant changes neither the silhouette nor the SSQ.
    - The `unknown` values of `district`, `accident_type` and `weather` go as `?` (see "Unknowns as missing").
  - CLI: `uv run python src/build_streams.py`

- [ ] **Step 1:** write the tests.

```python
def test_header_declares_every_value_in_data():         # a value present only in the last rows is declared
def test_victims_arff_has_no_label_or_outcome_columns():
    header = read_arff_header(streams_dir / "victims.arff")
    assert not {"n_victims", "n_ksi", "worst_severity", "is_ksi", "alcohol_any"} & set(header.attributes)
    assert header.attributes[-1] == "has_victims"
    assert header.domains["has_victims"] == ["no", "yes"]
def test_ksi_arff_excludes_has_victims():
def test_rows_follow_timestamp_order():
def test_coordinates_index_matches_arff_rows():          # same row count, same order
```

- [ ] **Step 2:** run `uv run pytest tests/test_build_streams.py -q`. Expected: FAIL.
- [ ] **Step 3:** implement `write_arff`, the four files and their indexes.
- [ ] **Step 4:** run `uv run pytest -q`. Expected: PASS, including those of Task 2.
- [ ] **Step 5:** check that MOA reads the whole file. From `final_project/`:

  ```bash
  java -cp "../moa-release-2024.07.0/lib/*" moa.DoTask "EvaluatePrequential -l functions.MajorityClass -s (ArffFileStream -f data/streams/victims.arff) -f 10000"
  ```

  Expected: in the last row, `learning evaluation instances` equals the number of rows of `stream_index.csv`, and the accuracy is around 55 %.

### Task 4: Supervised experiments in MOA

**Files:**
- Create: `experiments.sh`

**Interfaces:**
- Consumes: `data/streams/*.arff`
- Produces, with `<target>` ∈ {`victims`, `ksi`, `victims_alcohol`}:
  - `results/<target>/<run>.txt`: the `TASK: …` line followed by MOA's CSV output.
  - `results/<target>/<run>_predictions.csv`: what the `-o` option writes.

The pattern is that of `session7/lab7_experiments.sh`: `add_run NAME LEARNER` and `run_moa`, it keeps the results that already exist and accepts run names as arguments. There are three differences:

- `cd "$SCRIPT_DIR"` is done before calling MOA, so that the relative paths work.
- The MOA folder comes from the variable `MOA_HOME`, which defaults to `../moa-release-2024.07.0`. This way the teammate can have it somewhere else.
- Java is launched with `-javaagent:$MOA_HOME/lib/sizeofag-1.1.0.jar`. Without it, `model serialized size (bytes)` and `model cost (RAM-Hours)` come out as 0 (measured on 2026-12-08).

The task is the same in all the runs:

```text
EvaluatePrequential -l <learner> -s (ArffFileStream -f data/streams/<target>.arff)
  -e (WindowClassificationPerformanceEvaluator -w 1000 -p -r -f) -f 500
  -o results/<target>/<run>_predictions.csv
```

A window of 1000 accidents is about 2–3 weeks, and one sample every 500 is roughly every 9 days. The options `-p -r -f` add precision, recall and F1 per class; they are checked in MOA 2024.07.0.

| Group | Learners | Targets |
|---|---|---|
| Baselines | `functions.NoChange`, `functions.MajorityClass` | victims, ksi |
| Models | `bayes.NaiveBayes`, `trees.HoeffdingTree`, `trees.HoeffdingAdaptiveTree`, `meta.AdaptiveRandomForest`, `meta.LeveragingBag` | victims, ksi |
| Detectors | `(drift.SingleClassifierDrift -l <NB or HT> -d <ADWINChangeDetector, DDM or PageHinkleyDM>)`: 6 combinations | victims, ksi |
| Imbalanced class | `meta.imbalanced.OnlineUnderOverBagging`, `meta.imbalanced.OnlineSMOTEBagging` | ksi |
| Extra variable | `trees.HoeffdingTree`, `meta.AdaptiveRandomForest` | victims_alcohol |

In total there are 30 runs. Each one is called `<target>_<learner>`, for example `victims_majority`, `ksi_ht` or `ksi_scd_ht_ddm`. MOA is deterministic with the default seeds, so one run per configuration is enough, as in the labs.

**Memory (added on 2026-12-09, after the review of Tasks 4–5).** With Java 21, the `sizeofag` agent does not see inside the objects of `java.util` and `java.lang`, and the model size comes out 4 to 36 times smaller. With `--add-opens java.base/java.util=ALL-UNNAMED --add-opens java.base/java.lang=ALL-UNNAMED` it measures correctly. The problem is that measuring a large ensemble every 500 accidents costs more than training it, and MOA adds that to the time: ARF on `victims` goes from 663 to 8252 s of CPU, with the same predictions. For that reason there is a second group, `<run>_memory`, with the same 30 configurations, `--add-opens`, `BasicClassificationPerformanceEvaluator` and one sample every 10000 accidents, which leaves the size in `results/memory/<run>.txt`. The supervised runs stay without `--add-opens`: they give the time and the metrics, and their size column is not used.

- [ ] **Step 1:** write `experiments.sh` with those 30 runs.
- [ ] **Step 2:** launch one run from another folder, for example `cd ~ && ".../final_project/experiments.sh" victims_majority`. Expected: the same `.txt` as launching it from `final_project/`.
- [ ] **Step 3:** launch all of them. Check two things in each `.txt`: that it has the header `learning evaluation instances` and that its last row reaches the number of rows of the ARFF. Note the total time.
- [ ] **Step 4:** note the format of the `-o` lines (columns and separator) and the exact names of the per-class columns that MOA prints. Task 5 fixes them as constants.

### Task 5: Reading results with dates

**Files:**
- Create: `src/moa_results.py`, `tests/test_moa_results.py`

**Interfaces:**
- Consumes: `results/**`, `data/streams/stream_index.csv`
- Produces:
  - `read_moa_output(path: Path) -> pd.DataFrame`: skips the `TASK:` line, the banner and MOA's warnings, and leaves the columns as they are.
  - `attach_dates(samples: pd.DataFrame, index: pd.DataFrame) -> pd.DataFrame`: adds to each sample the `timestamp` of the instance number `learning evaluation instances`.
  - `change_dates(samples: pd.DataFrame, column: str = "Change detected") -> pd.DataFrame`: returns the samples with a value > 0, with `timestamp, n_changes`.
    - Careful: in MOA that column counts the changes within each sampling interval, it is not a cumulative count. It can be seen in `session7/results/ex4_scd_nb.txt`, n = 200 samples.
  - `class_metric(samples: pd.DataFrame, metric: str, class_index: int) -> pd.Series`: `metric` ∈ {`Precision`, `Recall`, `F1 Score`}.
    - It reads the column `f"{metric} for class {class_index} (percent)"`, which is the exact name that MOA prints, for example `F1 Score for class 1 (percent)`.
    - MOA writes `?` when the metric is not defined (no positives in the window), so it is read with `na_values="?"`.
    - `learning evaluation instances` comes out as `153646.0`: it has to be converted to an integer before looking it up in the index.
  - `read_predictions(path: Path) -> pd.DataFrame` with `predicted, actual`.

- [ ] **Step 1:** write the tests. The test MOA texts are real lines copied from `session7/results/ex4_scd_nb.txt` and from an output of Task 4.

```python
def test_reader_skips_task_line_banner_and_warnings():
def test_attach_dates_maps_instance_count_to_timestamp():  # sample at 500 -> timestamp of row 500 of the index
def test_change_dates_keeps_only_positive_counts():        # [0, 7, 1, 0, 2] -> 3 rows, n_changes [7, 1, 2]
def test_class_metric_reads_yes_column():                  # class_index=1 picks the column for "yes", not "no"
def test_read_predictions_parses_moa_format():
```

- [ ] **Step 2:** run `uv run pytest tests/test_moa_results.py -q`. Expected: FAIL.
- [ ] **Step 3:** implement.
- [ ] **Step 4:** run `uv run pytest -q`. Expected: PASS.

### Task 6: Notebook, supervised part and changes

**Files:**
- Create: `final_project.ipynb` (sections 1 to 6), `figures/`

**Interfaces:**
- Consumes: `src/moa_results.py`, `results/{victims,ksi,victims_alcohol}/`, `data/streams/stream_index.csv`

The reference events are drawn as shaded bands in every figure with a date axis:

- State of alarm: from 2020-03-14 to 2020-06-21.
- Filomena: from 2021-01-08 to 2021-01-10.

Sections:

1. **Basic concepts.** Prequential evaluation and window; accuracy versus Kappa, temporal Kappa and Kappa M; ADWIN, DDM and Page-Hinkley; what `SingleClassifierDrift` does; how HAT and ARF adapt internally; why the imbalanced class changes the way of measuring.
2. **Data and preprocessing.**
   - From persons to accidents.
   - Why alcohol is left out.
   - The comparison table with the EDA (Task 2, step 5).
   - The unknown-weather artifact: why it goes as a missing value and how much it inflated the Kappa.
   - The rate of victims and of bikes per year: it is the gradual change of the proposal.
3. **With victims.**
   - Final table per learner: accuracy, Kappa, temporal Kappa, time and memory.
   - Windowed Kappa over time, with a date axis.
4. **KSI.**
   - The same table, plus recall, precision and F1 of the `yes` class.
   - `MajorityClass` as an example that accuracy misleads: around 97 %, with Kappa 0.
   - What the two learners for imbalanced class contribute.
5. **Changes.**
   - Dates on which each detector fires with each learner, against the events.
   - Which detector sees the lockdown first.
   - How many alarms it gives outside 2020.
   - Whether the learner that reacts recovers Kappa earlier than the one that does not react.
6. **Extra variable.** Kappa with and without `alcohol_any`, with HT and with ARF.

**Detectors on the label (added on 2026-12-09).** In `victims` no `SingleClassifierDrift` fires in the whole stream: during the lockdown the classifier error goes down, and MOA's detectors only warn when the error goes up. For section 5 it was decided to explain it with a figure of 2019–2021 (accidents per day, victim rate and monthly error) and, in addition, to run the same detectors on the label:

- `java/LabelDetectors.java` reads an ARFF with `ArffFileStream` and feeds `ADWINChangeDetector`, `DDM` and `PageHinkleyDM`, with their default configuration, the label `y` (to see whether the rate of "yes" goes up) and `1 − y` (to see whether it goes down).
- It writes `detector,direction,row` in `results/drift/<target>_labels.csv`. `experiments.sh` compiles it into `classes/` and launches it with the runs `victims_labels` and `ksi_labels`.
- `src/moa_results.py` adds `read_label_detections(path, index)`, which attaches the date to each detection, and `period_means(values, index, freq)`, for the weekly or monthly means.

- [ ] **Step 1:** write sections 1 to 6.
- [ ] **Step 2:** run `uv run jupyter nbconvert --to notebook --execute --inplace final_project.ipynb`. Expected: it finishes without errors and the figures end up in `figures/`.

### Task 7: Clustering with metrics in MOA

**Files:**
- Modify: `experiments.sh` (group `clustering`)

**Interfaces:**
- Consumes: `data/streams/coordinates.arff`
- Produces: `results/clustering/<run>.csv`

The task is this:

```text
EvaluateClustering -l <clusterer> -s (FileStream -f data/streams/coordinates.arff) -i -1 -q -h -d results/clustering/<run>.csv
```

This is how SSQ and silhouette are measured. They are internal metrics, because there is no reference class.

Three things measured on 2026-12-08:

- **No `-c`.** The constant class is the last attribute, which is what `FileStream` takes by default.
- **CluStream goes with `-M`**, to evaluate the micro-clusters.
  - Without `-M`, MOA runs k-means on them with k equal to the number of classes, which is 1. The silhouette comes out as 1.0 in every row, and it means nothing.
  - With `-M`, the SSQ goes from 284 to 396 and the silhouette is around 0.70.
- **The output file** has the format `Nr;Event;SSQ;SilhCoeff;`: separated by `;`, with a trailing `;`.
  - There is one row every 1000 instances (the `-h` of `FileStream`), so 153 rows come out for 153605 accidents.
  - The last 605 instances are not evaluated.
  - The output is only in that file: redirecting with `>` does not work.

The clusterers are `clustream.Clustream` and `denstream.WithDBSCAN`:

- **First pass:** with the default values.
- **Second pass:** with two adjustments.
  - The CluStream horizon, so that it covers about 3 months of accidents (≈ 5000 instances).
  - The DenStream radius (`epsilon`), at 0.3 km, because the coordinates are in km.
- Before launching the second pass, get the exact option names with `jshell`, using `new moa.clusterers.clustream.Clustream().getOptions().getHelpString()`. It is the same thing that was done for `EvaluateClustering` on 2026-12-08.

- [ ] **Step 1:** add the 4 runs, 2 clusterers by 2 configurations.
- [ ] **Step 2:** launch them. Check that each CSV has the columns `SSQ` and `SilhCoeff` and 153 rows (153605 // 1000).
  - With the default values, DenStream gives `Infinity` in the SSQ of some rows and silhouette 1.0 in 31 of 153. It is commented on in the notebook.

### Task 8: Hotspots over time, with the MOA API

**Files:**
- Create: `java/HotspotSnapshots.java`, `src/hotspots.py`, `tests/test_hotspots.py`
- Modify: `experiments.sh` (compile and launch), `final_project.ipynb` (section 7)

**Interfaces:**
- Consumes: `data/streams/coordinates.arff`, `data/streams/coordinates_index.csv`
- Produces:
  - The Java class:
    - Usage: `java -cp "classes:../moa-release-2024.07.0/lib/*" HotspotSnapshots <arff> "<clusterer cli>" <every> <out.csv>`.
    - It writes the CSV `snapshot, instances, cluster, x_km, y_km, radius_km, weight` with the micro-clusters from `getMicroClusteringResult()` every `<every>` instances.
    - Before training, each instance loses the constant class with `inst.deleteAttributeAt(inst.classIndex())`, as `BatchCmd` does.
      - Otherwise, CluStream takes 3 dimensions (`Clustream.java:80`) and the radius comes out shrunk to 2/3.
    - It creates the clusterer with `ClassOption.cliStringToObject(cli, Clusterer.class, null)`, so the same strings as in Task 7 are used.
    - It is compiled with `javac -cp "../moa-release-2024.07.0/lib/*" -d classes java/HotspotSnapshots.java`, as in `session5/lab5_experiments.sh`.
  - `match_snapshots(previous: pd.DataFrame, current: pd.DataFrame, max_distance_km: float = 0.5) -> pd.DataFrame`.
    - Each cluster of `current` comes out as `persists` or `new`.
    - Those of `previous` left without a partner come out as `gone`.
    - The matching is 1 to 1, from the closest pair to the farthest.
  - The runs are CluStream and DenStream with their second configuration from Task 7, with `every = 2000` (about 5 weeks).

- [ ] **Step 1:** write the tests.

```python
def test_identical_centres_persist():
def test_centre_moved_600m_is_new_and_old_is_gone():   # max_distance_km=0.5
def test_matching_is_one_to_one():                       # two current near one previous -> one persists, one new
```

- [ ] **Step 2:** run `uv run pytest tests/test_hotspots.py -q`. Expected: FAIL.
- [ ] **Step 3:** implement `match_snapshots`.
- [ ] **Step 4:** run `uv run pytest -q`. Expected: PASS.
- [ ] **Step 5:** write `HotspotSnapshots.java`, compile it and launch it from `experiments.sh`. Expected: one CSV per clusterer, with `instances` growing by 2000 each time.
- [ ] **Step 6:** write section 7 of the notebook:
  - Maps of the centres, with the point size according to the weight, in 4 cuts: January 2020, April 2020, January 2023 and September 2026.
  - Series of the number of micro-clusters and of the new and disappeared ones at each cut, with the event bands.
  - The 10 hotspots with the most weight in the last cut, with the district that repeats the most among the accidents within their radius.
  - Comparison of CluStream and DenStream with SSQ and silhouette (Task 7).

### Task 9: Conclusions and delivery

**Files:**
- Modify: `final_project.ipynb` (section 8), `README.md`
- Create: `report.md` and `report.pdf`

- [ ] **Step 1:** write section 8 of the notebook, on conclusions and limitations:
  - The categories of 2019–2020 versus those from 2021 onwards.
  - There is no real exposure: traffic intensity is missing.
  - The weather is unknown in 12–13 % of the accidents.
  - There are few positive KSI.
  - 2010–2018 stays as an option, as the professor said.
- [ ] **Step 2:** write `report.md` from the notebook and convert it to PDF with the `md-to-pdf` skill.
- [ ] **Step 3:** write in `README.md` how to reproduce everything from scratch: `uv sync`, download, `build_streams`, `experiments.sh` and notebook.
- [ ] **Step 4:** reproduce from a clean state. Delete `data/`, `results/`, `figures/` and `classes/` and repeat the steps of the README. Expected: the same figures in the notebook.
