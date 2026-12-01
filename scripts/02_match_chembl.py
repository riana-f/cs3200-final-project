"""
02_match_chembl.py  (Samantha, slice 2: drugs and name resolution)

Pass 2 of name resolution: match each normalized drug name from
data/processed/drug_names.csv against ChEMBL preferred names and synonyms.

Match methods, tried in order (first hit wins):
  exact     normalized name == a ChEMBL name or synonym (lowercased)
  compact   same, ignoring spaces/hyphens/punctuation ("ly-3002813" == "ly3002813")
  salt      same, after removing salt words ("galantamine hbr" -> "galantamine")

Salts and other forms are mapped to their PARENT molecule using
molecule_hierarchy, so "donepezil hydrochloride" and "donepezil" get one chembl_id.

A name that matches more than one parent molecule is marked ambiguous and
sent to manual review instead of being guessed.

Outputs (data/processed/):
  drug_matches_auto.csv         names that matched automatically
  drug_matches_manual.csv       leftovers to resolve by hand (assigned to Sara;
                                see docs/manual_matching.md). Rerunning this
                                script KEEPS anything already filled in.

Run from the repo root:
    python scripts/02_match_chembl.py
"""

import re
import sqlite3
from pathlib import Path

import pandas as pd

CHEMBL_DB = Path("data/raw/chembl/chembl_37/chembl_37_sqlite/chembl_37.db")
NAMES = Path("data/processed/drug_names.csv")
OUT = Path("data/processed")

SALTS = re.compile(
    r"\b(hydrochloride|hcl|hydrobromide|hbr|mesylate|mesilate|maleate|tartrate|"
    r"bitartrate|fumarate|succinate|sulfate|sulphate|citrate|phosphate|acetate|"
    r"sodium|potassium|calcium|magnesium|besylate|tosylate|monohydrate|dihydrate|"
    r"hydrate|free base)\b"
)


def compact(s):
    return re.sub(r"[^a-z0-9]", "", s)


def strip_salt(s):
    return re.sub(r"\s+", " ", SALTS.sub(" ", s)).strip()


# ---------------------------------------------------------------------------
# 1. Build a lookup of every ChEMBL name -> parent molecule
# ---------------------------------------------------------------------------
print("Reading ChEMBL (this takes a minute)...")
con = sqlite3.connect(CHEMBL_DB)

chembl_names = pd.read_sql(
    """
    SELECT COALESCE(h.parent_molregno, md.molregno) AS parent_molregno,
           LOWER(md.pref_name) AS name
    FROM molecule_dictionary md
    LEFT JOIN molecule_hierarchy h ON h.molregno = md.molregno
    WHERE md.pref_name IS NOT NULL
    UNION
    SELECT COALESCE(h.parent_molregno, ms.molregno),
           LOWER(ms.synonyms)
    FROM molecule_synonyms ms
    LEFT JOIN molecule_hierarchy h ON h.molregno = ms.molregno
    WHERE ms.synonyms IS NOT NULL
    """,
    con,
)

parents = pd.read_sql(
    "SELECT molregno AS parent_molregno, chembl_id, pref_name AS chembl_pref_name "
    "FROM molecule_dictionary",
    con,
)
con.close()

chembl_names["name"] = chembl_names["name"].str.strip()
chembl_names["compact"] = chembl_names["name"].map(compact)


def build_lookup(key):
    """key -> sorted list of distinct parent molregnos"""
    return chembl_names.groupby(key)["parent_molregno"].agg(
        lambda s: sorted(set(s))
    ).to_dict()


by_exact = build_lookup("name")
by_compact = build_lookup("compact")

# ---------------------------------------------------------------------------
# 2. Match each distinct normalized name
# ---------------------------------------------------------------------------
drug_names = pd.read_csv(NAMES, dtype=str)

name_stats = (
    drug_names.groupby("normalized_name")
    .agg(
        n_trials=("nct_id", "nunique"),
        example_raw_name=("raw_name", "first"),
        is_diagnostic=("is_diagnostic", lambda s: (s.astype(str) == "True").any()),
    )
    .reset_index()
)


