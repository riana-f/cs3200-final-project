"""
02_build_drug_tables.py  (Samantha, slice 2: drugs and name resolution)

Combines the three matching passes into the final, load-ready tables:

  pass 2  data/processed/drug_matches_auto.csv     (ChEMBL auto matches)
  pass 3  data/processed/drug_matches_manual.csv   (Sara's hand matches)
  + intervention propagation: names on the SAME (non-combination) intervention
    are the same drug, so "Donanemab (LY3002813)" links both names even if
    only one matched ChEMBL.

Writes (data/processed/), loaded by sql/02_drugs.sql:
  drug.csv          drug_id, drug_name, chembl_id, match_method, is_diagnostic
  drug_alias.csv    alias, drug_id
  trial_drug.csv    nct_id, drug_id, intervention_type, is_combination
  match_stats.csv   numbers for the name-resolution slide

Safe to rerun any time (e.g. after Sara pushes more manual matches).
Run from the repo root:
    python scripts/02_build_drug_tables.py
"""

import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd

P = Path("data/processed")
CHEMBL_DB = Path("data/raw/chembl/chembl_37/chembl_37_sqlite/chembl_37.db")

names = pd.read_csv(P / "drug_names.csv", dtype=str).fillna("")
auto = pd.read_csv(P / "drug_matches_auto.csv", dtype=str).fillna("")
manual = pd.read_csv(P / "drug_matches_manual.csv", dtype=str).fillna("")

names["is_combination"] = names["is_combination"] == "True"
names["is_diagnostic"] = names["is_diagnostic"] == "True"

# ---------------------------------------------------------------------------
# 1. Per-name ChEMBL IDs from passes 2 and 3
# ---------------------------------------------------------------------------
name_ids = {}       # normalized_name -> tuple of chembl ids
name_method = {}    # normalized_name -> how it was resolved
pref_names = {}     # chembl_id -> preferred name

for r in auto.itertuples(index=False):
    name_ids[r.normalized_name] = (r.chembl_id,)
    name_method[r.normalized_name] = r.match_method
    pref_names[r.chembl_id] = r.chembl_pref_name

excluded, imaging = set(), set()
for r in manual.itertuples(index=False):
    note = r.notes.strip().lower()
    if "not a drug" in note:
        excluded.add(r.normalized_name)
    if "imaging" in note:
        imaging.add(r.normalized_name)
    ids = tuple(sorted(i.strip().upper() for i in r.manual_chembl_id.split(";") if i.strip()))
    if ids:
        name_ids[r.normalized_name] = ids
        name_method[r.normalized_name] = "manual"

names = names[~names["normalized_name"].isin(excluded)]

# Look up preferred names for hand-entered IDs
missing = {i for ids in name_ids.values() for i in ids if i not in pref_names}
if missing and CHEMBL_DB.exists():
    con = sqlite3.connect(CHEMBL_DB)
    q = ",".join("?" * len(missing))
    for cid, pref in con.execute(
        f"SELECT chembl_id, pref_name FROM molecule_dictionary WHERE chembl_id IN ({q})",
        list(missing),
    ):
        pref_names[cid] = pref or cid
    con.close()

# ---------------------------------------------------------------------------
# 2. Group names that sit on the same non-combination intervention
#    (union-find), then let unmatched names inherit their group's match
# ---------------------------------------------------------------------------
parent = {}


def find(x):
    parent.setdefault(x, x)
    while parent[x] != x:
        parent[x] = parent[parent[x]]
        x = parent[x]
    return x


def union(a, b):
    parent[find(a)] = find(b)


for _, grp in names[~names["is_combination"]].groupby("intervention_id"):
    members = grp["normalized_name"].unique()
    for m in members[1:]:
        union(members[0], m)
for n in names["normalized_name"].unique():
    find(n)

components = defaultdict(set)
for n in names["normalized_name"].unique():
    components[find(n)].add(n)

trials_per_name = names.groupby("normalized_name")["nct_id"].nunique().to_dict()
METHOD_RANK = ["exact", "compact", "salt", "manual", "intervention", "none"]

drug_key = {}       # normalized_name -> drug key (one key = one drug, or a combo's parts)
for comp in components.values():
    id_sets = {name_ids[n] for n in comp if n in name_ids}
    if len(id_sets) == 1:                       # everyone agrees -> share it
        ids = next(iter(id_sets))
        for n in comp:
            if n not in name_ids:
                name_ids[n] = ids
                name_method[n] = "intervention"
            drug_key[n] = ids
    else:                                       # none matched, or conflicting matches
        unmatched = sorted(n for n in comp if n not in name_ids)
        label = max(unmatched, key=lambda n: trials_per_name.get(n, 0)) if unmatched else None
        for n in comp:
            drug_key[n] = name_ids[n] if n in name_ids else ("name:" + label,)
            name_method.setdefault(n, "none")

