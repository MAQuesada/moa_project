#!/bin/bash
# Final project - MOA runs on the Madrid accident streams (data/streams/, built by src/build_streams.py).
#
# Supervised runs (Task 4): prequential evaluation over the whole stream, windowed evaluator of 1000
# accidents (~2-3 weeks) with per-class precision, recall and F1, a sample every 500 accidents (~9 days)
# and the predictions of every instance.
#
#   <target>_nochange, _majority         baselines
#   <target>_nb, _ht, _hat, _arf, _levbag  Naive Bayes, Hoeffding Tree, HAT, ARF, Leveraging Bagging
#   <target>_scd_<nb|ht>_<adwin|ddm|ph>  SingleClassifierDrift with ADWIN, DDM or Page-Hinkley
#   ksi_uobag, ksi_smotebag              learners for the imbalanced KSI class
#   victims_alcohol_ht, _arf             extra variable: alcohol_any
#
# Memory runs (<run>_memory): the same 30 configurations, measuring the model with the sizeof agent every
# 10000 accidents. They are separate because, under Java 9+, the agent only sees inside java.util/java.lang
# objects with --add-opens, and then measuring a large ensemble is far slower than training it: with a
# sample every 500 accidents, ARF on victims went from 663 to 8252 CPU seconds and MOA counts that time as
# evaluation time (measured 2026-12-09; the learning curves and predictions were identical). So the
# supervised runs give the time and the memory runs give the model size. Without --add-opens the size
# columns of the supervised runs are 4-36 times too small and are not used.
#
# Label detector runs (<target>_labels, Task 6): java/LabelDetectors.java feeds ADWIN, DDM and Page-Hinkley
# the class label instead of the classifier error.
#
# Clustering runs (Task 7): EvaluateClustering on the accident coordinates (km) with the internal metrics SSQ
# and silhouette, since there is no reference class, plus the general group (-g) for the number of clusters;
# its other columns compare against the constant class and are not used. FileStream evaluates every 1000
# instances, so each output has 153 rows for the 153605 accidents with coordinates; the last 605 are not
# evaluated.
#
#   clustream_default        CluStream with -M: without it the macro step is k-means with k = number of
#                            classes = 1, and the silhouette is 1.0 in every row
#   clustream_horizon5000    horizon of 5000 accidents (~3 months) instead of 1000
#   denstream_default        DenStream (WithDBSCAN) with its defaults: epsilon 0.02 assumes data scaled to 0-1
#   denstream_eps03          epsilon 0.3 km
#
# Hotspot runs (Task 8): java/HotspotSnapshots.java trains the two tuned clusterers and dumps their micro-clusters
# (centre, radius, weight) every 2000 accidents (~5 weeks), to follow the hotspots over time.
#
#   clustream_hotspots       clustream.Clustream -h 5000
#   denstream_hotspots       denstream.WithDBSCAN -e 0.3
#
# Every learner uses its default configuration, except in the two tuned clustering runs. MOA is deterministic
# with the default seeds, so each configuration is run once. Runs are sequential so that the CPU times are
# comparable.
#
# Outputs:
#   results/<target>/<run>.txt (TASK line + MOA's CSV) and results/<target>/<run>_predictions.csv
#   results/memory/<run>.txt
#   results/drift/<target>_labels.csv (+ .log)
#   results/clustering/<run>.csv (Nr;Event;...;numCluster;numClasses;SSQ;SilhCoeff;) + <run>.log (TASK line +
#   MOA's console)
#   results/hotspots/<run>.csv (snapshot,instances,cluster,x_km,y_km,radius_km,weight) + <run>.log
#
# Usage: ./experiments.sh [run ...]   (no names = every run; existing results are kept unless named; an unknown
# name stops the script with exit code 2)
# MOA_HOME points to the MOA 2024.07.0 binary (default: ../moa-release-2024.07.0 next to this folder; a relative
# path is taken from this folder). SUPERVISED_HEAP and MEMORY_HEAP set the Java heap of the supervised and memory runs.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MOA_HOME="${MOA_HOME:-$SCRIPT_DIR/../moa-release-2024.07.0}"
MOA_LIB="$MOA_HOME/lib"
# MOA splits the task string on spaces, so every path inside a task is relative to this folder.
cd "$SCRIPT_DIR"

