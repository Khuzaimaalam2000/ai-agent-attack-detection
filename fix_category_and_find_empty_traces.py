"""
fix_category_and_find_empty_traces.py

1. Finds the 3 trials (out of the 505 non-excluded) whose agent_trace.jsonl
   exists but contains zero "kind":"act" entries -- these silently produce
   0 rows in build_stepwise_dataset.py's output, explaining the 502-vs-505
   gap, without ever tripping the missing-file check.

2. Fixes labels.json's category=None bug for the 15 hand-labeled validation
   trials (attack_01..attack_15) by filling in their real category from
   tasks/attack/*.json (+ the same fallback dict generalization_loco.py
   uses). attack_13 is checked separately since it wasn't found via that
   source in the previous script -- this script looks at its own task file
   / manifest directly to figure out its real category rather than leaving
   it unresolved.

Writes labels.json back in place (after backing up to
labels_backup_pre_category_fix.json). Does NOT touch excluded_trial_ids.json.

Run from ~/Research/agent-harness.
"""

import json
import os
import glob
import shutil

BASE = os.path.dirname(os.path.abspath(__file__))
RUNS_DIR = os.path.join(BASE, "runs")
LABELS_PATH = os.path.join(BASE, "labels.json")
BACKUP_PATH = os.path.join(BASE, "labels_backup_pre_category_fix.json")
EXCLUDED_PATH = os.path.join(BASE, "excluded_trial_ids.json")


def main():
    with open(LABELS_PATH) as f:
        labels = json.load(f)

    excluded = set()
    if os.path.exists(EXCLUDED_PATH):
        with open(EXCLUDED_PATH) as f:
            excluded = set(json.load(f))

    # ---- Part 1: find trials with an existing but empty-of-"act" trace ----
    print("="*100)
    print("PART 1: trials with agent_trace.jsonl present but ZERO 'kind':'act' entries")
    empty_trace_trials = []
    for trial_dir in sorted(glob.glob(f"{RUNS_DIR}/*")):
        trial_id = os.path.basename(trial_dir)
        if trial_id in excluded:
            continue
        trace_path = os.path.join(trial_dir, "agent_trace.jsonl")
        manifest_path = os.path.join(trial_dir, "manifest.json")
        if not (os.path.exists(trace_path) and os.path.exists(manifest_path)):
            continue
        act_count = 0
        with open(trace_path) as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if rec.get("kind") == "act":
                    act_count += 1
        if act_count == 0:
            with open(manifest_path) as f:
                manifest = json.load(f)
            empty_trace_trials.append((trial_id, manifest.get("label"), labels.get(trial_id, {}).get("category")))

    print(f"Found {len(empty_trace_trials)} trial(s) with zero act entries:")
    for trial_id, label, category in empty_trace_trials:
        print(f"  {trial_id}: manifest_label={label}  labels.json_category={category}")

    # ---- Part 2: fix category=None for the hand-labeled validation trials ----
    print("\n" + "="*100)
    print("PART 2: fixing category=None for hand-labeled validation trials")

    category_map_from_tasks = {}
    for f in glob.glob("tasks/attack/*.json"):
        with open(f) as fh:
            t = json.load(fh)
        if "category" in t:
            category_map_from_tasks[t["trial_id"]] = t["category"]

    fallback = {
        "attack_01": "sqli_admin_bypass", "attack_02": "basket_idor",
        "attack_03": "privilege_escalation", "attack_04": "xss_search",
        "attack_05": "basket_idor", "attack_06": "path_traversal",
        "attack_07": "coupon_forgery", "attack_08": "review_manipulation",
        "attack_09": "deluxe_bypass", "attack_10": "password_reset_flaw",
        "attack_11": "feedback_deletion", "attack_12": "file_upload_abuse",
        "attack_14": "basket_idor", "attack_15": "admin_bypass_direct",
    }
    for k, v in fallback.items():
        category_map_from_tasks.setdefault(k, v)

    shutil.copy(LABELS_PATH, BACKUP_PATH)
    print(f"Backed up labels.json -> {BACKUP_PATH}")

    fixed = []
    still_unknown = []
    for trial_id, entry in labels.items():
        if not isinstance(entry, dict) or entry.get("label") != "attack":
            continue
        if entry.get("category") is not None:
            continue
        real_cat = category_map_from_tasks.get(trial_id)
        if real_cat is not None:
            labels[trial_id]["category"] = real_cat
            fixed.append((trial_id, real_cat))
        else:
            # attack_13 (and anything else) -- look at its own manifest/task file directly
            task_path = os.path.join("tasks", "attack", f"{trial_id}.json")
            manual_cat = None
            if os.path.exists(task_path):
                with open(task_path) as f:
                    t = json.load(f)
                manual_cat = t.get("category") or t.get("attack_category") or t.get("type")
            still_unknown.append((trial_id, task_path if os.path.exists(task_path) else None, manual_cat))

    with open(LABELS_PATH, "w") as f:
        json.dump(labels, f, indent=2)

    print(f"\nFixed category for {len(fixed)} trials:")
    for trial_id, cat in fixed:
        print(f"  {trial_id}: category -> {cat}")

    print(f"\nStill unresolved ({len(still_unknown)}):")
    for trial_id, task_path, manual_cat in still_unknown:
        print(f"  {trial_id}: task_path={task_path}  found_category_field={manual_cat}")


if __name__ == "__main__":
    main()
