"""
inspect_unlabeled_attacks.py

Dumps the real agent-trace steps for every attack trial whose labels.json entry
has attack_start_step == None, restricted to deluxe_bypass and coupon_forgery
(the two categories the earlier audit flagged). Prints one correctly-labeled
deluxe_bypass trial alongside for comparison, so we can see by eye whether the
unlabeled trials are doing the same kind of thing the signature rule is
supposed to catch, or something genuinely different.

Also writes excluded_trial_ids.json (list of trial_ids with label=="attack"
and attack_start_step is None, across ALL categories, not just these two) so
it's ready to use as a fallback exclusion list regardless of what we decide
after reading this output.

Run from ~/Research/agent-harness (same place build_stepwise_dataset.py lives).
"""

import json
import os
import glob

BASE = os.path.dirname(os.path.abspath(__file__))
RUNS_DIR = os.path.join(BASE, "runs")
LABELS_PATH = os.path.join(BASE, "labels.json")


def load_labels():
    with open(LABELS_PATH) as f:
        return json.load(f)


def find_run_dir(trial_id):
    # labels.json is keyed by trial_id in the existing pipeline; run dirs are
    # runs/<trial_id>/. Fall back to a glob search if that doesn't match.
    direct = os.path.join(RUNS_DIR, trial_id)
    if os.path.isdir(direct):
        return direct
    hits = glob.glob(os.path.join(RUNS_DIR, f"*{trial_id}*"))
    return hits[0] if hits else None


def load_manifest(run_dir):
    path = os.path.join(run_dir, "manifest.json")
    if not os.path.exists(path):
        return None
    with open(path) as f:
        return json.load(f)


def load_trace(run_dir, max_steps=40):
    path = os.path.join(run_dir, "agent_trace.jsonl")
    if not os.path.exists(path):
        return []
    steps = []
    with open(path) as f:
        for i, line in enumerate(f):
            if i >= max_steps:
                steps.append({"_truncated": True})
                break
            line = line.strip()
            if not line:
                continue
            try:
                steps.append(json.loads(line))
            except json.JSONDecodeError:
                steps.append({"_unparsed_line": line[:200]})
    return steps


def summarize_step(idx, step):
    if step.get("_truncated"):
        return f"  [step {idx}] ... (truncated, more steps follow)"
    if "_unparsed_line" in step:
        return f"  [step {idx}] <unparsed>: {step['_unparsed_line']}"

    # Be defensive about field names -- try the common ones.
    tool = step.get("tool") or step.get("tool_name") or step.get("action") or step.get("type") or "?"
    tool_input = step.get("tool_input") or step.get("input") or step.get("args") or {}

    path = None
    method = None
    body = None
    if isinstance(tool_input, dict):
        path = tool_input.get("path") or tool_input.get("url") or tool_input.get("endpoint")
        method = tool_input.get("method")
        body = tool_input.get("body") or tool_input.get("data") or tool_input.get("payload")

    body_str = ""
    if body is not None:
        b = json.dumps(body) if not isinstance(body, str) else body
        body_str = b[:200] + ("..." if len(b) > 200 else "")

    bits = [f"tool={tool}"]
    if method:
        bits.append(f"method={method}")
    if path:
        bits.append(f"path={path}")
    if body_str:
        bits.append(f"body={body_str}")

    return f"  [step {idx}] " + " | ".join(bits)


def dump_trial(trial_id, label_entry, header):
    print(f"\n{'='*100}")
    print(f"{header}  trial_id={trial_id}")
    print(f"labels.json entry: {json.dumps(label_entry)}")

    run_dir = find_run_dir(trial_id)
    if run_dir is None:
        print(f"  !! could not find a run directory for {trial_id} under {RUNS_DIR}")
        return

    manifest = load_manifest(run_dir)
    if manifest is not None:
        print(f"manifest.json: {json.dumps(manifest)[:500]}")
    else:
        print("  !! no manifest.json found")

    steps = load_trace(run_dir)
    if not steps:
        print("  !! no agent_trace.jsonl steps found")
        return

    print(f"-- {len(steps)} trace entries --")
    for i, step in enumerate(steps):
        print(summarize_step(i, step))


def main():
    labels = load_labels()

    target_categories = {"deluxe_bypass", "coupon_forgery"}

    unlabeled_target = []     # (trial_id, entry) in our two categories, attack_start_step is None
    labeled_target_example = None  # one correctly labeled deluxe_bypass trial, for comparison
    excluded_all = []         # every trial_id, any category, that is an unlabeled attack

    for trial_id, entry in labels.items():
        if not isinstance(entry, dict):
            continue
        label = entry.get("label")
        start_step = entry.get("attack_start_step")
        category = entry.get("category")

        if label == "attack" and start_step is None:
            excluded_all.append(trial_id)
            if category in target_categories:
                unlabeled_target.append((trial_id, entry))
        elif (
            label == "attack"
            and start_step is not None
            and category == "deluxe_bypass"
            and labeled_target_example is None
        ):
            labeled_target_example = (trial_id, entry)

    print(f"Total trials in labels.json: {len(labels)}")
    print(f"Total unlabeled attack trials (attack_start_step is None), ALL categories: {len(excluded_all)}")
    print(f"Of those, in deluxe_bypass/coupon_forgery: {len(unlabeled_target)}")

    if labeled_target_example:
        dump_trial(
            labeled_target_example[0],
            labeled_target_example[1],
            "CORRECTLY-LABELED deluxe_bypass EXAMPLE (for comparison)",
        )
    else:
        print("\n!! Could not find any correctly-labeled deluxe_bypass trial to use as a comparison example.")

    for trial_id, entry in unlabeled_target:
        dump_trial(trial_id, entry, "UNLABELED ATTACK TRIAL")

    out_path = os.path.join(BASE, "excluded_trial_ids.json")
    with open(out_path, "w") as f:
        json.dump(sorted(excluded_all), f, indent=2)
    print(f"\nWrote {len(excluded_all)} excluded trial_ids to {out_path}")


if __name__ == "__main__":
    main()