# ---------------------------------------------------------------------------
# 3. Build the drug table (one row per ChEMBL ID, or per unmatched group)
# ---------------------------------------------------------------------------
diag_names = set(names.loc[names["is_diagnostic"], "normalized_name"]) | imaging

drug_rows, drug_id_of = [], {}


def get_drug_id(key, member_names):
    if key in drug_id_of:
        return drug_id_of[key]
    did = len(drug_rows) + 1
    drug_id_of[key] = did
    if key.startswith("name:"):
        drug_rows.append({"drug_id": did, "drug_name": key[5:], "chembl_id": "",
                          "match_method": "none", "is_diagnostic": 0})
    else:
        drug_rows.append({"drug_id": did, "drug_name": (pref_names.get(key) or member_names[0]).lower(),
                          "chembl_id": key, "match_method": "none", "is_diagnostic": 0})
    return did


name_to_drugs = defaultdict(set)   # normalized_name -> drug_ids (2+ for combinations)
for n, keys in drug_key.items():
    for k in keys:
        name_to_drugs[n].add(get_drug_id(k, [n]))

# drug-level match method = best method among its names; diagnostic if any name is
best = defaultdict(lambda: "none")
diag = defaultdict(bool)
for n, dids in name_to_drugs.items():
    for d in dids:
        m = name_method.get(n, "none")
        if METHOD_RANK.index(m) < METHOD_RANK.index(best[d]):
            best[d] = m
        diag[d] |= n in diag_names
for row in drug_rows:
    row["match_method"] = best[row["drug_id"]]
    row["is_diagnostic"] = int(diag[row["drug_id"]])

drug = pd.DataFrame(drug_rows)

# ---------------------------------------------------------------------------
# 4. Aliases: every normalized name + the ChEMBL preferred name + the ChEMBL ID
# ---------------------------------------------------------------------------
alias_rows = [{"alias": n, "drug_id": d} for n, dids in name_to_drugs.items() for d in dids]
for row in drug_rows:
    alias_rows.append({"alias": row["drug_name"], "drug_id": row["drug_id"]})
    if row["chembl_id"]:
        alias_rows.append({"alias": row["chembl_id"].lower(), "drug_id": row["drug_id"]})
drug_alias = pd.DataFrame(alias_rows).drop_duplicates()
drug_alias = drug_alias[drug_alias["alias"].str.len().between(1, 255)]

# ---------------------------------------------------------------------------
# 5. trial_drug: which drugs each trial tested
# ---------------------------------------------------------------------------
td_rows = []
for r in names.itertuples(index=False):
    for d in name_to_drugs[r.normalized_name]:
        td_rows.append({"nct_id": r.nct_id, "drug_id": d,
                        "intervention_type": r.intervention_type.upper(),
                        "is_combination": int(r.is_combination)})
trial_drug = (pd.DataFrame(td_rows)
              .sort_values("is_combination", ascending=False)
              .drop_duplicates(["nct_id", "drug_id"])
              .sort_values(["nct_id", "drug_id"]))

drug.to_csv(P / "drug.csv", index=False)
drug_alias.to_csv(P / "drug_alias.csv", index=False)
trial_drug.to_csv(P / "trial_drug.csv", index=False)

# ---------------------------------------------------------------------------
# 6. Match statistics for the slide
# ---------------------------------------------------------------------------
all_names = names["normalized_name"].unique()
method_counts = Counter(name_method.get(n, "none") for n in all_names)
total = len(all_names)
stats = []
for label, keys in [("automatic (ChEMBL)", ["exact", "compact", "salt"]),
                    ("by hand (Sara)", ["manual"]),
                    ("via same intervention", ["intervention"]),
                    ("unmatched", ["none"])]:
    n = sum(method_counts[k] for k in keys)
    stats.append({"how_resolved": label, "names": n, "percent": round(100 * n / total, 1)})
stats = pd.DataFrame(stats)
stats.to_csv(P / "match_stats.csv", index=False)

print(stats.to_string(index=False))
print(f"\nDistinct names:            {total:,}")
print(f"Drugs (drug table rows):   {len(drug):,}  ({(drug['chembl_id'] != '').sum():,} with a ChEMBL ID)")
print(f"Imaging/diagnostic drugs:  {drug['is_diagnostic'].sum():,}")
print(f"Aliases:                   {len(drug_alias):,}")
print(f"Trial-drug links:          {len(trial_drug):,} across {trial_drug['nct_id'].nunique():,} trials")
print(f"Excluded as 'not a drug':  {len(excluded):,} names")
print("\nWrote drug.csv, drug_alias.csv, trial_drug.csv, match_stats.csv in data/processed/")
