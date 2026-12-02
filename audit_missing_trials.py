import json, glob, os

with open("labels.json") as f:
    labels = json.load(f)

missing = []
for trial_dir in sorted(glob.glob("runs/*")):
    trial_id = os.path.basename(trial_dir)
    manifest_path = os.path.join(trial_dir, "manifest.json")
    if not os.path.exists(manifest_path):
        continue
    with open(manifest_path) as f:
        manifest = json.load(f)
    if manifest.get("label") != "attack":
        continue
    lbl = labels.get(trial_id, {})
    if lbl.get("attack_start_step") is None:
        missing.append((trial_id, manifest, lbl))

print(f"Attack trials with no recorded attack_start_step: {len(missing)}")
for trial_id, manifest, lbl in missing:
    print(f"  {trial_id}: manifest={manifest} labels_entry={lbl}")