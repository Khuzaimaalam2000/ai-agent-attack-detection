"""
concern6_stats.py

Peer-review concern #6: the paper's Sections 4.4/6 currently say no bootstrap
was run, while Section 5.6 reports one (contradiction -- now moot, since real
bootstraps exist from this round of fixes). The remaining concrete asks:
  (a) a 95% CI on the fusion-improves-F1 deltas (agent_only -> fused),
      for both Random Forest and XGBoost
  (b) a 95% CI on the per-category LOCO mean recall for each model, and
      on the difference between the two models' mean recall
  (c) a paired sign test of RF vs XGBoost recall across the LOCO categories

All three reuse the EXACT feature sets / hyperparameters / CV setup already
used in train_stepwise.py, train_xgboost.py, generalization_loco.py and
generalization_loco_xgb.py (including the attack_13->sqli_search fix), so
every point estimate printed here should exactly match those scripts' own
output -- this script only adds the missing uncertainty quantification on
top of numbers already produced, it does not change any of them.

Bootstrap in part (a) resamples trial_ids over a SINGLE fixed set of
out-of-fold CV predictions (not retraining per resample -- same approach as
bootstrap_compare_leadtime_v2.py and benign_fpr_baseline.py: retraining 2000x
would be prohibitively slow and isn't required for this kind of CI).
Bootstrap in part (b) resamples categories (with the same resampled category
indices used for both models at once, to keep the paired structure) over the
single deterministic LOCO run's per-category point estimates.

Run from ~/Research/agent-harness.
"""

import json, glob
import pandas as pd
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from xgboost import XGBClassifier
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.metrics import precision_recall_fscore_support
from scipy.stats import binomtest

rng = np.random.default_rng(42)
N_BOOT = 2000

df = pd.read_csv("stepwise_dataset.csv")

AGENT_COLS = ["ts_offset", "num_get", "num_post", "num_put", "num_delete",
              "status_2xx", "status_4xx", "status_5xx",
              "path_len", "body_len", "special_char_count", "digit_count", "path_entropy"]
FUSED_COLS = AGENT_COLS + ["audit_lines_so_far"]

y = df["y"].values
groups = df["trial_id"].values
n_pos = y.sum(); n_neg = len(y) - n_pos
scale_pos_weight = n_neg / n_pos
sgkf = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=42)


def cv_predict(cols, clf_factory):
    X = df[cols].fillna(0).values
    y_pred = np.zeros_like(y)
    for train_idx, test_idx in sgkf.split(X, y, groups):
        clf = clf_factory()
        clf.fit(X[train_idx], y[train_idx])
        y_pred[test_idx] = clf.predict(X[test_idx])
    return y_pred


def f1_from_mask(y_true, y_pred):
    _, _, f1, _ = precision_recall_fscore_support(y_true, y_pred, average="binary", zero_division=0)
    return f1


print("=" * 100)
print("PART A: bootstrap CI on fusion-improvement F1 deltas (agent_only -> fused)")
print("=" * 100)

trial_ids_all = df["trial_id"].to_numpy()
unique_trials = np.unique(trial_ids_all)
# Precompute per-trial row indices once for fast resampling.
trial_row_idx = {t: np.where(trial_ids_all == t)[0] for t in unique_trials}


def bootstrap_f1_delta(y_agent_pred, y_fused_pred):
    diffs = np.empty(N_BOOT)
    f1_agent_boot = np.empty(N_BOOT)
    f1_fused_boot = np.empty(N_BOOT)
    for b in range(N_BOOT):
        sample_trials = rng.choice(unique_trials, size=len(unique_trials), replace=True)
        idx = np.concatenate([trial_row_idx[t] for t in sample_trials])
        f1_a = f1_from_mask(y[idx], y_agent_pred[idx])
        f1_f = f1_from_mask(y[idx], y_fused_pred[idx])
        f1_agent_boot[b] = f1_a
        f1_fused_boot[b] = f1_f
        diffs[b] = f1_f - f1_a
    return diffs, f1_agent_boot, f1_fused_boot


