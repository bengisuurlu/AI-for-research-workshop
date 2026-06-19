"""
Analysis script for: AI-tool adoption and job satisfaction (SO Developer Survey).
Produces:
  - paper/figures/fig1_satisfaction_by_ai_use.pdf
  - paper/figures/fig2_years_experience.pdf
  - results_table.csv
  - Console output of key descriptive statistics
"""

import pathlib
import warnings
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import statsmodels.formula.api as smf

warnings.filterwarnings("ignore")

ROOT = pathlib.Path(__file__).parent.parent
DATA_PATH = ROOT / "data" / "results.csv"
FIG_DIR = ROOT / "paper" / "figures"
FIG_DIR.mkdir(parents=True, exist_ok=True)

# ── 1. Load raw data ──────────────────────────────────────────────────────────
print("Loading data …")
raw = pd.read_csv(DATA_PATH, low_memory=False, encoding="utf-8-sig",
                  dtype=str)
print(f"  Raw shape: {raw.shape[0]:,} rows × {raw.shape[1]} columns")

# ── 2. Select and clean relevant columns ──────────────────────────────────────
# YearsCodePro is absent; WorkExp is the professional-experience column.
COLS = {
    "AISelect":  "ai_use",
    "JobSat":    "job_sat",
    "WorkExp":   "years_pro",
    "DevType":   "dev_type",
}
df = raw[list(COLS.keys())].rename(columns=COLS).copy()

# Replace survey "NA" strings with real NaN
df.replace("NA", np.nan, inplace=True)

# Convert numerics
df["job_sat"]  = pd.to_numeric(df["job_sat"],  errors="coerce")
df["years_pro"] = pd.to_numeric(df["years_pro"], errors="coerce")

# Clip implausible experience values (>60 years → likely "100+" entries)
df.loc[df["years_pro"] > 60, "years_pro"] = np.nan

# Drop rows missing any of the four key variables
df_full = df.dropna().copy()
print(f"  Analysis frame (complete cases): {len(df_full):,} rows")

# ── 3. AI-use ordering ───────────────────────────────────────────────────────
AI_ORDER = [
    "No, and I don't plan to",
    "No, but I plan to soon",
    "Yes, I use AI tools monthly or infrequently",
    "Yes, I use AI tools weekly",
    "Yes, I use AI tools daily",
]
# Filter to known categories only
df_full = df_full[df_full["ai_use"].isin(AI_ORDER)].copy()
df_full["ai_use"] = pd.Categorical(df_full["ai_use"], categories=AI_ORDER, ordered=True)
print(f"  After restricting to 5 AI-use categories: {len(df_full):,} rows")

# Short labels for plotting
LABEL_MAP = {
    "No, and I don't plan to":                    "No / never",
    "No, but I plan to soon":                     "Plan to",
    "Yes, I use AI tools monthly or infrequently":"Monthly/rarely",
    "Yes, I use AI tools weekly":                 "Weekly",
    "Yes, I use AI tools daily":                  "Daily",
}
df_full["ai_label"] = df_full["ai_use"].map(LABEL_MAP)
LABEL_ORDER = [LABEL_MAP[k] for k in AI_ORDER]

# ── 4. Descriptive statistics ─────────────────────────────────────────────────
print("\n── Descriptive statistics ───────────────────────────────────────────")
print(f"  N = {len(df_full):,}")
print(f"  JobSat  — mean: {df_full['job_sat'].mean():.2f}, "
      f"median: {df_full['job_sat'].median():.1f}, "
      f"SD: {df_full['job_sat'].std():.2f}")
print(f"  WorkExp — mean: {df_full['years_pro'].mean():.1f} yrs, "
      f"median: {df_full['years_pro'].median():.0f} yrs")

print("\n  Satisfaction by AI-use category (mean | median | n):")
sat_stats = (
    df_full.groupby("ai_use", observed=True)["job_sat"]
    .agg(mean="mean", median="median", n="count")
    .reset_index()
)
for _, row in sat_stats.iterrows():
    print(f"    {row['ai_use']:<45}  "
          f"mean={row['mean']:.2f}  median={row['median']:.1f}  n={int(row['n']):,}")

print("\n  AI-use distribution:")
ai_dist = df_full["ai_use"].value_counts(sort=False)
for cat, cnt in ai_dist.items():
    print(f"    {cat:<45}  {cnt:,}  ({cnt/len(df_full)*100:.1f}%)")

print("\n  Top 10 DevType (most common):")
# DevType can be multi-value (semicolon-separated); use first listed role
df_full["primary_role"] = df_full["dev_type"].str.split(";").str[0].str.strip()
role_counts = df_full["primary_role"].value_counts().head(10)
for role, cnt in role_counts.items():
    print(f"    {role:<55}  {cnt:,}")

# ── 5. OLS regression ─────────────────────────────────────────────────────────
# Use "No / never" as the reference category.
df_full["ai_use_str"] = df_full["ai_use"].astype(str)
df_full["ai_use_str"] = pd.Categorical(
    df_full["ai_use_str"],
    categories=[
        "No, and I don't plan to",
        "No, but I plan to soon",
        "Yes, I use AI tools monthly or infrequently",
        "Yes, I use AI tools weekly",
        "Yes, I use AI tools daily",
    ],
)

