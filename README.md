# Trial and Error: Linking Clinical and Target Data to Understand Alzheimer's Drug Failure

Michelle Muddasu, Riana Fazir, Samantha Loomis, Sara Ghodekar

A MySQL database of Alzheimer's drug trials (from AACT), with drug names resolved and linked to targets and mechanisms (from ChEMBL).

## Repo layout

| Folder / file | What goes there | Owner |
|---|---|---|
| `build_all.sql` | Runs every SQL file in order. Builds the whole DB from scratch. | Michelle |
| `sql/00_setup.sql` | Creates the database. | Michelle |
| `sql/01_trials.sql` | trial, condition, trial_condition, stop_reason_category | Michelle |
| `sql/02_drugs.sql` | drug, drug_alias, trial_drug | Samantha |
| `sql/03_targets.sql` | target, mechanism_class, drug_mechanism | Riana |
| `sql/04_sponsors_sites.sql` | sponsor, trial_sponsor, site, trial_site | Sara |
| `sql/05_stored_programs.sql` | Triggers, procedures, functions (all of them, loaded last) | Everyone |
| `scripts/` | Python/cleaning scripts. Prefix with your slice number, e.g. `02_normalize_drug_names.py` | Everyone |
| `data/raw/` | AACT and ChEMBL downloads. **Not committed** (too big). Get them from the shared Drive. | — |
| `data/processed/` | Small cleaned CSVs that the SQL files load (master nct_id list, manual drug matches, mechanism-class mapping, stop-reason categories). **Committed.** | Everyone |
| `queries/queries.sql` | Final query set with English explanations as comments | Riana |
| `docs/ai_log/` | One file per person on how you used AI | Everyone |
| `docs/eer/` | EER diagram (MySQL Workbench `.mwb` + exported PNG) | Michelle |
| `backup/` | Final database dump (`mysqldump`) | Michelle |

## Conventions

- MySQL 8, `snake_case` everywhere.
- `nct_id` is `VARCHAR(11)` in every table.
- `drug_id` (INT, auto-increment) is the drug primary key. `chembl_id` is a separate nullable column.
- Only edit your own `sql/0X_*.sql` file. Shared file (`05_stored_programs.sql`): add your section, don't touch others'.
- Pull before you start working, commit small, push often.

## Load order (why it matters)

Foreign keys mean tables must exist before anything references them:
`01_trials` → `02_drugs` (trial_drug references trial) → `03_targets` (drug_mechanism references drug) → `04_sponsors_sites` (references trial) → `05_stored_programs`.

## How to build the database

1. Download the raw data from the shared Drive into `data/raw/` (see `data/raw/README.md`).
2. Enable local file loading once (needed for `LOAD DATA LOCAL INFILE`):
   ```sql
   SET GLOBAL local_infile = 1;
   ```
3. From the **repo root** in a terminal:
   ```bash
   mysql --local-infile=1 -u root -p < build_all.sql
   ```
   Run it from the terminal, not MySQL Workbench: Workbench's script editor doesn't support `SOURCE`, and the file paths are relative to the repo root.

## Final backup

```bash
mysqldump -u root -p --routines --triggers trial_and_error > backup/trial_and_error_backup.sql
```
