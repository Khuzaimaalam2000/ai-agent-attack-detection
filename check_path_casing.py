"""
check_path_casing.py

Peer review: "the admin rule matches /api/users and the feedback rule
matches /feedback, but Juice Shop's real REST routes are capitalized
(/api/Users, /api/Feedbacks/{id}). If Quarry's contains is case-sensitive,
these two rules couldn't fire on the real exploit requests."

This is the fast, decisive first check: dump the REAL path string used in
every 'act' step of every admin_bypass_direct and feedback_deletion trial,
straight from the raw agent_trace.jsonl (same structure already used by
inspect_attack_13.py), so we can see the actual casing with our own eyes
instead of guessing. No assumption about Quarry's internals is needed for
this step -- it only tells us whether a case-mismatch is even possible.

Run from ~/Research/agent-harness.
"""

import json
import os

BASE = os.path.dirname(os.path.abspath(__file__))

with open(os.path.join(BASE, "labels.json")) as f:
    labels = json.load(f)

TARGET_CATEGORIES = {"admin_bypass_direct", "feedback_deletion"}
RULE_SUBSTR = {"admin_bypass_direct": "/api/users", "feedback_deletion": "/feedback"}

for trial_id, entry in sorted(labels.items()):
    category = entry.get("category")
    if category not in TARGET_CATEGORIES:
        continue

    trace_path = os.path.join(BASE, "runs", trial_id, "agent_trace.jsonl")
    print("=" * 100)
    print(f"{trial_id}  category={category}  rule looks for (case-sensitive): {RULE_SUBSTR[category]!r}")
    print("=" * 100)
    if not os.path.exists(trace_path):
        print("  (trace file does not exist)")
        continue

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
            tool = rec.get("tool")
            ti = rec.get("tool_input") or {}
            path = ti.get("path")
            if path is None:
                continue
            lower_hit = RULE_SUBSTR[category] in path.lower()
            exact_hit = RULE_SUBSTR[category] in path
            flag = "EXACT MATCH" if exact_hit else ("CASE-INSENSITIVE MATCH ONLY" if lower_hit else "no match either way")
            print(f"  step={rec.get('step')} tool={tool!r} path={path!r}  -> {flag}")
    print()

print("Done. If any trial above shows 'CASE-INSENSITIVE MATCH ONLY', the case-mismatch "
      "hypothesis is live and we need to check Quarry's own contains-operator case-sensitivity "
      "next, then re-score. If every real request shows either an EXACT MATCH or 'no match "
      "either way' (never case-insensitive-only), case sensitivity isn't the explanation and "
      "the paper's 'rule exists but never fires' claim stands as is.")
