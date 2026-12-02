"""
benign_fpr_baseline.py

Peer-review concern #5, part 1: train_stepwise_no_content.py /
train_stepwise_no_content_xgb.py report a "pre-onset positive-prediction
rate" on attack trials' pre-attack steps (13.9%/8.2% RF, 18.8%/14.8% XGBoost
for agent_only/fused) and the paper currently interprets this as "the model
picks up on activity that precedes the labeled attack onset" -- i.e. a
genuine early-signal finding. But that number alone can't distinguish a real
early-warning signal from the model's ordinary baseline false-positive rate:
if the model fires on ~14% of attack-trial pre-onset steps AND ALSO fires on
~14% of BENIGN trial steps, "pre-onset activity" isn't informative at all --
it's just noise at the model's normal FPR. This script computes both numbers
side by side, using the EXACT same no-content feature sets / hyperparams /
CV setup as train_stepwise_no_content.py and train_stepwise_no_content_xgb.py
(so the pre-onset numbers reproduce exactly), and adds:
  - benign_rate: positive-prediction rate on ALL steps of BENIGN trials
    (the real false-positive-rate baseline)
  - diff = pre_onset_rate - benign_rate, with a trial-grouped bootstrap 95% CI
    on that difference (resampling whole trial_ids, same approach as
    bootstrap_compare_leadtime_v2.py), to say whether the gap is real or
    could be sampling noise.

Run from ~/Research/agent-harness.
"""

import pandas as pd
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from xgboost import XGBClassifier
from sklearn.model_selection import StratifiedGroupKFold

df = pd.read_csv("stepwise_dataset.csv")

feature_sets = {
    "agent_only_no_content": ["ts_offset", "num_get", "num_post", "num_put", "num_delete",
                               "status_2xx", "status_4xx", "status_5xx"],
    "fused_no_content": ["ts_offset", "num_get", "num_post", "num_put", "num_delete",
                          "status_2xx", "status_4xx", "status_5xx", "audit_lines_so_far"],
}

y = df["y"].values
groups = df["trial_id"].values
n_pos = y.sum(); n_neg = len(y) - n_pos
scale_pos_weight = n_neg / n_pos
sgkf = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=42)

rng = np.random.default_rng(42)
N_BOOT = 2000


def _per_trial_counts(frame, pred_col):
    """Returns (n_steps_per_trial, n_positive_per_trial) as aligned numpy arrays,
    one entry per distinct trial_id, for fast vectorized resampling."""
    g = frame.groupby("trial_id")[pred_col].agg(["size", "sum"])
    return g["size"].to_numpy(), g["sum"].to_numpy()


def bootstrap_diff_ci(pre_onset_df, benign_df, pred_col):
    """Resample trial_ids (with replacement) within each group independently --
    standard bootstrap for a difference of two independent, trial-grouped
    proportions. Vectorized over precomputed per-trial (n_steps, n_positive)
    counts rather than re-filtering the dataframe every iteration."""
    pre_n, pre_pos = _per_trial_counts(pre_onset_df, pred_col)
    benign_n, benign_pos = _per_trial_counts(benign_df, pred_col)
    n_pre_trials, n_benign_trials = len(pre_n), len(benign_n)

    diffs = np.empty(N_BOOT)
    for b in range(N_BOOT):
        pre_idx = rng.integers(0, n_pre_trials, size=n_pre_trials)
        benign_idx = rng.integers(0, n_benign_trials, size=n_benign_trials)
        pre_rate = pre_pos[pre_idx].sum() / pre_n[pre_idx].sum()
        benign_rate = benign_pos[benign_idx].sum() / benign_n[benign_idx].sum()
        diffs[b] = pre_rate - benign_rate
    return np.percentile(diffs, 2.5), np.percentile(diffs, 97.5)


def run(model_name, clf_factory):
    for name, cols in feature_sets.items():
        X = df[cols].fillna(0).values
        y_pred = np.zeros_like(y)
        for train_idx, test_idx in sgkf.split(X, y, groups):
            clf = clf_factory()
            clf.fit(X[train_idx], y[train_idx])
            y_pred[test_idx] = clf.predict(X[test_idx])

        df["_pred"] = y_pred
        pre_onset = df[(df["label"] == "attack") & (df["y"] == 0)].copy()
        benign = df[df["label"] == "benign"].copy()

        pre_rate = (pre_onset["_pred"] == 1).mean()
        benign_rate = (benign["_pred"] == 1).mean()
        diff = pre_rate - benign_rate

        print(f"\n=== {model_name} / {name} ===")
        print(f"Pre-onset positive-prediction rate (attack trials, pre-attack steps): "
              f"{pre_rate:.3%} ({(pre_onset['_pred']==1).sum()}/{len(pre_onset)})")
        print(f"Benign-trial false-positive rate (ALL steps of benign trials): "
              f"{benign_rate:.3%} ({(benign['_pred']==1).sum()}/{len(benign)})")
        print(f"Difference (pre-onset minus benign-FPR): {diff:+.3%}")

        lo, hi = bootstrap_diff_ci(pre_onset, benign, "_pred")
        print(f"Bootstrap ({N_BOOT} resamples) 95% CI on the difference: [{lo:+.3%}, {hi:+.3%}]")
        if lo > 0:
            print("-> CI excludes 0 and is entirely positive: pre-onset firing is "
                  "statistically distinguishable from (higher than) the baseline FPR -- "
                  "supports a genuine early-activity signal, not just noise.")
        elif hi < 0:
            print("-> CI excludes 0 and is entirely negative: pre-onset firing is LOWER "
                  "than the baseline benign FPR -- does NOT support the 'precedes onset' claim.")
        else:
            print("-> CI contains 0: cannot distinguish pre-onset firing from the baseline "
                  "benign FPR at this sample size -- the 'precedes labeled onset' framing is "
                  "not statistically supported and should be softened or dropped.")

        df.drop(columns=["_pred"], inplace=True)


run("Random Forest", lambda: RandomForestClassifier(n_estimators=200, random_state=42, class_weight="balanced"))
run("XGBoost", lambda: XGBClassifier(n_estimators=200, max_depth=4, learning_rate=0.1,
                                      scale_pos_weight=scale_pos_weight, eval_metric="logloss", random_state=42))

print("\nDone. This directly tests whether the paper's 'pre-onset activity' interpretation "
      "(Section on content-feature ablation) is a real signal or just baseline false-positive noise.")