EVALUATOR="(WindowClassificationPerformanceEvaluator -w 1000 -p -r -f)"
SAMPLE_FREQUENCY=500
MEMORY_SAMPLE_FREQUENCY=10000
JAVA_OPENS="--add-opens java.base/java.util=ALL-UNNAMED --add-opens java.base/java.lang=ALL-UNNAMED"
# The sizeof agent keeps every object it visits, so measuring the 1000 trees of the imbalanced learners needs a
# large heap: SMOTE Bagging ran out of the default 9 GB on 2026-12-09. MEMORY_HEAP overrides the 24g.
MEMORY_JAVA_OPTIONS="$JAVA_OPENS -Xmx${MEMORY_HEAP:-24g}"
# The supervised runs use Java's default heap (a quarter of the RAM) unless SUPERVISED_HEAP sets one, e.g. 8g.
SUPERVISED_JAVA_OPTIONS="${SUPERVISED_HEAP:+-Xmx$SUPERVISED_HEAP}"
declare -a FAILED=()

declare -a NAMES=() TARGETS=() LEARNERS=()
add_run() { TARGETS+=("$1"); NAMES+=("$2"); LEARNERS+=("$3"); }

for target in victims ksi; do
  add_run "$target" "${target}_nochange" "functions.NoChange"
  add_run "$target" "${target}_majority" "functions.MajorityClass"
  add_run "$target" "${target}_nb"       "bayes.NaiveBayes"
  add_run "$target" "${target}_ht"       "trees.HoeffdingTree"
  add_run "$target" "${target}_hat"      "trees.HoeffdingAdaptiveTree"
  add_run "$target" "${target}_arf"      "meta.AdaptiveRandomForest"
  add_run "$target" "${target}_levbag"   "meta.LeveragingBag"
  for base in nb ht; do
    [[ $base == nb ]] && base_learner="bayes.NaiveBayes" || base_learner="trees.HoeffdingTree"
    add_run "$target" "${target}_scd_${base}_adwin" "(drift.SingleClassifierDrift -l $base_learner -d ADWINChangeDetector)"
    add_run "$target" "${target}_scd_${base}_ddm"   "(drift.SingleClassifierDrift -l $base_learner -d DDM)"
    add_run "$target" "${target}_scd_${base}_ph"    "(drift.SingleClassifierDrift -l $base_learner -d PageHinkleyDM)"
  done
done
add_run ksi ksi_uobag    "meta.imbalanced.OnlineUnderOverBagging"
add_run ksi ksi_smotebag "meta.imbalanced.OnlineSMOTEBagging"
add_run victims_alcohol victims_alcohol_ht  "trees.HoeffdingTree"
add_run victims_alcohol victims_alcohol_arf "meta.AdaptiveRandomForest"

declare -a CLUSTERING_NAMES=() CLUSTERERS=()
add_clustering() { CLUSTERING_NAMES+=("$1"); CLUSTERERS+=("$2"); }
add_clustering clustream_default     "(clustream.Clustream -M)"
add_clustering clustream_horizon5000 "(clustream.Clustream -h 5000 -M)"
add_clustering denstream_default     "denstream.WithDBSCAN"
add_clustering denstream_eps03       "(denstream.WithDBSCAN -e 0.3)"
LABEL_NAMES=(victims_labels ksi_labels)
HOTSPOT_NAMES=(clustream_hotspots denstream_hotspots)

# A misspelt name would otherwise match nothing and the script would end without running anything.
KNOWN_NAMES=("${NAMES[@]}" "${LABEL_NAMES[@]}" "${CLUSTERING_NAMES[@]}" "${HOTSPOT_NAMES[@]}")
for name in "${NAMES[@]}"; do KNOWN_NAMES+=("${name}_memory"); done
for name in "$@"; do
  if [[ ! " ${KNOWN_NAMES[*]} " =~ " $name " ]]; then
    echo "Unknown run: $name (the run names are listed at the top of experiments.sh)" >&2
    exit 2
  fi
done

if [[ ! -f "$MOA_LIB/moa.jar" ]]; then
  echo "MOA not found in $MOA_HOME (set MOA_HOME to the moa-release-2024.07.0 folder)" >&2
  exit 1
fi
if [[ ! -f data/streams/stream_index.csv ]]; then
  echo "data/streams/ not found (build it with: uv run python src/build_streams.py)" >&2
  exit 1
fi
STREAM_LENGTH=$(( $(wc -l < data/streams/stream_index.csv) - 1 ))

# MOA exits with 0 even when the task fails, and a run that dies half way (out of memory, for instance) still has
# its first samples, so a run counts as done only if its last sample is the last instance of the stream.
finished() {
  local last
  last=$(tail -n 1 "$1" | cut -d, -f1)
  [[ "${last%.0}" == "$STREAM_LENGTH" ]]
}

run_moa() {
  local task="$1" output="$2" java_options="$3"
  echo "TASK: $task" > "$output"
  # shellcheck disable=SC2086  # the options are several words on purpose
  java $java_options -cp "$MOA_LIB/*" -javaagent:"$MOA_LIB/sizeofag-1.1.0.jar" moa.DoTask "$task" >> "$output" 2>&1 || true
  if ! finished "$output"; then
    echo "FAILED: $output does not reach instance $STREAM_LENGTH (the reason is at the end of the file)" >&2
    FAILED+=("$output")
  fi
}

