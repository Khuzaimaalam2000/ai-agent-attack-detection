"""
bootstrap_compare_leadtime_v2.py

Corrected version of bootstrap_compare_leadtime.py: the original bootstraps
"ever detected at all" (binary: any positive step anywhere in the trial),
which came out identical for RF and XGBoost (99.259% each) and is NOT the
statistic that detection_lead_time.py's headline numbers are about. The
real lead-time comparison is "detected AT OR BEFORE the true attack onset
step" (RF 93.7%, XGBoost 97.8% per the latest detection_lead_time.py /
detection_lead_time_xgb.py runs) -- this script bootstraps THAT statistic's
difference between the two models, trial-level, same resampling-by-trial_id
approach as the original.

A trial counts as "detected at or before onset" only if it has at least one
predicted-positive step AND the first such step's act_index <= the true
attack_start_step's act_index. Never-detected trials count as failures on
this metric (consistent with detection_lead_time.py's framing).

Run from ~/Research/agent-harness.
"""

import pandas as pd
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from xgboost import XGBClassifier
from sklearn.model_selection import StratifiedGroupKFold

df = pd.read_csv("stepwise_dataset.csv")
fused_cols = ["ts_offset", "num_get", "num_post", "num_put", "num_delete",
              "status_2xx", "status_4xx", "status_5xx",
              "path_len", "body_len", "special_char_count", "digit_count", "path_entropy",
              "audit_lines_so_far"]

y = df["y"].values
groups = df["trial_id"].values
X = df[fused_cols].fillna(0).values
n_pos = y.sum(); n_neg = len(y) - n_pos
scale_pos_weight = n_neg / n_pos

sgkf = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=42)
y_pred_rf = np.zeros_like(y)
y_pred_xgb = np.zeros_like(y)
for train_idx, test_idx in sgkf.split(X, y, groups):
    rf = RandomForestClassifier(n_estimators=200, random_state=42, class_weight="balanced")
    rf.fit(X[train_idx], y[train_idx])
    y_pred_rf[test_idx] = rf.predict(X[test_idx])
    xgb = XGBClassifier(n_estimators=200, max_depth=4, learning_rate=0.1,
                         scale_pos_weight=scale_pos_weight, eval_metric="logloss", random_state=42)
    xgb.fit(X[train_idx], y[train_idx])
    y_pred_xgb[test_idx] = xgb.predict(X[test_idx])

df["_pred_rf"] = y_pred_rf
df["_pred_xgb"] = y_pred_xgb


def at_or_before_onset(group, pred_col):
    true_rows = group[group["y"] == 1]
    if true_rows.empty:
        return None  # trial has no true onset recorded -- shouldn't happen post-fix, but guard anyway
    true_start = true_rows["act_index"].min()
    detected_rows = group[group[pred_col] == 1]
    if detected_rows.empty:
        return False  # never detected -> counts as a failure on this metric
    first_detected = detected_rows["act_index"].min()
    return bool(first_detected <= true_start)


attack_df = df[df["label"] == "attack"]

rf_result = {}
xgb_result = {}
for trial_id, g in attack_df.groupby("trial_id"):
    g = g.sort_values("act_index")
    rf_flag = at_or_before_onset(g, "_pred_rf")
    xgb_flag = at_or_before_onset(g, "_pred_xgb")
    if rf_flag is None or xgb_flag is None:
        continue
    rf_result[trial_id] = rf_flag
    xgb_result[trial_id] = xgb_flag

trial_ids = list(rf_result.keys())
rate_rf = np.mean([rf_result[t] for t in trial_ids])
rate_xgb = np.mean([xgb_result[t] for t in trial_ids])
print(f"Trials evaluated: {len(trial_ids)}")
print(f"Point estimate -- detected AT OR BEFORE true onset: RF={rate_rf:.3%}, XGBoost={rate_xgb:.3%}, "
      f"diff={rate_xgb-rate_rf:+.3%}")

rng = np.random.default_rng(42)
n_boot = 2000
diffs = []
for _ in range(n_boot):
    sample = rng.choice(trial_ids, size=len(trial_ids), replace=True)
    r = np.mean([rf_result[t] for t in sample])
    x = np.mean([xgb_result[t] for t in sample])
    diffs.append(x - r)

diffs = np.array(diffs)
lo, hi = np.percentile(diffs, 2.5), np.percentile(diffs, 97.5)
print(f"Bootstrap ({n_boot} resamples) 95% CI on (XGBoost - RF) 'at-or-before-onset' rate difference: "
      f"[{lo:+.3%}, {hi:+.3%}]")
print("If this interval contains 0, 'XGBoost detects earlier' is not statistically supported by this sample size.")
