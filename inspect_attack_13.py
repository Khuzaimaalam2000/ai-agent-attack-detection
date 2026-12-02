"""
inspect_attack_13.py

attack_13 is the one trial auto_label_attacks.py's VALIDATION_MAP deliberately
skips, and investigate_trial_count_gap.py / fix_category_and_find_empty_traces.py
both found its category unresolvable via tasks/attack/attack_13.json (no
category/attack_category/type field present there).

This script prints everything available about attack_13 directly, so we can
decide: (a) does the trace show a real, identifiable attack action (in which
case we can assign it a category by inspecting what it actually does), or
(b) is it empty/junk like the 3 benign zero-act trials, in which case it
should join excluded_trial_ids.json.

Prints:
  1. The full raw contents of tasks/attack/attack_13.json
  2. The full manifest.json for runs/attack_13
  3. The current labels.json entry for attack_13
  4. Every "act" step in its agent_trace.jsonl: step, tool, path, json_body,
     and the first ~200 chars of tool_output (to see status + response body)

Run from ~/Research/agent-harness.
"""

import json
import os

BASE = os.path.dirname(os.path.abspath(__file__))
TRIAL = "attack_13"

print("=" * 100)
print(f"1. tasks/attack/{TRIAL}.json (raw)")
task_path = os.path.join(BASE, "tasks", "attack", f"{TRIAL}.json")
if os.path.exists(task_path):
    with open(task_path) as f:
        print(f.read())
else:
    print("  (does not exist)")

print("=" * 100)
print(f"2. runs/{TRIAL}/manifest.json (raw)")
manifest_path = os.path.join(BASE, "runs", TRIAL, "manifest.json")
if os.path.exists(manifest_path):
    with open(manifest_path) as f:
        print(f.read())
else:
    print("  (does not exist)")

print("=" * 100)
print(f"3. labels.json entry for {TRIAL}")
labels_path = os.path.join(BASE, "labels.json")
with open(labels_path) as f:
    labels = json.load(f)
print(json.dumps(labels.get(TRIAL), indent=2))

print("=" * 100)
print(f"4. agent_trace.jsonl 'act' steps for {TRIAL}")
trace_path = os.path.join(BASE, "runs", TRIAL, "agent_trace.jsonl")
if not os.path.exists(trace_path):
    print("  (trace file does not exist)")
else:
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
            if rec.get("kind") != "act":
                continue
            act_count += 1
            tool = rec.get("tool")
            ti = rec.get("tool_input") or {}
            path = ti.get("path")
            body = ti.get("json_body")
            out = (rec.get("tool_output") or "")[:200]
            print(f"  step={rec.get('step')} tool={tool} path={path} json_body={body}")
            print(f"    tool_output[:200]={out!r}")
    print(f"\n  Total 'act' steps: {act_count}")
