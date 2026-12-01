-- build_all.sql
-- Builds the full trial_and_error database from scratch.
-- Run from the repo root:  mysql --local-infile=1 -u root -p < build_all.sql
-- Order matters because of foreign keys. Maintained by Michelle.

SOURCE sql/00_setup.sql;
SOURCE sql/01_trials.sql;
SOURCE sql/02_drugs.sql;
SOURCE sql/03_targets.sql;
SOURCE sql/04_sponsors_sites.sql;
SOURCE sql/05_stored_programs.sql;

SELECT 'Build complete' AS status;
