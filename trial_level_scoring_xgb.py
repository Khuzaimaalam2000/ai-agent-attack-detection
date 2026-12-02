import pandas as pd
import numpy as np
from xgboost import XGBClassifier
from sklearn.model_selection import StratifiedGroupKFold

df = pd.read_csv("stepwise_dataset.csv")
agent_only_cols = ["ts_offset", "num_get", "num_post", "num_put", "num_delete",
                    "status_2xx", "status_4xx", "status_5xx",
                    "path_len", "body_len", "special_char_count", "digit_count", "path_entropy"]

y = df["y"].values
groups = df["trial_id"].values
X = df[agent_only_cols].fillna(0).values
n_pos = y.sum(); n_neg = len(y) - n_pos
scale_pos_weight = n_neg / n_pos

sgkf = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=42)
y_pred = np.zeros_like(y)
for train_idx, test_idx in sgkf.split(X, y, groups):
    clf = XGBClassifier(n_estimators=200, max_depth=4, learning_rate=0.1,
                         scale_pos_weight=scale_pos_weight, eval_metric="logloss", random_state=42)
    clf.fit(X[train_idx], y[train_idx])
    y_pred[test_idx] = clf.predict(X[test_idx])

df["_pred"] = y_pred
trial_true = df.groupby("trial_id")["label"].first().eq("attack")
trial_flagged = df.groupby("trial_id")["_pred"].max().eq(1)

tp = int((trial_true & trial_flagged).sum()); fp = int((~trial_true & trial_flagged).sum())
fn = int((trial_true & ~trial_flagged).sum()); tn = int((~trial_true & ~trial_flagged).sum())
precision = tp / (tp + fp) if (tp+fp) else float("nan")
recall = tp / (tp + fn) if (tp+fn) else float("nan")
f1 = 2*precision*recall/(precision+recall) if (precision+recall) else float("nan")
accuracy = (tp+tn)/(tp+fp+fn+tn)

print("XGBoost, agent_only, TRIAL-LEVEL (any positive step = trial flagged):")
print(f"TP={tp} FP={fp} FN={fn} TN={tn}")
print(f"Accuracy={accuracy:.3f} Precision={precision:.3f} Recall={recall:.3f} F1={f1:.3f}")