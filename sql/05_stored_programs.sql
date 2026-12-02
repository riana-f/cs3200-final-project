-- 05_stored_programs.sql
-- All triggers, procedures, and functions. Loaded last so every table exists.
-- Each person adds their own section below. Don't edit other sections.

USE trial_and_error;

DELIMITER //

-- ===== Michelle: phase/status validation trigger =====

-- validate_trial_insert: checks every new trial before it's added. Rejects
-- statuses that aren't real ClinicalTrials.gov statuses and phases that
-- phase_num() can't read (NULL and 'NA' are allowed).
--   INSERT INTO trial (nct_id, brief_title, phase, overall_status)
--   VALUES ('NCT99999999', 'Test trial', 'PHASE7', 'COMPLETED');  -- fails

DROP TRIGGER IF EXISTS validate_trial_insert //
CREATE TRIGGER validate_trial_insert
BEFORE INSERT ON trial
FOR EACH ROW
BEGIN
    SET NEW.overall_status = UPPER(TRIM(NEW.overall_status));

    IF NEW.overall_status NOT IN (
        'COMPLETED', 'TERMINATED', 'WITHDRAWN', 'SUSPENDED',
        'RECRUITING', 'ACTIVE_NOT_RECRUITING', 'NOT_YET_RECRUITING',
        'ENROLLING_BY_INVITATION', 'UNKNOWN'
    ) THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Invalid status: must be a ClinicalTrials.gov status such as COMPLETED or TERMINATED';
    END IF;

    IF NEW.phase IS NOT NULL
       AND UPPER(NEW.phase) <> 'NA'
       AND phase_num(NEW.phase) IS NULL THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Invalid phase: use a label like PHASE1, PHASE1/PHASE2, or NA';
    END IF;
END //

-- ===== Samantha: get_drug_history(alias) procedure =====

-- phase_num(phase): turns any phase label into a sortable number, so phases
-- can be compared with < and >. Works on AACT labels ('PHASE1/PHASE2',
-- 'EARLY_PHASE1') and cleaned ones ('Phase 1/Phase 2'). NA/unknown -> NULL.
--   Early 1 = 0.5, 1 = 1, 1/2 = 1.5, 2 = 2, 2/3 = 2.5, 3 = 3, 4 = 4
DROP FUNCTION IF EXISTS phase_num //
CREATE FUNCTION phase_num(p VARCHAR(50))
RETURNS DECIMAL(3,1)
DETERMINISTIC
BEGIN
    DECLARE x VARCHAR(50);
    SET x = REPLACE(REPLACE(REPLACE(REPLACE(UPPER(COALESCE(p, '')),
            ' ', ''), '_', ''), '-', ''), 'PHASE', '');
    RETURN CASE x
        WHEN 'EARLY1' THEN 0.5
        WHEN '0'      THEN 0.5
        WHEN '1'      THEN 1.0
        WHEN '1/2'    THEN 1.5
        WHEN '2'      THEN 2.0
        WHEN '2/3'    THEN 2.5
        WHEN '3'      THEN 3.0
        WHEN '4'      THEN 4.0
        ELSE NULL
    END;
END //

-- get_drug_history(name): give it ANY name for a drug (brand, generic, salt,
-- company code, or ChEMBL ID) and get every trial of that drug, ordered by
-- phase. Spaces, hyphens and capitals are ignored, so 'LY3002813',
-- 'ly-3002813' and 'Donanemab' all return the same history.
--   CALL get_drug_history('LY3002813');
DROP PROCEDURE IF EXISTS get_drug_history //
CREATE PROCEDURE get_drug_history(IN p_name VARCHAR(255))
BEGIN
    DECLARE v_key VARCHAR(255);
    SET v_key = REGEXP_REPLACE(LOWER(TRIM(p_name)), '[^a-z0-9]', '');

    IF NOT EXISTS (
        SELECT 1 FROM drug_alias
        WHERE REGEXP_REPLACE(alias, '[^a-z0-9]', '') = v_key
    ) THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'No drug found with that name or code';
    END IF;

    SELECT d.drug_name,
           d.chembl_id,
           t.nct_id,
           t.phase,
           t.overall_status,
           t.start_date,
           t.completion_date,
           td.is_combination
    FROM drug d
    JOIN trial_drug td ON td.drug_id = d.drug_id
    JOIN trial t       ON t.nct_id   = td.nct_id
    WHERE d.drug_id IN (
        SELECT drug_id FROM drug_alias
        WHERE REGEXP_REPLACE(alias, '[^a-z0-9]', '') = v_key
    )
    ORDER BY d.drug_name,
             phase_num(t.phase) IS NULL,   -- unknown phases last
             phase_num(t.phase),
             t.start_date;
END //



-- ===== Riana: termination_rate(mechanism_class) function =====

-- termination_rate(class_name): of the finished trials (completed or
-- terminated) that tested drugs in that mechanism class, the percent that were
-- terminated early. Same rules as Query 5: imaging agents excluded, each trial
-- counted once. Returns NULL for a class that doesn't exist or has no
-- finished trials.
--   SELECT termination_rate('Anti-amyloid');
--   SELECT class_name, termination_rate(class_name) FROM mechanism_class;
DROP FUNCTION IF EXISTS termination_rate //
CREATE FUNCTION termination_rate(p_class VARCHAR(50))
RETURNS DECIMAL(5,1)
READS SQL DATA
BEGIN
    DECLARE v_finished INT;
    DECLARE v_terminated INT;

    SELECT COUNT(DISTINCT t.nct_id),
           COUNT(DISTINCT CASE WHEN t.overall_status = 'TERMINATED'
                               THEN t.nct_id END)
      INTO v_finished, v_terminated
    FROM trial t
    JOIN trial_drug td      ON td.nct_id = t.nct_id
    JOIN drug d             ON d.drug_id = td.drug_id
    JOIN drug_mechanism dm  ON dm.drug_id = d.drug_id
    JOIN mechanism_class mc ON mc.class_id = dm.class_id
    WHERE mc.class_name = p_class
      AND t.overall_status IN ('COMPLETED', 'TERMINATED')
      AND d.is_diagnostic = FALSE;

    IF v_finished = 0 THEN
        RETURN NULL;
    END IF;
    RETURN ROUND(100 * v_terminated / v_finished, 1);
END //

DELIMITER ;
