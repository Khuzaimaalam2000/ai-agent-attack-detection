import pandas as pd
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.metrics import precision_recall_fscore_support

df = pd.read_csv("stepwise_dataset.csv")
fused_cols = ["ts_offset", "num_get", "num_post", "num_put", "num_delete",
              "status_2xx", "status_4xx", "status_5xx",
              "path_len", "body_len", "special_char_count", "digit_count", "path_entropy",
              "audit_lines_so_far"]

y = df["y"].values
groups = df["trial_id"].values
X = df[fused_cols].fillna(0).values

sgkf = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=42)
y_pred = np.zeros_like(y)
for train_idx, test_idx in sgkf.split(X, y, groups):
    clf = RandomForestClassifier(n_estimators=200, random_state=42, class_weight="balanced")
    clf.fit(X[train_idx], y[train_idx])
    y_pred[test_idx] = clf.predict(X[test_idx])

df["_pred"] = y_pred
df["_y"] = y
trial_ids = df["trial_id"].unique()
groups_dict = {tid: df[df["trial_id"] == tid] for tid in trial_ids}

rng = np.random.default_rng(42)
n_boot = 1000
f1s = []
for _ in range(n_boot):
    sample_ids = rng.choice(trial_ids, size=len(trial_ids), replace=True)
    sub = pd.concat([groups_dict[tid] for tid in sample_ids], ignore_index=True)
    _, _, f1, _ = precision_recall_fscore_support(sub["_y"], sub["_pred"], average="binary", zero_division=0)
    f1s.append(f1)

f1s = np.array(f1s)
print(f"Random Forest, fused, step-level F1 bootstrap over {n_boot} trial resamples:")
print(f"Bootstrap mean F1: {f1s.mean():.3f}")
print(f"95% CI: [{np.percentile(f1s,2.5):.3f}, {np.percentile(f1s,97.5):.3f}]")