def match(name):
    attempts = [
        ("exact", by_exact.get(name)),
        ("compact", by_compact.get(compact(name))),
    ]
    salt_free = strip_salt(name)
    if salt_free and salt_free != name:
        attempts.append(("salt", by_exact.get(salt_free)))

    for method, hits in attempts:
        if hits:
            if len(hits) == 1:
                return method, hits[0], ""
            return "ambiguous", None, ";".join(str(h) for h in hits)
    return "none", None, ""


results = name_stats["normalized_name"].map(match)
name_stats["match_method"] = [r[0] for r in results]
name_stats["parent_molregno"] = [r[1] for r in results]
name_stats["ambiguous_molregnos"] = [r[2] for r in results]

name_stats = name_stats.merge(parents, on="parent_molregno", how="left")

# ---------------------------------------------------------------------------
# 3. Write outputs
# ---------------------------------------------------------------------------
auto = name_stats[name_stats["match_method"].isin(["exact", "compact", "salt"])]
auto[["normalized_name", "chembl_id", "chembl_pref_name", "match_method",
      "n_trials", "is_diagnostic", "example_raw_name"]].sort_values("n_trials", ascending=False).to_csv(
    OUT / "drug_matches_auto.csv", index=False
)

manual = name_stats[~name_stats.index.isin(auto.index)].copy()
manual["assigned_to"] = "Sara"
manual["manual_chembl_id"] = ""   # filled in by hand
manual["notes"] = ""              # e.g. "imaging agent", "not a drug", "no ChEMBL record"

# Keep any hand work already done, so rerunning never wipes Sara's edits
manual_path = OUT / "drug_matches_manual.csv"
if manual_path.exists():
    prior = pd.read_csv(manual_path, dtype=str).fillna("")
    keep = [c for c in ["assigned_to", "manual_chembl_id", "notes"] if c in prior.columns]
    prior = prior[["normalized_name"] + keep].drop_duplicates("normalized_name")
    manual = manual.drop(columns=keep).merge(prior, on="normalized_name", how="left")
    manual["assigned_to"] = manual["assigned_to"].replace("", None).fillna("Sara")
    manual = manual.fillna({"manual_chembl_id": "", "notes": ""})
    done = (manual["manual_chembl_id"] != "") | (manual["notes"] != "")
    print(f"Kept {done.sum():,} hand-resolved rows from the previous manual file")

manual[["normalized_name", "n_trials", "is_diagnostic", "example_raw_name", "match_method",
        "ambiguous_molregnos", "assigned_to", "manual_chembl_id", "notes"]].sort_values(
    "n_trials", ascending=False
).to_csv(OUT / "drug_matches_manual.csv", index=False)

# ---------------------------------------------------------------------------
# 4. Match statistics (for your slide)
# ---------------------------------------------------------------------------
total = len(name_stats)
counts = name_stats["match_method"].value_counts()
print(f"\nDistinct normalized names: {total:,}")
for method in ["exact", "compact", "salt", "ambiguous", "none"]:
    n = counts.get(method, 0)
    print(f"  {method:<10} {n:>6,}  ({n / total:.1%})")

matched = len(auto)
print(f"\nMatched automatically: {matched:,} of {total:,} ({matched / total:.1%})")
print(f"Distinct ChEMBL drugs found: {auto['chembl_id'].nunique():,}")

trials_weighted = auto["n_trials"].astype(int).sum() / name_stats["n_trials"].astype(int).sum()
print(f"Share of name-trial links matched: {trials_weighted:.1%}")
print(f"Left for manual review (Sara):    {len(manual):,}")

print("\nTop unmatched names (start manual review here):")
print(manual.sort_values("n_trials", ascending=False)[
    ["normalized_name", "n_trials", "match_method"]].head(15).to_string(index=False))

print(f"\nWrote {OUT/'drug_matches_auto.csv'} and {OUT/'drug_matches_manual.csv'}")
