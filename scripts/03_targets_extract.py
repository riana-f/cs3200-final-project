"""
Slice 3 (Riana): pull mechanisms of action and targets for Alzheimer's drugs from ChEMBL.

Uses the ChEMBL web API, so no multi-gigabyte dump is needed.
Setup:  pip install chembl_webresource_client pandas
Run from the repo root:  python scripts/03_targets_extract.py

Outputs (in data/processed/):
  chembl_alz_indications.csv      drugs ChEMBL links to Alzheimer's, with max phase
  chembl_targets.csv              one row per target (loads into the target table)
  chembl_mechanisms_suggested.csv mechanisms with an auto-suggested class
                                  -> review by hand, save as chembl_mechanisms.csv
"""
import os
import pandas as pd
from chembl_webresource_client.new_client import new_client

OUT_DIR = "data/processed"
ALZ_MESH_ID = "D000544"  # MeSH ID for Alzheimer Disease

# Samantha's matched drugs, once she commits them. Adjust the file and column
# name to whatever she actually uses.
SAMANTHA_MATCHES = os.path.join(OUT_DIR, "drug_chembl_matches.csv")
SAMANTHA_ID_COLUMN = "chembl_id"

# First matching rule wins, so more specific classes come first.
# Text searched = mechanism of action + target name, lowercased.
CLASS_RULES = [
    ("Diagnostic / imaging", ["diagnostic", "contrast agent"]),
    ("Anti-amyloid", ["amyloid", "beta-secretase", "gamma-secretase"]),
    ("Anti-tau", ["tau"]),
    ("Cholinesterase inhibitor", ["cholinesterase"]),
    ("Cholinergic receptor", ["acetylcholine receptor", "nicotinic", "muscarinic"]),
    ("NMDA antagonist", ["nmda", "glutamate receptor ionotropic"]),
    ("Serotonergic", ["serotonin", "5-ht"]),
    ("Vascular", ["angiotensin", "l-type calcium", "guanylate cyclase",
                  "plasminogen", "chloride cotransporter"]),
    ("Other neurotransmitter / synaptic", [
        "dopamine", "adrenergic", "noradrenaline", "norepinephrine", "monoamine",
        "histamine", "gaba", "succinate semialdehyde", "orexin", "cannabinoid",
        "adenosine", "melatonin", "phosphodiesterase", "synaptic vesicle",
        "sodium channel", "n-type calcium"]),
    ("Hormone / nuclear receptor", [
        "estrogen", "progesterone", "glucocorticoid", "gonadotropin",
        "vitamin d", "retinoi", "11-beta-hydroxysteroid"]),
    ("Metabolic", [
        "insulin", "glucagon", "ppar", "peroxisome proliferator", "dipeptidyl",
        "hmg-coa", "cholesterol", "cholesteryl", "sodium/glucose"]),
    ("Kinase / growth factor", [
        "kinase", "growth factor receptor", "src inhibitor", "bcr/abl", "ephrin"]),
    ("Anti-inflammatory / immune", [
        "inflammat", "cyclooxygenase", "tnf", "interleukin", "complement",
        "colony-stimulating", "colony stimulating", "interferon", "cd38",
        "matrix metalloproteinase", "phospholipase a2", "semaphorin",
        "fk506", "crl4"]),
    ("Anti-infective", [
        "bacterial", "reverse transcriptase", "lanosterol", "cytochrome p450 51"]),
]
DEFAULT_CLASS = "Other"


def fetch_in(resource, field, ids, batch_size=50):
    """Query a ChEMBL resource for many IDs, in batches to keep URLs short."""
    rows = []
    for i in range(0, len(ids), batch_size):
        rows.extend(resource.filter(**{f"{field}__in": ids[i:i + batch_size]}))
    return pd.DataFrame(rows)


def suggest_class(row):
    text = f"{row['mechanism_of_action']} {row['target_name']}".lower()
    for class_name, keywords in CLASS_RULES:
        if any(k in text for k in keywords):
            return class_name
    return DEFAULT_CLASS


# 1. Drugs ChEMBL lists with an Alzheimer's indication
ind = pd.DataFrame(list(new_client.drug_indication.filter(mesh_id=ALZ_MESH_ID)))
ind = ind[["molecule_chembl_id", "max_phase_for_ind"]].drop_duplicates()
ind.to_csv(f"{OUT_DIR}/chembl_alz_indications.csv", index=False)
ids = set(ind["molecule_chembl_id"])
print(f"{len(ids)} drugs with an Alzheimer's indication in ChEMBL")

# 2. Add Samantha's matched drugs, if her file exists yet
if os.path.exists(SAMANTHA_MATCHES):
    matched = set(pd.read_csv(SAMANTHA_MATCHES)[SAMANTHA_ID_COLUMN].dropna())
    print(f"{len(matched - ids)} extra drugs added from Samantha's matches")
    ids |= matched
ids = sorted(ids)

# 3. Mechanisms of action
mech = fetch_in(new_client.mechanism, "molecule_chembl_id", ids)
mech = mech[["molecule_chembl_id", "mechanism_of_action",
             "action_type", "target_chembl_id"]].drop_duplicates()
print(f"{len(mech)} mechanism rows for {mech['molecule_chembl_id'].nunique()} drugs")

# 4. Targets
target_ids = sorted(mech["target_chembl_id"].dropna().unique())
targets = fetch_in(new_client.target, "target_chembl_id", target_ids)
targets = targets[["target_chembl_id", "pref_name",
                   "target_type", "organism"]].drop_duplicates()
targets.to_csv(f"{OUT_DIR}/chembl_targets.csv", index=False)
print(f"{len(targets)} targets")

# 5. Suggest a mechanism class for each row, for hand review
out = mech.merge(
    targets[["target_chembl_id", "pref_name"]].rename(columns={"pref_name": "target_name"}),
    on="target_chembl_id", how="left",
).fillna("")
out["suggested_class"] = out.apply(suggest_class, axis=1)
out["mechanism_class"] = out["suggested_class"]  # edit this column by hand
out.to_csv(f"{OUT_DIR}/chembl_mechanisms_suggested.csv", index=False)
print(out["suggested_class"].value_counts().to_string())
print("\nReview mechanism_class by hand, then save as chembl_mechanisms.csv")