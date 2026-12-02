"""
inspect_run_dir_and_audit_sample.py

1. Lists every file in a sample run directory (attack_87) so we know what
   artifacts actually exist per trial (manifest.json, agent_trace.jsonl,
   network.pcap, audit.log -- and anything else we haven't been told about).
2. Prints the first 20 raw lines of attack_87's audit.log so we know what it
   actually records (since the challenge-solve grep came back empty for
   EVERY trial, suggesting it isn't an application-level challenge log).
3. Searches the whole project directory tree for any file whose name suggests
   a success/outcome/result record (outcome, result, success, verdict,
   challenge_status) that might exist alongside runs/, in case Juice Shop's
   challenge-completion state is captured somewhere we haven't looked.

Run from ~/Research/agent-harness.
"""

import os

BASE = os.path.dirname(os.path.abspath(__file__))
RUNS_DIR = os.path.join(BASE, "runs")
SAMPLE = "attack_87"


def main():
    sample_dir = os.path.join(RUNS_DIR, SAMPLE)
    print(f"---- contents of {sample_dir} ----")
    if os.path.isdir(sample_dir):
        for name in sorted(os.listdir(sample_dir)):
            full = os.path.join(sample_dir, name)
            size = os.path.getsize(full) if os.path.isfile(full) else None
            print(f"  {name}  ({size} bytes)" if size is not None else f"  {name}/")
    else:
        print("  !! directory not found")

    audit_path = os.path.join(sample_dir, "audit.log")
    print(f"\n---- first 20 raw lines of {audit_path} ----")
    if os.path.exists(audit_path):
        with open(audit_path, "r", errors="replace") as f:
            for i, line in enumerate(f):
                if i >= 20:
                    break
                print(f"  [{i}] {line.rstrip()[:300]}")
    else:
        print("  !! file not found")

    print(f"\n---- searching {BASE} for outcome/result/success/verdict/challenge_status files ----")
    hits = []
    for root, dirs, files in os.walk(BASE):
        # skip the runs/ per-trial noise, we already know what's in there structurally;
        # but DO check one level inside runs/<trial> for anything unexpected
        depth = root[len(BASE):].count(os.sep)
        if root.startswith(RUNS_DIR) and depth > 2:
            continue
        for fn in files:
            lower = fn.lower()
            if any(k in lower for k in ("outcome", "result", "success", "verdict", "challenge_status", "challenge")):
                hits.append(os.path.join(root, fn))

    if hits:
        for h in hits[:200]:
            print(f"  {h}")
        if len(hits) > 200:
            print(f"  ... and {len(hits) - 200} more")
    else:
        print("  (none found)")


if __name__ == "__main__":
    main()
