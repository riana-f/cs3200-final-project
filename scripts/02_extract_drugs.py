"""
02_extract_drugs.py  (Samantha, slice 2: drugs and name resolution)

Reads the raw AACT flat files and produces two small CSVs in data/processed/:

  alzheimer_nct_ids_draft.csv   Interventional Alzheimer's trials (temporary,
                                until Michelle's master list replaces it)
  drug_names.csv                Every drug/biological name for those trials,
                                one row per name, with a normalized version
                                ready for ChEMBL matching

Run from the repo root:
    python scripts/02_extract_drugs.py
"""

import re
from pathlib import Path

import pandas as pd

RAW = Path("data/raw/aact")
OUT = Path("data/processed")
OUT.mkdir(parents=True, exist_ok=True)


def read_aact(name, cols):
    """AACT files are pipe-delimited with a header row and no quoting."""
    return pd.read_csv(
        RAW / f"{name}.txt",
        sep="|",
        usecols=cols,
        dtype=str,
        # default quoting: reads every row (QUOTE_NONE dropped 22)
        on_bad_lines="warn",
        low_memory=False,
    )


# ---------------------------------------------------------------------------
# 1. Find interventional Alzheimer's trials
# ---------------------------------------------------------------------------
cond = read_aact("conditions", ["nct_id", "name"])
mesh = read_aact("browse_conditions", ["nct_id", "mesh_term"])
studies = read_aact("studies", ["nct_id", "study_type"])

alz_from_cond = cond.loc[cond["name"].str.contains("alzheimer", case=False, na=False), "nct_id"]
alz_from_mesh = mesh.loc[mesh["mesh_term"].str.contains("alzheimer", case=False, na=False), "nct_id"]
alz_ids = set(alz_from_cond)  # MeSH auto-tags are unreliable (e.g. amyloid heart trials tagged as Alzheimer's)

interventional = set(
    studies.loc[studies["study_type"].str.upper() == "INTERVENTIONAL", "nct_id"]
)
alz_ids &= interventional

pd.DataFrame(sorted(alz_ids), columns=["nct_id"]).to_csv(
    OUT / "alzheimer_nct_ids_draft.csv", index=False
)

# ---------------------------------------------------------------------------
# 2. Pull drug and biological interventions (plus their other names)
# ---------------------------------------------------------------------------
iv = read_aact("interventions", ["id", "nct_id", "intervention_type", "name"])
iv = iv[iv["nct_id"].isin(alz_ids)]
iv = iv[iv["intervention_type"].str.upper().isin(["DRUG", "BIOLOGICAL"])]
iv = iv.rename(columns={"id": "intervention_id", "name": "raw_name"})

other = read_aact("intervention_other_names", ["nct_id", "intervention_id", "name"])
other = other[other["intervention_id"].isin(iv["intervention_id"])]
other = other.rename(columns={"name": "raw_name"})
other = other.merge(iv[["intervention_id", "intervention_type"]], on="intervention_id")

iv["source"] = "intervention"
other["source"] = "other_name"
names = pd.concat([iv, other], ignore_index=True)

# ---------------------------------------------------------------------------
# 3. Drop placebos and similar non-drug comparators
# ---------------------------------------------------------------------------
PLACEBO = re.compile(r"placebo|sugar pill|dummy|sham|vehicle", re.I)

# Generic placeholders that aren't a specific drug
JUNK_NAMES = {
    "study drug", "study medication", "investigational product", "investigational drug",
    "active drug", "active", "drug", "treatment", "standard care", "standard of care",
    "usual care", "control", "day", "days", "week", "weeks", "dose", "doses",
}

# PET/SPECT imaging agents: used to SEE amyloid/tau, not to treat Alzheimer's.
# Flagged (not dropped) so the team can decide whether to exclude them.
DIAGNOSTIC = re.compile(
    r"florbetapir|florbetaben|flutemetamol|flortaucipir|pittsburgh compound|\bpib\b|"
    r"av-?45|av-?1451|mk-?6240|pi-?2620|\bfdg\b|fluorodeoxyglucose|"
    r"\b18f\b|\bf ?-?18\b|\[18f\]|\b11c\b|\bc-?11\b|99m ?tc|technetium|gadolinium|"
    r"tracer|radioligand|contrast agent",
    re.I,
)
placebo_ids = set(names.loc[names["raw_name"].str.contains(PLACEBO, na=False), "intervention_id"])
names = names[~names["intervention_id"].isin(placebo_ids)]

