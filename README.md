# Trial and Error: Linking Clinical and Target Data to Understand Alzheimer's Drug Failure

Group 6: Michelle Muddasu, Riana Fazir, Samantha Loomis, Sara Ghodekar

A MySQL database of Alzheimer's drug trials (from AACT), with drug names resolved to one record per drug and linked to biological targets and mechanisms of action (from ChEMBL). It lets us trace drugs across trial phases and compare how often trials are terminated across drug mechanisms, targets and sponsors.

## Repo layout

| Folder / file | What's there | Owner |
|---|---|---|
| `build_all.sql` | Runs every SQL file in order. Builds the whole database from scratch. | Michelle |
| `sql/00_setup.sql` | Creates the database. | Michelle |
| `sql/01_trials.sql` | trial, stop_reason_category, condition_term, trial_condition | Michelle |
| `sql/02_drugs.sql` | drug, drug_alias, trial_drug | Samantha |
| `sql/03_targets.sql` | target, mechanism_class, drug_mechanism | Riana |
| `sql/04_sponsors_sites.sql` | sponsor, trial_sponsor, site, trial_site | Sara |
| `sql/05_stored_programs.sql` | Trigger (`validate_trial_insert`), function (`phase_num`, `termination_rate`), procedure (`get_drug_history`). Loaded last. | Everyone |
| `queries/queries.sql` | Final query set with plain-English explanations as comments | Riana |
| `scripts/` | Python scripts that produce the CSVs in `data/processed/`, prefixed with their slice number | Everyone |
| `data/raw/` | AACT flat files. **Not committed** (too big); see "Regenerating the data" below. | — |
| `data/processed/` | Cleaned CSVs that the SQL files load. **Committed**, so the database builds without the raw data. | Everyone |
| `docs/eer/` | EER diagram (MySQL Workbench `.mwb` + exported PNG) | Michelle |
| `backup/` | Final database dump (`mysqldump`) | Michelle |

The database has 14 tables. Imaging and diagnostic agents are flagged with `drug.is_diagnostic` and excluded from the drug and mechanism queries, since they are not treatments.

## Building the database

Everything the build needs is in the repo (`data/processed/`), so no downloads are required.

1. Enable local file loading once (needed for `LOAD DATA LOCAL INFILE`):
   ```sql
   SET GLOBAL local_infile = 1;
   ```
2. From the **repo root** in a terminal:
   ```bash
   mysql --local-infile=1 -u root -p < build_all.sql
   ```
   On a Mac, if `mysql` isn't found, use the full path: `/usr/local/mysql/bin/mysql`.

   Run it from the terminal, not MySQL Workbench: Workbench's script editor doesn't support `SOURCE`, and the file paths are relative to the repo root. The build ends by printing `Build complete`.

Load order matters because of foreign keys: `01_trials` → `02_drugs` (trial_drug references trial) → `03_targets` (drug_mechanism references drug) → `04_sponsors_sites` (references trial) → `05_stored_programs`.

## Restoring from the backup instead

```bash
mysql -u root -p -e "CREATE DATABASE IF NOT EXISTS trial_and_error"
mysql -u root -p trial_and_error < backup/trial_and_error_backup.sql
```

## Regenerating the data (optional)

Only needed to rebuild `data/processed/` from the original sources.

- **AACT** (https://aact.ctti-clinicaltrials.org): download the pipe-delimited flat files into `data/raw/aact/`. The slice 1, 2 and 4 scripts read from there.
- **ChEMBL** (https://www.ebi.ac.uk/chembl/): `scripts/03_targets_extract.py` pulls mechanisms and targets through the ChEMBL web API (`pip install chembl_webresource_client pandas`), so it needs an internet connection but no download. Mechanism classes come from keyword rules plus hand-reviewed overrides (`MANUAL_CLASS`) in that script.

Run the scripts from the repo root, in slice order, then rebuild the database.

## Conventions

- MySQL 8, `snake_case` everywhere.
- `nct_id` is `VARCHAR(11)` in every table.
- `drug_id` (INT) is the drug primary key. `chembl_id` is a separate nullable column, since not every drug matches ChEMBL.

## Final backup

```bash
mysqldump -u root -p --routines --triggers trial_and_error > backup/trial_and_error_backup.sql
```

`--routines` is required: without it, the dump leaves out the stored procedure and functions.

## How we used AI

We used AI tools (Claude by Anthropic, and ChatGPT by OpenAI) as allowed by the assignment. We are responsible for the design and results, and we checked AI output against the data throughout.

**Writing code.** Claude helped write the trial extraction script and the ChEMBL extraction script, the SQL for the trial and mechanism slices (tables and load statements), two of the analysis queries, and the `termination_rate` function. ChatGPT and Claude helped with SQL syntax for the sponsor and site queries, including JOINs and aggregation, and Claude helped with the database backup commands.

**Designing and classifying.** ChatGPT helped brainstorm how to organize the sponsor and site data into tables. Claude suggested keyword rules and categories for two classifications: the reasons trials stopped, and the grouping of drug mechanisms into classes. We reviewed both by hand. For stop reasons, Michelle corrected 73 of the 289 and added four categories, cutting "Other/unclear" from 81 to 8. For mechanisms, Riana set the final class for each drug the rules couldn't place. For drug names, Samantha hand-matched the names that automatic normalization and ChEMBL synonym matching couldn't resolve.

**Debugging.** Claude helped troubleshoot a MySQL Workbench CSV import error and track down two data problems: non-Alzheimer's trials (amyloidosis and myeloma) in the draft trial list, and the most-tested drugs (donepezil, memantine, galantamine) missing their mechanisms because ChEMBL records them under their salt forms.

**How we checked.** We confirmed row counts after every build, verified that the master trial list matched the draft list, checked the trigger's status list against the real data, compared the sponsor and site structure against the project requirements and schema, and ran every query to review its results.
