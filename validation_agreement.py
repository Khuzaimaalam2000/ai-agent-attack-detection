"""
validation_agreement.py

Peer-review "should fix" item: "An agreement figure on the 14-trial
validation sample is trivial to compute (exact match on the onset step),
so report it, not just call it a limitation."

auto_label_attacks.py contains a VALIDATION_MAP: a hand-labeled seed sample
of 14 trials (attack_01-attack_12, attack_14, attack_15 -- order_idor is not
represented, and attack_13 is deliberately excluded, per fix_attack_13_category.py's
docstring and the paper's Section 3.4). This script loads that module directly
(so the real VALIDATION_MAP values are used, not retyped from memory), reads
the corresponding attack_start_step currently recorded in labels.json for each
of those 14 trials, and reports:
  - how many of the 14 trials have an EXACT match between the hand-labeled
    onset step and the current auto-labeler's attack_start_step
  - a per-trial table of (hand-labeled step, current step, match?)
  - the same comparison restricted to the step's CATEGORY, if VALIDATION_MAP
    stores a category rather than (or in addition to) a step number -- the
    script prints whatever fields VALIDATION_MAP actually has per trial, so
    it adapts to the module's real structure instead of assuming one.

Run from ~/Research/agent-harness.
"""

import importlib.util
import json
import os

BASE = os.path.dirname(os.path.abspath(__file__))

spec = importlib.util.spec_from_file_location("auto_label_attacks", os.path.join(BASE, "auto_label_attacks.py"))
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

if not hasattr(mod, "VALIDATION_MAP"):
    raise SystemExit("ERROR: auto_label_attacks.py has no module-level VALIDATION_MAP -- "
                      "check the real variable name and adjust this script.")

validation_map = mod.VALIDATION_MAP
print(f"Loaded VALIDATION_MAP with {len(validation_map)} entries: {sorted(validation_map.keys())}")

with open(os.path.join(BASE, "labels.json")) as f:
    labels = json.load(f)

print("\n" + "=" * 100)
print(f"{'trial_id':<12} {'hand-labeled value':<40} {'current labels.json':<40} {'exact match?'}")
print("=" * 100)

n_match = 0
n_total = 0
for trial_id in sorted(validation_map.keys()):
    hand_val = validation_map[trial_id]
    current_entry = labels.get(trial_id, {})
    current_step = current_entry.get("attack_start_step")

    # VALIDATION_MAP's value might itself be a dict (e.g. {"attack_start_step": N, "category": ...})
    # or a bare step number / category string. Handle both without assuming structure.
    if isinstance(hand_val, dict):
        hand_step = hand_val.get("attack_start_step", hand_val.get("step"))
    else:
        hand_step = hand_val

    is_match = (hand_step == current_step) if hand_step is not None and current_step is not None else None
    n_total += 1
    if is_match:
        n_match += 1

    print(f"{trial_id:<12} {str(hand_val):<40} {str(current_entry):<40} {is_match}")

print("=" * 100)
print(f"\nExact-match agreement on attack_start_step: {n_match}/{n_total} = {n_match/n_total:.1%}")
print("\nDone. Report this n/14 figure and percentage directly in Section 3.4/Section 6 of the paper, "
      "replacing the 'not computed, reported as a limitation' language.")
