"""
01_build_trial_tables.py  (Michelle, slice 1: trials and outcomes)

Reads the raw AACT flat files and builds the load-ready trial tables.

Inclusion rule (same as Samantha's draft in 02_extract_drugs.py):
  interventional trials whose listed condition names mention "alzheimer".
  MeSH tags are NOT used for inclusion: they mis-tag some trials
  (e.g. amyloid heart trials). They are only used to describe the
  trials that are already included (condition_term / trial_condition).

Reads (data/raw/aact/, pipe-delimited):
  studies.txt, conditions.txt, browse_conditions.txt

Writes (data/processed/), loaded by sql/01_trials.sql:
  master_nct_ids.csv          the final trial list (replaces alzheimer_nct_ids_draft.csv)
  stop_reason_category.csv    category_id, category_name
  trial.csv                   nct_id, brief_title, phase, overall_status, start_date,
                              completion_date, enrollment, why_stopped, stop_category_id
  condition_term.csv          condition_id, condition_name
  trial_condition.csv         nct_id, condition_id
  stop_reason_review.csv      every why_stopped reason with its suggested category.
                              Fill in manual_category to override a suggestion;
                              rerunning this script KEEPS what you filled in.

Run from the repo root:
    python scripts/01_build_trial_tables.py
"""

from pathlib import Path

import pandas as pd

RAW = Path("data/raw/aact")
OUT = Path("data/processed")
OUT.mkdir(parents=True, exist_ok=True)


def read_aact(name, cols):
    """AACT files are pipe-delimited with a header row (same reader as 02_extract_drugs.py)."""
    return pd.read_csv(
        RAW / f"{name}.txt",
        sep="|",
        usecols=cols,
        dtype=str,
        on_bad_lines="warn",
        low_memory=False,
    )


def clean_text(s):
    """Remove line breaks and backslashes so LOAD DATA reads each row as one line."""
    return (s.fillna("")
             .str.replace(r"[\r\n]+", " ", regex=True)
             .str.replace("\\", "/", regex=False)
             .str.strip())


# 1. Master trial list
cond = read_aact("conditions", ["nct_id", "name"])
studies = read_aact("studies", [
    "nct_id", "study_type", "brief_title", "phase", "overall_status",
    "start_date", "completion_date", "enrollment", "why_stopped",
])

alz_ids = set(cond.loc[cond["name"].str.contains("alzheimer", case=False, na=False), "nct_id"])
interventional = set(studies.loc[studies["study_type"].str.upper() == "INTERVENTIONAL", "nct_id"])
master_ids = sorted(alz_ids & interventional)

pd.DataFrame(master_ids, columns=["nct_id"]).to_csv(OUT / "master_nct_ids.csv", index=False)

# Sanity check against Samantha's draft list
draft_path = OUT / "alzheimer_nct_ids_draft.csv"
if draft_path.exists():
    draft = set(pd.read_csv(draft_path, dtype=str)["nct_id"])
    only_master = set(master_ids) - draft
    only_draft = draft - set(master_ids)
    if only_master or only_draft:
        print(f"WARNING: master list differs from draft "
              f"({len(only_master)} only in master, {len(only_draft)} only in draft). "
              f"Check you're using the same AACT snapshot as Samantha.")
    else:
        print("Master list matches Samantha's draft exactly.")

# 2. Trial rows
trial = studies[studies["nct_id"].isin(master_ids)].copy()

trial["brief_title"] = clean_text(trial["brief_title"])
trial["phase"] = clean_text(trial["phase"])                 # kept as AACT labels them
trial["overall_status"] = clean_text(trial["overall_status"]).str.upper()
trial["why_stopped"] = clean_text(trial["why_stopped"])

for col in ["start_date", "completion_date"]:
    trial[col] = pd.to_datetime(trial[col], errors="coerce").dt.strftime("%Y-%m-%d")

# Int64 keeps whole numbers whole (no "120.0") and writes blanks for missing values
trial["enrollment"] = pd.to_numeric(trial["enrollment"], errors="coerce").round().astype("Int64")

long_titles = (trial["brief_title"].str.len() > 500).sum()
if long_titles:
    print(f"WARNING: {long_titles} titles are longer than 500 characters (VARCHAR(500)).")

