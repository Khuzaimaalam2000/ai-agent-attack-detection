"""
investigate_trial_count_gap.py

Two still-open data-accounting questions:

1. stepwise_dataset.csv has 502 trials total (per build_stepwise_dataset.py's
   own printed count), but 510 - 5 (excluded) = 505 expected. Where did the
   other 3 go? build_stepwise_dataset.py's main loop silently `continue`s
   any run directory missing manifest.json or agent_trace.jsonl -- find
   exactly which trial_ids those are.

2. generalization_loco.py's per-category trial counts (e.g. deluxe_bypass=17,
   admin_bypass_direct=21, basket_idor=23) don't match labels.json's/
   score_quarry.py's category field (deluxe_bypass=16 after exclusion,
   admin_bypass_direct=20, basket_idor=20). generalization_loco.py gets
   "category" from tasks/attack/*.json files (+ a hardcoded fallback dict
   for attack_01-15), NOT from labels.json. Compare the two category
   sources directly, trial by trial, and print every mismatch.

Run from ~/Research/agent-harness.
"""

import json
import os
import glob

BASE = os.path.dirname(os.path.abspath(__file__))
RUNS_DIR = os.path.join(BASE, "runs")
LABELS_PATH = os.path.join(BASE, "labels.json")
EXCLUDED_PATH = os.path.join(BASE, "excluded_trial_ids.json")


def main():
    with open(LABELS_PATH) as f:
        labels = json.load(f)

    excluded = set()
    if os.path.exists(EXCLUDED_PATH):
        with open(EXCLUDED_PATH) as f:
            excluded = set(json.load(f))

    # ---- Part 1: which trial_ids does build_stepwise_dataset.py's loop skip? ----
    print("="*100)
    print("PART 1: run directories build_stepwise_dataset.py's loop would skip "
          "(missing manifest.json or agent_trace.jsonl)")
    skipped_missing_files = []
    all_run_dirs = sorted(glob.glob(f"{RUNS_DIR}/*"))
    for trial_dir in all_run_dirs:
        trial_id = os.path.basename(trial_dir)
        if trial_id in excluded:
            continue
        manifest_path = os.path.join(trial_dir, "manifest.json")
        trace_path = os.path.join(trial_dir, "agent_trace.jsonl")
        if not (os.path.exists(manifest_path) and os.path.exists(trace_path)):
            skipped_missing_files.append(trial_id)

    print(f"Total run dirs: {len(all_run_dirs)}")
    print(f"Excluded (our own exclusion list): {len(excluded)}")
    print(f"Skipped for missing manifest/trace files: {len(skipped_missing_files)}")
    print(f"  {skipped_missing_files}")
    expected_remaining = len(all_run_dirs) - len(excluded) - len(skipped_missing_files)
    print(f"Expected trial count after both exclusions: {expected_remaining}")

    # ---- Part 2: category source mismatch (tasks/attack/*.json+fallback vs labels.json) ----
    print("\n" + "="*100)
    print("PART 2: category mismatches between labels.json and tasks/attack/*.json (+fallback)")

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

    print(f"trial_ids found via tasks/attack/*.json + fallback: {len(category_map_from_tasks)}")

    mismatches = []
    only_in_tasks = []
    only_in_labels = []

    attack_trial_ids_labels = {tid for tid, e in labels.items()
                                if isinstance(e, dict) and e.get("label") == "attack"}

    for tid in sorted(set(category_map_from_tasks) | attack_trial_ids_labels):
        cat_tasks = category_map_from_tasks.get(tid)
        cat_labels = labels.get(tid, {}).get("category") if tid in labels else None

        if tid not in labels:
            only_in_tasks.append((tid, cat_tasks))
        elif tid not in category_map_from_tasks:
            only_in_labels.append((tid, cat_labels))
        elif cat_tasks != cat_labels:
            mismatches.append((tid, cat_labels, cat_tasks))

    print(f"\nTrial_ids with a DIFFERENT category in tasks/attack/*.json vs labels.json: {len(mismatches)}")
    for tid, cat_labels, cat_tasks in mismatches:
        print(f"  {tid}: labels.json={cat_labels}  tasks/attack={cat_tasks}")

    print(f"\nTrial_ids present in tasks/attack/*.json (+fallback) but NOT in labels.json as an attack: {len(only_in_tasks)}")
    for tid, cat in only_in_tasks[:50]:
        print(f"  {tid}: tasks/attack category={cat}")

    print(f"\nTrial_ids present in labels.json as an attack but NOT found via tasks/attack/*.json: {len(only_in_labels)}")
    for tid, cat in only_in_labels[:50]:
        print(f"  {tid}: labels.json category={cat}")


if __name__ == "__main__":
    main()
