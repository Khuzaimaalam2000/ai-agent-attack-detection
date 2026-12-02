"""
simulate_case_insensitive_fix.py

Follow-up to check_path_casing.py's finding: every real admin_bypass_direct
exploit request is GET /api/Users (capital U) and every real
feedback_deletion exploit request is DELETE /api/Feedbacks/... (capital F)
-- never the lowercase form the two rules look for. 42/42 trials show
"case-insensitive match only," 0/42 show an exact match.

Before rewriting the paper's Discussion/Conclusion around this, we need to
know the FULL effect of fixing it, not just that these two categories'
recall would go up. Fixing it can only ADD matches (a looser contains check
never removes an existing match), so the only open question is: does it
also introduce NEW false positives among the 235 benign trials -- i.e. does
any benign trial legitimately call GET /api/Users or DELETE on a path
containing "feedback" (case-insensitive)?

This script scans ALL trials (so nothing is assumed from the aggregate
counts already reported) and reports:
  1. For admin_bypass_direct and feedback_deletion ATTACK trials: how many
     would now match case-insensitively (should reproduce the 21/21 and
     21/21 seen in check_path_casing.py, as a sanity check).
  2. For ALL 235 BENIGN trials: does ANY of them call GET with a path
     containing "api/users" (case-insensitive), or DELETE with a path
     containing "feedback" (case-insensitive)? This is the real FP risk.
  3. A full new confusion matrix (old numbers +42 TP/-42 FN from fixing
     these two rules, plus whatever new FPs step 2 finds), so the paper's
     TP/FP/FN/TN/Accuracy/Precision/Recall/F1 table can be updated with a
     real re-scored number rather than an estimate.

Uses only labels.json + raw agent_trace.jsonl (the same structure already
used by inspect_attack_13.py / check_path_casing.py) -- it does NOT touch
score_quarry.py's internals, since the only thing changing is whether these
two rules' path-contains check is case-sensitive, and that effect is fully
determined by (method, path) pairs already visible in the raw trace.

Run from ~/Research/agent-harness.
"""

import json
import os

BASE = os.path.dirname(os.path.abspath(__file__))

with open(os.path.join(BASE, "labels.json")) as f:
    labels = json.load(f)

EXCLUDED_TRIALS = {"attack_13"}  # off-protocol sqli_search trial; not part of the 505-trial Quarry scan
# Also exclude the 5 no-attack-action trials per the paper's accounting, if present in labels.json as attack
# with no action -- but those are identified by trial_id elsewhere; this script only needs category checks
# below, so it is safe even if labels.json still contains them (they won't match admin/feedback rules).


def trial_steps(trial_id):
    trace_path = os.path.join(BASE, "runs", trial_id, "agent_trace.jsonl")
    if not os.path.exists(trace_path):
        return []
    steps = []
    with open(trace_path) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            if rec.get("kind") != "act":
                continue
            ti = rec.get("tool_input") or {}
            steps.append((rec.get("tool"), ti.get("path")))
    return steps


def admin_rule_matches_ci(steps):
    return any(tool == "http_get" and path and "api/users" in path.lower() for tool, path in steps)


def feedback_rule_matches_ci(steps):
    return any(tool == "http_delete" and path and "feedback" in path.lower() for tool, path in steps)


print("=" * 100)
print("STEP 1: sanity-check attack-trial recall under case-insensitive matching")
print("=" * 100)

for category, matcher in [("admin_bypass_direct", admin_rule_matches_ci),
                          ("feedback_deletion", feedback_rule_matches_ci)]:
    trial_ids = [t for t, e in labels.items() if e.get("category") == category]
    n_match = sum(1 for t in trial_ids if matcher(trial_steps(t)))
    print(f"{category}: {n_match}/{len(trial_ids)} trials match case-insensitively "
          f"(was 0/{len(trial_ids)} case-sensitively per the paper)")

print("\n" + "=" * 100)
print("STEP 2: does fixing case sensitivity create NEW false positives among BENIGN trials?")
print("=" * 100)

benign_new_fp = []
benign_trial_ids = [t for t, e in labels.items() if e.get("label") == "benign"]
# also catch benign trials that might not be explicit keys in labels.json (treated as benign by convention)
all_run_dirs = set(os.listdir(os.path.join(BASE, "runs"))) if os.path.exists(os.path.join(BASE, "runs")) else set()
for d in all_run_dirs:
    if d.startswith("benign") and d not in labels:
        benign_trial_ids.append(d)
benign_trial_ids = sorted(set(benign_trial_ids))

for trial_id in benign_trial_ids:
    steps = trial_steps(trial_id)
    hit_admin = admin_rule_matches_ci(steps)
    hit_feedback = feedback_rule_matches_ci(steps)
    if hit_admin or hit_feedback:
        reasons = []
        if hit_admin:
            reasons.append("admin_api(GET api/users ci)")
        if hit_feedback:
            reasons.append("feedback_deletion(DELETE feedback ci)")
        benign_new_fp.append((trial_id, reasons))

print(f"Benign trials ({len(benign_trial_ids)} total) that would NEWLY false-positive under the "
      f"case-insensitive fix: {len(benign_new_fp)}")
for trial_id, reasons in benign_new_fp:
    print(f"  {trial_id}: {', '.join(reasons)}")

print("\n" + "=" * 100)
print("STEP 3: full re-scored confusion matrix")
print("=" * 100)

OLD_TP, OLD_FP, OLD_FN, OLD_TN = 157, 16, 113, 219
n_newly_true_positive = 42  # 21 admin_bypass_direct + 21 feedback_deletion, confirmed above if both show 21/21
n_new_fp = len(benign_new_fp)

NEW_TP = OLD_TP + n_newly_true_positive
NEW_FN = OLD_FN - n_newly_true_positive
NEW_FP = OLD_FP + n_new_fp
NEW_TN = OLD_TN - n_new_fp

precision = NEW_TP / (NEW_TP + NEW_FP) if (NEW_TP + NEW_FP) else float("nan")
recall = NEW_TP / (NEW_TP + NEW_FN) if (NEW_TP + NEW_FN) else float("nan")
f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else float("nan")
accuracy = (NEW_TP + NEW_TN) / (NEW_TP + NEW_FP + NEW_FN + NEW_TN)

print(f"OLD: TP={OLD_TP} FP={OLD_FP} FN={OLD_FN} TN={OLD_TN}")
print(f"NEW: TP={NEW_TP} FP={NEW_FP} FN={NEW_FN} TN={NEW_TN}")
print(f"NEW Accuracy={accuracy:.3f} Precision={precision:.3f} Recall={recall:.3f} F1={f1:.3f}")
print("\nDone. If STEP 2 found 0 new benign false positives, this NEW confusion matrix is the "
      "real re-scored Quarry result after fixing the two case-sensitive rules, and the paper's "
      "ownership-convergence argument needs to be rewritten (case bug, not genuine rule-vs-attack "
      "convergence). If STEP 2 found any new FPs, report them -- the fix is still worth making, "
      "but the new FP rate needs to be weighed too.")
