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
# Every learner uses its default configuration. MOA is deterministic with the default seeds, so each
# configuration is run once. Runs are sequential so that the CPU times are comparable.
#
# Outputs:
#   results/<target>/<run>.txt (TASK line + MOA's CSV) and results/<target>/<run>_predictions.csv
#   results/memory/<run>.txt
#   results/drift/<target>_labels.csv (+ .log)
#
# Usage: ./experiments.sh [run ...]   (no names = every run; existing results are kept unless named)
# MOA_HOME points to the MOA 2024.07.0 binary (default: ../moa-release-2024.07.0 next to this folder).

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MOA_HOME="${MOA_HOME:-$SCRIPT_DIR/../moa-release-2024.07.0}"
MOA_LIB="$MOA_HOME/lib"
# MOA splits the task string on spaces, so every path inside a task is relative to this folder.
cd "$SCRIPT_DIR"

if [[ ! -f "$MOA_LIB/moa.jar" ]]; then
  echo "MOA not found in $MOA_HOME (set MOA_HOME to the moa-release-2024.07.0 folder)" >&2
  exit 1
fi

EVALUATOR="(WindowClassificationPerformanceEvaluator -w 1000 -p -r -f)"
SAMPLE_FREQUENCY=500
MEMORY_SAMPLE_FREQUENCY=10000
JAVA_OPENS="--add-opens java.base/java.util=ALL-UNNAMED --add-opens java.base/java.lang=ALL-UNNAMED"
# The sizeof agent keeps every object it visits, so measuring the 1000 trees of the imbalanced learners needs a
# large heap: SMOTE Bagging ran out of the default 9 GB on 2026-12-09. MEMORY_HEAP overrides the 24g.
MEMORY_JAVA_OPTIONS="$JAVA_OPENS -Xmx${MEMORY_HEAP:-24g}"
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

run_moa() {
  local task="$1" output="$2" java_options="$3"
  echo "TASK: $task" > "$output"
  # shellcheck disable=SC2086  # the options are several words on purpose
  java $java_options -cp "$MOA_LIB/*" -javaagent:"$MOA_LIB/sizeofag-1.1.0.jar" moa.DoTask "$task" >> "$output" 2>&1 || true
  # MOA exits with 0 even when the task fails, so a run counts as done only if its samples are in the output.
  if ! grep -q "^learning evaluation instances" "$output"; then
    echo "FAILED: $output has no samples (the reason is at the end of the file)" >&2
    FAILED+=("$output")
  fi
}

selected=("$@")
wanted() { [[ ${#selected[@]} -eq 0 || " ${selected[*]} " =~ " $1 " ]]; }
# Without names on the command line an existing complete output is kept.
keep() { [[ ${#selected[@]} -eq 0 && -s "$1" ]] && grep -q "$2" "$1"; }

for i in "${!NAMES[@]}"; do
  name="${NAMES[$i]}" target="${TARGETS[$i]}" learner="${LEARNERS[$i]}"
  stream="(ArffFileStream -f data/streams/$target.arff)"

  if wanted "$name"; then
    output="results/$target/$name.txt"
    predictions="results/$target/${name}_predictions.csv"
    if keep "$output" "^learning evaluation instances"; then
      echo "$name (kept)"
    else
      mkdir -p "results/$target"
      rm -f "$predictions"  # MOA appends to the prediction file
      echo "$name"
      run_moa "EvaluatePrequential -l $learner -s $stream -e $EVALUATOR -f $SAMPLE_FREQUENCY -o $predictions" "$output" ""
    fi
  fi

  if wanted "${name}_memory"; then
    output="results/memory/$name.txt"
    if keep "$output" "^learning evaluation instances"; then
      echo "${name}_memory (kept)"
    else
      mkdir -p results/memory
      echo "${name}_memory"
      run_moa "EvaluatePrequential -l $learner -s $stream -e BasicClassificationPerformanceEvaluator -f $MEMORY_SAMPLE_FREQUENCY" "$output" "$MEMORY_JAVA_OPTIONS"
    fi
  fi
done

for target in victims ksi; do
  name="${target}_labels"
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

if [[ ${#FAILED[@]} -gt 0 ]]; then
  echo "${#FAILED[@]} run(s) failed: ${FAILED[*]}" >&2
  exit 1
fi