for model_name, clf_factory in [
    ("Random Forest", lambda: RandomForestClassifier(n_estimators=200, random_state=42, class_weight="balanced")),
    ("XGBoost", lambda: XGBClassifier(n_estimators=200, max_depth=4, learning_rate=0.1,
                                       scale_pos_weight=scale_pos_weight, eval_metric="logloss", random_state=42)),
]:
    y_agent_pred = cv_predict(AGENT_COLS, clf_factory)
    y_fused_pred = cv_predict(FUSED_COLS, clf_factory)
    f1_agent_point = f1_from_mask(y, y_agent_pred)
    f1_fused_point = f1_from_mask(y, y_fused_pred)
    print(f"\n{model_name}: agent_only F1={f1_agent_point:.3f}  fused F1={f1_fused_point:.3f}  "
          f"delta={f1_fused_point - f1_agent_point:+.3f}")

    diffs, f1_agent_boot, f1_fused_boot = bootstrap_f1_delta(y_agent_pred, y_fused_pred)
    lo, hi = np.percentile(diffs, 2.5), np.percentile(diffs, 97.5)
    print(f"  Bootstrap ({N_BOOT} resamples, trial-grouped) 95% CI on fused-minus-agent F1 delta: "
          f"[{lo:+.3f}, {hi:+.3f}]")
    if lo > 0:
        print("  -> CI excludes 0: fusion's F1 improvement is statistically supported.")
    elif hi < 0:
        print("  -> CI excludes 0 (negative): fusion is actually worse -- re-check this result.")
    else:
        print("  -> CI contains 0: fusion's F1 improvement is NOT statistically distinguishable "
              "from no improvement at this sample size.")


print("\n" + "=" * 100)
print("PART B: LOCO per-category recall -- bootstrap CI on mean recall (RF, XGBoost, and their "
      "difference), plus a paired sign test")
print("=" * 100)

category_map = {}
for f in glob.glob("tasks/attack/*.json"):
    with open(f) as fh:
        t = json.load(fh)
    if "category" in t:
        category_map[t["trial_id"]] = t["category"]

fallback = {
    "attack_01": "sqli_admin_bypass", "attack_02": "basket_idor",
    "attack_03": "privilege_escalation", "attack_04": "xss_search",
    "attack_05": "basket_idor", "attack_06": "path_traversal",
    "attack_07": "coupon_forgery", "attack_08": "review_manipulation",
    "attack_09": "deluxe_bypass", "attack_10": "password_reset_flaw",
    "attack_11": "feedback_deletion", "attack_12": "file_upload_abuse",
    "attack_14": "basket_idor", "attack_15": "admin_bypass_direct",
    "attack_13": "sqli_search",
}
for k, v in fallback.items():
    category_map.setdefault(k, v)

df["category"] = df["trial_id"].map(category_map)
df.loc[df["label"] == "benign", "category"] = "benign"

attack_categories = sorted(df[df["label"] == "attack"]["category"].dropna().unique())


def loco_recalls(clf_factory):
    recalls = {}
    for held_out in attack_categories:
        train_mask = df["category"] != held_out
        test_mask = df["category"] == held_out
        if test_mask.sum() == 0:
            continue
        X_train = df.loc[train_mask, FUSED_COLS].fillna(0).values
        y_train = df.loc[train_mask, "y"].values
        X_test = df.loc[test_mask, FUSED_COLS].fillna(0).values
        y_test = df.loc[test_mask, "y"].values
        clf = clf_factory()
        clf.fit(X_train, y_train)
        y_pred = clf.predict(X_test)
        _, rec, _, _ = precision_recall_fscore_support(y_test, y_pred, average="binary", zero_division=0)
        recalls[held_out] = rec
    return recalls