# 3. Stop-reason categories (first matching rule wins, so specific ones come first)
CATEGORIES = [
    (1, "COVID-19",                ["covid", "pandemic", "coronavirus", "sars-cov"]),
    (2, "Safety",                  ["safety", "adverse", "toxicit", "side effect"]),
    (3, "Lack of efficacy",        ["efficacy", "futil", "interim analysis", "no benefit",
                                    "lack of effect", "endpoint"]),
    (4, "Low enrollment",          ["enrol", "recruit", "accrual", "participants", "subjects",
                                    "patients"]),
    (5, "Funding",                 ["fund", "financ", "budget", "grant", "money"]),
    (6, "Sponsor/business decision", ["sponsor", "business", "strategic", "company",
                                    "portfolio", "commercial", "development program"]),
    (7, "Investigator/site issue", ["investigator", "pi ", "site", "staff", "relocat",
                                    "left the institution"]),
    (8, "Other/unclear",           []),
    (9,  "Administrative/regulatory", []),
    (10, "Study redesigned/replaced", []),
    (11, "Drug/material supply",      []),
    (12, "Objectives met early",      []),
]
NAME_TO_ID = {name: cid for cid, name, _ in CATEGORIES}


def suggest_category(reason):
    text = f" {reason.lower()} "
    for _, name, keywords in CATEGORIES:
        if any(k in text for k in keywords):
            return name
    return "Other/unclear"


stopped = trial.loc[trial["why_stopped"] != "", ["nct_id", "overall_status", "why_stopped"]].copy()
stopped["suggested_category"] = stopped["why_stopped"].map(suggest_category)
stopped["manual_category"] = ""

# Keep any hand review already done
review_path = OUT / "stop_reason_review.csv"
if review_path.exists():
    prior = pd.read_csv(review_path, dtype=str).fillna("")[["nct_id", "manual_category"]]
    stopped = stopped.drop(columns="manual_category").merge(prior, on="nct_id", how="left")
    stopped["manual_category"] = stopped["manual_category"].fillna("")
    print(f"Kept {(stopped['manual_category'] != '').sum():,} hand-reviewed stop reasons")

bad = stopped.loc[(stopped["manual_category"] != "") &
                  (~stopped["manual_category"].isin(NAME_TO_ID)), "manual_category"].unique()
if len(bad):
    print(f"WARNING: unknown manual categories (typos?): {list(bad)}")

stopped["final_category"] = stopped["manual_category"].where(
    stopped["manual_category"].isin(NAME_TO_ID), stopped["suggested_category"])
stopped.drop(columns="final_category").to_csv(review_path, index=False)

trial = trial.merge(stopped[["nct_id", "final_category"]], on="nct_id", how="left")
trial["stop_category_id"] = trial["final_category"].map(NAME_TO_ID).astype("Int64")

pd.DataFrame([(cid, name) for cid, name, _ in CATEGORIES],
             columns=["category_id", "category_name"]).to_csv(
    OUT / "stop_reason_category.csv", index=False)

trial[["nct_id", "brief_title", "phase", "overall_status", "start_date",
       "completion_date", "enrollment", "why_stopped", "stop_category_id"]].sort_values(
    "nct_id").to_csv(OUT / "trial.csv", index=False)

# 4. Conditions (MeSH terms listed directly on each included trial)
mesh_cols = pd.read_csv(RAW / "browse_conditions.txt", sep="|", nrows=0).columns
use = ["nct_id", "mesh_term"] + (["mesh_type"] if "mesh_type" in mesh_cols else [])
mesh = read_aact("browse_conditions", use)
mesh = mesh[mesh["nct_id"].isin(master_ids)]
if "mesh_type" in mesh.columns:
    mesh = mesh[mesh["mesh_type"].str.lower() == "mesh-list"]   # skip broad parent categories
else:
    print("NOTE: no mesh_type column found, so parent categories are included too.")

# Lowercase so the UNIQUE (case-insensitive) condition_name never sees duplicates
mesh["condition_name"] = clean_text(mesh["mesh_term"]).str.lower()
mesh = mesh[mesh["condition_name"] != ""]

names = sorted(mesh["condition_name"].unique())
condition_term = pd.DataFrame({"condition_id": range(1, len(names) + 1), "condition_name": names})
condition_term.to_csv(OUT / "condition_term.csv", index=False)

trial_condition = (mesh.merge(condition_term, on="condition_name")[["nct_id", "condition_id"]]
                   .drop_duplicates()
                   .sort_values(["nct_id", "condition_id"]))
trial_condition.to_csv(OUT / "trial_condition.csv", index=False)

# 5. Summary
print(f"\nTrials in master list:        {len(master_ids):,}")
print(f"Trial rows written:           {len(trial):,}")
print(f"Trials with a stop reason:    {len(stopped):,}")
print("\nStop reasons by category:")
print(stopped["final_category"].value_counts().to_string())
print(f"\nCondition terms:              {len(condition_term):,}")
print(f"Trial-condition links:        {len(trial_condition):,}")
print("\nReview data/processed/stop_reason_review.csv (fill in manual_category to fix "
      "any wrong suggestions), then rerun.")
print("Wrote master_nct_ids.csv, stop_reason_category.csv, trial.csv, "
      "condition_term.csv, trial_condition.csv in data/processed/")