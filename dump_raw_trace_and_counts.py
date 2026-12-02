"""
dump_raw_trace_and_counts.py

1. Prints, per category, how many trials are in labels.json and how many of
   those have attack_start_step set (not None) -- the real denominator for
   the "19 of ~23" claim.
2. Dumps the FULL raw JSON of every line in agent_trace.jsonl for a few
   representative trials, with no field-name guessing, so we can see the
   actual schema (why half the lines showed tool=? and why body content
   wasn't extracted in the previous script).

Run from ~/Research/agent-harness.
"""

import json
import os

BASE = os.path.dirname(os.path.abspath(__file__))
RUNS_DIR = os.path.join(BASE, "runs")
LABELS_PATH = os.path.join(BASE, "labels.json")

SAMPLE_TRIALS = ["attack_87", "attack_80", "attack_69"]


def load_labels():
    with open(LABELS_PATH) as f:
        return json.load(f)


def print_category_counts(labels):
    from collections import defaultdict
    total = defaultdict(int)
    labeled = defaultdict(int)

    for trial_id, entry in labels.items():
        if not isinstance(entry, dict):
            continue
        if entry.get("label") != "attack":
            continue
        cat = entry.get("category", "<none>")
        total[cat] += 1
        if entry.get("attack_start_step") is not None:
            labeled[cat] += 1

    print("category".ljust(28), "total_attack_trials".rjust(20), "has_attack_start_step".rjust(24))
    for cat in sorted(total):
        print(cat.ljust(28), str(total[cat]).rjust(20), str(labeled[cat]).rjust(24))


def dump_raw_trial(trial_id):
    run_dir = os.path.join(RUNS_DIR, trial_id)
    trace_path = os.path.join(run_dir, "agent_trace.jsonl")
    print(f"\n{'='*100}\nRAW TRACE: {trial_id}  ({trace_path})")
    if not os.path.exists(trace_path):
        print("  !! file not found")
        return
    with open(trace_path) as f:
        for i, line in enumerate(f):
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
                print(f"[{i}] keys={list(obj.keys())}")
                print(f"    {json.dumps(obj)[:600]}")
            except json.JSONDecodeError:
                print(f"[{i}] <unparsed raw line>: {line[:300]}")


def main():
    labels = load_labels()
    print("---- category counts ----")
    print_category_counts(labels)

    print("\n---- raw trace dumps ----")
    for trial_id in SAMPLE_TRIALS:
        dump_raw_trial(trial_id)


if __name__ == "__main__":
    main()