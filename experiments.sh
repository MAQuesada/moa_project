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
# Every learner uses its default configuration. MOA is deterministic with the default seeds, so each
# configuration is run once. Runs are sequential so that the CPU times are comparable.
#
# Outputs: results/<target>/<run>.txt (TASK line + MOA's CSV) and results/<target>/<run>_predictions.csv.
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
  local task="$1" output="$2"
  echo "TASK: $task" > "$output"
  java -cp "$MOA_LIB/*" -javaagent:"$MOA_LIB/sizeofag-1.1.0.jar" moa.DoTask "$task" >> "$output" 2>&1
}

selected=("$@")
for i in "${!NAMES[@]}"; do
  name="${NAMES[$i]}" target="${TARGETS[$i]}" learner="${LEARNERS[$i]}"
  if [[ ${#selected[@]} -gt 0 && ! " ${selected[*]} " =~ " $name " ]]; then
    continue
  fi
  output="results/$target/$name.txt"
  predictions="results/$target/${name}_predictions.csv"
  if [[ ${#selected[@]} -eq 0 && -s "$output" ]] && grep -q "^learning evaluation instances" "$output"; then
    echo "$name (kept)"
    continue
  fi
  mkdir -p "results/$target"
  rm -f "$predictions"  # MOA appends to the prediction file
  echo "$name"
  run_moa "EvaluatePrequential -l $learner -s (ArffFileStream -f data/streams/$target.arff) -e $EVALUATOR -f $SAMPLE_FREQUENCY -o $predictions" "$output"
done