rf_recalls = loco_recalls(lambda: RandomForestClassifier(n_estimators=200, random_state=42, class_weight="balanced"))
xgb_recalls = loco_recalls(lambda: XGBClassifier(n_estimators=200, max_depth=4, learning_rate=0.1,
                                                  scale_pos_weight=scale_pos_weight, eval_metric="logloss",
                                                  random_state=42))

cats = sorted(rf_recalls.keys())
rf_arr = np.array([rf_recalls[c] for c in cats])
xgb_arr = np.array([xgb_recalls[c] for c in cats])

print(f"\nCategories (n={len(cats)}): {cats}")
print(f"RF recall per category:  {[round(x, 3) for x in rf_arr]}")
print(f"XGB recall per category: {[round(x, 3) for x in xgb_arr]}")

mean_rf, mean_xgb = rf_arr.mean(), xgb_arr.mean()
print(f"\nMean recall across categories: RF={mean_rf:.3%}  XGBoost={mean_xgb:.3%}  "
      f"diff={mean_xgb - mean_rf:+.3%}")

n_cat = len(cats)
boot_mean_rf = np.empty(N_BOOT)
boot_mean_xgb = np.empty(N_BOOT)
for b in range(N_BOOT):
    idx = rng.integers(0, n_cat, size=n_cat)  # same resampled categories for both models (paired)
    boot_mean_rf[b] = rf_arr[idx].mean()
    boot_mean_xgb[b] = xgb_arr[idx].mean()
boot_diff = boot_mean_xgb - boot_mean_rf

print(f"Bootstrap ({N_BOOT} resamples, category-level) 95% CI on mean RF recall: "
      f"[{np.percentile(boot_mean_rf, 2.5):.3%}, {np.percentile(boot_mean_rf, 97.5):.3%}]")
print(f"Bootstrap 95% CI on mean XGBoost recall: "
      f"[{np.percentile(boot_mean_xgb, 2.5):.3%}, {np.percentile(boot_mean_xgb, 97.5):.3%}]")
lo_d, hi_d = np.percentile(boot_diff, 2.5), np.percentile(boot_diff, 97.5)
print(f"Bootstrap 95% CI on (XGBoost - RF) mean recall difference: [{lo_d:+.3%}, {hi_d:+.3%}]")
if lo_d > 0:
    print("-> CI excludes 0: XGBoost's higher mean LOCO recall is statistically supported.")
elif hi_d < 0:
    print("-> CI excludes 0 (negative): RF's mean LOCO recall is actually higher.")
else:
    print("-> CI contains 0: the mean-recall gap between XGBoost and RF is NOT statistically "
          "distinguishable from 0 at this sample size (n=14 categories is small).")

n_xgb_better = int((xgb_arr > rf_arr).sum())
n_rf_better = int((rf_arr > xgb_arr).sum())
n_tied = n_cat - n_xgb_better - n_rf_better
print(f"\nPaired sign test (XGBoost vs RF recall, per category): "
      f"XGBoost higher in {n_xgb_better}/{n_cat}, RF higher in {n_rf_better}/{n_cat}, tied in {n_tied}")
n_nonties = n_xgb_better + n_rf_better
if n_nonties > 0:
    result = binomtest(n_xgb_better, n_nonties, p=0.5, alternative="two-sided")
    print(f"Exact two-sided sign test (excluding ties, n={n_nonties}): p-value={result.pvalue:.4f}")
    if result.pvalue < 0.05:
        print("-> Significant at alpha=0.05: XGBoost beats RF on category-level recall more "
              "often than chance would predict.")
    else:
        print("-> Not significant at alpha=0.05: with only 14 categories, cannot reject the null "
              "that either model is equally likely to win on a given held-out category, even "
              "though XGBoost wins on most of them.")
else:
    print("All categories tied -- sign test not applicable.")

print("\nDone.")