# ---------------------------------------------------------------------------
# 4. Normalize names
# ---------------------------------------------------------------------------
DOSE = re.compile(
    r"\b\d+(\.\d+)?\s*(mg/kg|mg/ml|mg|mcg|µg|ug|g|ml|iu|units?|%)\b", re.I
)
FORM_ROUTE = re.compile(
    r"\b(iv|intravenous|oral|orally|subcutaneous|sc|im|intramuscular|intranasal|"
    r"transdermal|patch|tablets?|capsules?|injection|infusion|solution|"
    r"suspension|extended[- ]release|er|xr|sr|daily|once|twice|bid|qd|tid|"
    r"injections|infusions|tablet|per|a day|times|weekly|monthly|"
    r"low dose|high dose|dose)\b",
    re.I,
)


ISOTOPE = re.compile(r"\[?\b(18f|f-?18|11c|c-?11)\b\]?\s*-?", re.I)
PREFIX = re.compile(r"^(active|drug|biological|experimental)\s*:\s*", re.I)


def normalize(name):
    s = str(name).lower()
    s = PREFIX.sub("", s)
    s = ISOTOPE.sub(" ", s)
    s = DOSE.sub(" ", s)
    s = FORM_ROUTE.sub(" ", s)
    s = re.sub(r"[^\w\s\-]", " ", s)   # drop punctuation except hyphens
    s = re.sub(r"\s+", " ", s).strip(" -")
    return s


rows = []
for r in names.itertuples(index=False):
    raw = str(r.raw_name)
    pieces = [raw]

    # A code name in parentheses, e.g. "Donanemab (LY3002813)", becomes its own alias
    for inside in re.findall(r"\(([^)]*)\)", raw):
        pieces.append(inside)
    without_parens = re.sub(r"\([^)]*\)", " ", raw)
    if without_parens != raw:
        pieces[0] = without_parens

    for piece in pieces:
        # Combinations like "donepezil + memantine" or "carbidopa/levodopa"
        parts = re.split(r"\s*\+\s*|\s*/\s*|\bplus\b", piece)
        is_combo = len(parts) > 1
        for part in parts:
            norm = normalize(part)
            if len(norm) >= 3 and norm not in JUNK_NAMES:  # skip "a", "1", "day", "study drug"
                rows.append({
                    "nct_id": r.nct_id,
                    "intervention_id": r.intervention_id,
                    "intervention_type": r.intervention_type,
                    "source": r.source,
                    "raw_name": raw,
                    "normalized_name": norm,
                    "is_combination": is_combo,
                    "is_diagnostic": bool(DIAGNOSTIC.search(raw)),
                })

out = pd.DataFrame(rows).drop_duplicates(subset=["intervention_id", "normalized_name"])
out.to_csv(OUT / "drug_names.csv", index=False)

# ---------------------------------------------------------------------------
# 5. Summary
# ---------------------------------------------------------------------------
print(f"Alzheimer's interventional trials:   {len(alz_ids):,}")
print(f"Drug/biological interventions kept:  {iv['intervention_id'].nunique() - len(placebo_ids & set(iv['intervention_id'])):,}")
print(f"Placebo interventions dropped:       {len(placebo_ids):,}")
print(f"Name rows written:                   {len(out):,}")
print(f"Distinct normalized names:           {out['normalized_name'].nunique():,}")
print(f"Names flagged as imaging/diagnostic:  {out.loc[out['is_diagnostic'], 'normalized_name'].nunique():,}")
print("\nMost common normalized names:")
print(out["normalized_name"].value_counts().head(15).to_string())
print(f"\nWrote {OUT/'alzheimer_nct_ids_draft.csv'} and {OUT/'drug_names.csv'}")