selected=("$@")
wanted() { [[ ${#selected[@]} -eq 0 || " ${selected[*]} " =~ " $1 " ]]; }
# Without names on the command line an existing complete output is kept.
keep() { [[ ${#selected[@]} -eq 0 && -s "$1" ]] && grep -q "$2" "$1"; }
keep_finished() { [[ ${#selected[@]} -eq 0 && -s "$1" ]] && finished "$1"; }

for i in "${!NAMES[@]}"; do
  name="${NAMES[$i]}" target="${TARGETS[$i]}" learner="${LEARNERS[$i]}"
  stream="(ArffFileStream -f data/streams/$target.arff)"

  if wanted "$name"; then
    output="results/$target/$name.txt"
    predictions="results/$target/${name}_predictions.csv"
    if keep_finished "$output"; then
      echo "$name (kept)"
    else
      mkdir -p "results/$target"
      rm -f "$predictions"  # MOA appends to the prediction file
      echo "$name"
      run_moa "EvaluatePrequential -l $learner -s $stream -e $EVALUATOR -f $SAMPLE_FREQUENCY -o $predictions" "$output" \
        "$SUPERVISED_JAVA_OPTIONS"
    fi
  fi

  if wanted "${name}_memory"; then
    output="results/memory/$name.txt"
    if keep_finished "$output"; then
      echo "${name}_memory (kept)"
    else
      mkdir -p results/memory
      echo "${name}_memory"
      run_moa "EvaluatePrequential -l $learner -s $stream -e BasicClassificationPerformanceEvaluator -f $MEMORY_SAMPLE_FREQUENCY" "$output" "$MEMORY_JAVA_OPTIONS"
    fi
  fi
done

for name in "${LABEL_NAMES[@]}"; do
  target="${name%_labels}"
  wanted "$name" || continue
  output="results/drift/$name.csv"
  if keep "$output" "^detector,direction,row"; then
    echo "$name (kept)"
    continue
  fi
  mkdir -p classes results/drift
  javac -cp "$MOA_LIB/*" -d classes java/LabelDetectors.java
  echo "$name"
  java -cp "classes:$MOA_LIB/*" LabelDetectors "data/streams/$target.arff" "$output" 2> "results/drift/$name.log"
done

for i in "${!CLUSTERING_NAMES[@]}"; do
  name="${CLUSTERING_NAMES[$i]}"
  wanted "$name" || continue
  output="results/clustering/$name.csv"
  log="results/clustering/$name.log"
  if keep "$log" "^Task completed"; then
    echo "$name (kept)"
    continue
  fi
  mkdir -p results/clustering
  rm -f "$output"  # EvaluateClustering appends to its dump file
  task="EvaluateClustering -l ${CLUSTERERS[$i]} -s (FileStream -f data/streams/coordinates.arff) -i -1 -g -q -h -d $output"
  echo "$name"
  echo "TASK: $task" > "$log"
  # EvaluateClustering writes its results only to the dump file (-d); the console goes to the log.
  java -cp "$MOA_LIB/*" moa.DoTask "$task" >> "$log" 2>&1 || true
  if ! grep -q "^Task completed" "$log" || ! grep -q "^Nr;Event;.*numCluster;.*SSQ;SilhCoeff;$" "$output" 2>/dev/null; then
    echo "FAILED: $output is missing or incomplete (the reason is at the end of $log)" >&2
    FAILED+=("$output")
  fi
done

SNAPSHOT_EVERY=2000
for name in "${HOTSPOT_NAMES[@]}"; do
  wanted "$name" || continue
  [[ $name == clustream_hotspots ]] && clusterer="clustream.Clustream -h 5000" || clusterer="denstream.WithDBSCAN -e 0.3"
  output="results/hotspots/$name.csv"
  log="results/hotspots/$name.log"
  if keep "$log" "micro-clusters written to"; then
    echo "$name (kept)"
    continue
  fi
  mkdir -p classes results/hotspots
  javac -cp "$MOA_LIB/*" -d classes java/HotspotSnapshots.java
  echo "$name"
  if ! java -cp "classes:$MOA_LIB/*" HotspotSnapshots data/streams/coordinates.arff "$clusterer" "$SNAPSHOT_EVERY" \
      "$output" 2> "$log"; then
    echo "FAILED: $output (the reason is in $log)" >&2
    FAILED+=("$output")
  fi
done

if [[ ${#FAILED[@]} -gt 0 ]]; then
  echo "${#FAILED[@]} run(s) failed: ${FAILED[*]}" >&2
  exit 1
fi
