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

attack_df = df[df["label"] == "attack"]
detected_rf = attack_df.groupby("trial_id")["_pred_rf"].max().eq(1)
detected_xgb = attack_df.groupby("trial_id")["_pred_xgb"].max().eq(1)

rate_rf = detected_rf.mean()
rate_xgb = detected_xgb.mean()
print(f"Point estimate -- detected rate: RF={rate_rf:.3%}, XGBoost={rate_xgb:.3%}, diff={rate_xgb-rate_rf:+.3%}")

attack_trial_ids = detected_rf.index.values
rng = np.random.default_rng(42)
n_boot = 2000
diffs = []
rf_by_trial = detected_rf.to_dict()
xgb_by_trial = detected_xgb.to_dict()
for _ in range(n_boot):
    sample = rng.choice(attack_trial_ids, size=len(attack_trial_ids), replace=True)
    r = np.mean([rf_by_trial[t] for t in sample])
    x = np.mean([xgb_by_trial[t] for t in sample])
    diffs.append(x - r)

diffs = np.array(diffs)
print(f"Bootstrap ({n_boot} resamples) 95% CI on (XGBoost - RF) detection-rate difference: "
      f"[{np.percentile(diffs,2.5):+.3%}, {np.percentile(diffs,97.5):+.3%}]")
print("If this interval contains 0, 'XGBoost wins lead time' is not statistically supported by this sample size.")