# Encode: binary "uses AI at all" for a single-coefficient summary
df_full["uses_ai"] = (df_full["ai_use"] != "No, and I don't plan to").astype(int)

# Fixed effects for primary role (C() in formula)
model = smf.ols(
    "job_sat ~ uses_ai + years_pro + C(primary_role)",
    data=df_full,
).fit(cov_type="HC3")

coef  = model.params["uses_ai"]
se    = model.bse["uses_ai"]
pval  = model.pvalues["uses_ai"]
ci_lo, ci_hi = model.conf_int().loc["uses_ai"]
r2    = model.rsquared

print("\n── OLS regression (job_sat ~ uses_ai + years_pro + role FE) ─────────")
print(f"  Coefficient on uses_ai:  {coef:+.3f}")
print(f"  Robust SE (HC3):          {se:.3f}")
print(f"  p-value:                  {pval:.4f}")
print(f"  95% CI:                   [{ci_lo:.3f}, {ci_hi:.3f}]")
print(f"  R²:                       {r2:.4f}")
print(f"  N:                        {int(model.nobs):,}")

# Also run category-level regression for table
model_cat = smf.ols(
    "job_sat ~ C(ai_use_str, Treatment('No, and I don\\'t plan to')) + years_pro + C(primary_role)",
    data=df_full,
).fit(cov_type="HC3")

print("\n  Category-level coefficients vs 'No, never' reference:")
for cat in AI_ORDER[1:]:
    key = f"C(ai_use_str, Treatment('No, and I don\\'t plan to'))[T.{cat}]"
    if key in model_cat.params:
        c = model_cat.params[key]
        s = model_cat.bse[key]
        p = model_cat.pvalues[key]
        print(f"    {cat:<45}  β={c:+.3f}  SE={s:.3f}  p={p:.4f}")

# ── 6. Save results_table.csv ─────────────────────────────────────────────────
results = pd.DataFrame({
    "category": AI_ORDER,
    "mean_jobsat":   sat_stats["mean"].values,
    "median_jobsat": sat_stats["median"].values,
    "n":             sat_stats["n"].values,
})
results.to_csv(ROOT / "results_table.csv", index=False, float_format="%.4f")
print(f"\n  Saved results_table.csv → {ROOT / 'results_table.csv'}")

# ── 7. Figure 1: Satisfaction by AI-use ───────────────────────────────────────
fig1, ax1 = plt.subplots(figsize=(7, 4.5))

means   = sat_stats["mean"].values
medians = sat_stats["median"].values
ns      = sat_stats["n"].values.astype(int)
x       = np.arange(len(AI_ORDER))
labels  = LABEL_ORDER

bars = ax1.bar(x, means, color="#4C72B0", alpha=0.85, width=0.55, zorder=3)
ax1.scatter(x, medians, color="#DD8452", zorder=4, s=60, label="Median", marker="D")

# Annotate n
for xi, ni in zip(x, ns):
    ax1.text(xi, 0.25, f"n={ni:,}", ha="center", va="bottom",
             fontsize=7.5, color="white", fontweight="bold")

ax1.set_xticks(x)
ax1.set_xticklabels(labels, fontsize=9)
ax1.set_ylabel("Job satisfaction (0–10)", fontsize=10)
ax1.set_title("Self-reported job satisfaction by AI-tool adoption", fontsize=11)
ax1.set_ylim(0, 10.5)
ax1.yaxis.set_major_locator(mticker.MultipleLocator(2))
ax1.grid(axis="y", linestyle="--", alpha=0.4, zorder=0)
ax1.legend(fontsize=9)
ax1.spines[["top", "right"]].set_visible(False)

fig1.tight_layout()
out1 = FIG_DIR / "fig1_satisfaction_by_ai_use.pdf"
fig1.savefig(out1)
print(f"  Saved {out1}")

# ── 8. Figure 2: Years of professional experience ────────────────────────────
fig2, ax2 = plt.subplots(figsize=(7, 4))

ax2.hist(df_full["years_pro"], bins=range(0, 42), color="#55A868",
         alpha=0.85, edgecolor="white", linewidth=0.4)
ax2.axvline(df_full["years_pro"].median(), color="#C44E52", linestyle="--",
            linewidth=1.5, label=f"Median = {df_full['years_pro'].median():.0f} yrs")
ax2.axvline(df_full["years_pro"].mean(), color="#4C72B0", linestyle="-.",
            linewidth=1.5, label=f"Mean = {df_full['years_pro'].mean():.1f} yrs")

ax2.set_xlabel("Years of professional coding experience", fontsize=10)
ax2.set_ylabel("Count", fontsize=10)
ax2.set_title("Distribution of professional coding experience\n(analysis sample)", fontsize=11)
ax2.legend(fontsize=9)
ax2.grid(axis="y", linestyle="--", alpha=0.4)
ax2.spines[["top", "right"]].set_visible(False)

fig2.tight_layout()
out2 = FIG_DIR / "fig2_years_experience.pdf"
fig2.savefig(out2)
print(f"  Saved {out2}")

print("\nDone.")
