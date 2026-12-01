# Manual drug matching (pass 3) — assigned to Sara

File: `data/processed/drug_matches_manual.csv`

These are drug names the scripts couldn't match to ChEMBL automatically.
The list is sorted with the names used in the **most trials first**. Do the top
of the list carefully; names used in only one trial matter much less.

## How to fill in each row

1. Look up the name (often a company code like `ct1812` or `axs-05`) on
   ChEMBL search: https://www.ebi.ac.uk/chembl/ (or Google "<code> drug").
2. Find the drug's real name and its ChEMBL ID (looks like `CHEMBL12345`).
3. Paste it into `manual_chembl_id`.
4. Use `notes` when there's no single ID:

| Situation | manual_chembl_id | notes |
|---|---|---|
| Found it | `CHEMBL12345` | (optional) real name, e.g. `zervimesine` |
| Combination drug (e.g. axs-05 = dextromethorphan + bupropion) | `CHEMBL1;CHEMBL2` (separate with `;`) | `combination` |
| Imaging/scan agent | blank | `imaging agent` |
| Not a drug (vaccine for COVID, procedure, supplement blend, etc.) | blank | `not a drug` or what it is |
| Real drug, but not in ChEMBL | blank | `no ChEMBL record` |
| Can't tell | blank | `unsure` + what you found |

Keep `notes` to the short labels above where possible, so we can count them
for the match-statistics slide.

## Workflow

```bash
git pull                                  # get the latest file first
# edit data/processed/drug_matches_manual.csv in VS Code
#   (or Google Sheets -> File > Download > CSV; avoid Excel, it mangles IDs)
git add data/processed/drug_matches_manual.csv
git commit -m "Manual drug matches"
git push
```

Push often (e.g. every 20–30 rows) so work isn't lost.
Only Sara edits this file, to avoid merge conflicts. Rerunning the matching
script keeps everything already filled in.
