"""
check_challenge_completion.py

Checks whether Juice Shop's own audit.log for each attack trial records an
actual challenge solve (Juice Shop logs something like "Solved" / a challenge
name when a vulnerability is genuinely triggered -- this is independent of
our own auto-labeler's attack_start_step signature matching).

For every attack trial in labels.json:
  - opens runs/<trial_id>/audit.log
  - greps for lines that look like a challenge-solve record (case-insensitive
    "solved", "challenge", "flag" -- printed raw so we can see the actual
    format rather than guessing a regex that might miss it)
  - also greps for any line mentioning "deluxe" or "coupon" specifically,
    since those are the two categories in question

Prints, per category: how many trials have at least one solve-looking line,
and lists trial_ids that have NONE (candidates for "attack never actually
succeeded").

Run from ~/Research/agent-harness.
"""

import json
import os
import re

BASE = os.path.dirname(os.path.abspath(__file__))
RUNS_DIR = os.path.join(BASE, "runs")
LABELS_PATH = os.path.join(BASE, "labels.json")

SOLVE_PATTERN = re.compile(r"solved|challenge|flag", re.IGNORECASE)
DELUXE_PATTERN = re.compile(r"deluxe", re.IGNORECASE)
COUPON_PATTERN = re.compile(r"coupon", re.IGNORECASE)


def load_labels():
    with open(LABELS_PATH) as f:
        return json.load(f)


def scan_audit_log(trial_id):
    path = os.path.join(RUNS_DIR, trial_id, "audit.log")
    if not os.path.exists(path):
        return None, [], []

    solve_lines = []
    topic_lines = []
    try:
        with open(path, "r", errors="replace") as f:
            for i, line in enumerate(f):
                if SOLVE_PATTERN.search(line):
                    solve_lines.append((i, line.strip()[:300]))
                if DELUXE_PATTERN.search(line) or COUPON_PATTERN.search(line):
                    topic_lines.append((i, line.strip()[:300]))
    except Exception as e:
        return f"ERROR reading {path}: {e}", [], []

    return True, solve_lines, topic_lines


def main():
    labels = load_labels()

    from collections import defaultdict
    cat_total = defaultdict(int)
    cat_has_solve = defaultdict(int)
    no_solve_trials = defaultdict(list)

    # Full detail for the two categories in question
    detail_categories = {"deluxe_bypass", "coupon_forgery"}

    for trial_id, entry in sorted(labels.items()):
        if not isinstance(entry, dict) or entry.get("label") != "attack":
            continue
        category = entry.get("category", "<none>")
        cat_total[category] += 1

        ok, solve_lines, topic_lines = scan_audit_log(trial_id)
        if ok is None:
            print(f"!! no audit.log found for {trial_id}")
            continue
        if ok is not True:
            print(ok)
            continue

        if solve_lines:
            cat_has_solve[category] += 1
        else:
            no_solve_trials[category].append(trial_id)

        if category in detail_categories:
            print(f"\n--- {trial_id} ({category}) ---")
            print(f"  solve-pattern lines: {len(solve_lines)}")
            for ln, text in solve_lines[:10]:
                print(f"    [{ln}] {text}")
            print(f"  deluxe/coupon-mentioning lines: {len(topic_lines)}")
            for ln, text in topic_lines[:10]:
                print(f"    [{ln}] {text}")

    print(f"\n{'='*100}")
    print("SUMMARY: challenge-solve-looking lines per category")
    print("category".ljust(28), "total".rjust(8), "has_solve_line".rjust(16))
    for cat in sorted(cat_total):
        print(cat.ljust(28), str(cat_total[cat]).rjust(8), str(cat_has_solve[cat]).rjust(16))

    print("\nTrials with ZERO solve-pattern lines in audit.log, by category:")
    for cat, trials in no_solve_trials.items():
        print(f"  {cat}: {trials}")


if __name__ == "__main__":
    main()
