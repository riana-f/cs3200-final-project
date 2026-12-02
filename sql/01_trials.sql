-- 01_trials.sql
-- Owner: Michelle
-- Tables: trial, condition_term, trial_condition, stop_reason_category 
-- Depends on: 00_setup
-- Loads from: data/processed/stop_reason_category.csv, trial.csv,
--             condition_term.csv, trial_condition.csv
--             (built by scripts/01_build_trial_tables.py)
USE trial_and_error;

-- ============ DDL ============

CREATE TABLE stop_reason_category (
    category_id    INT          PRIMARY KEY,
    category_name  VARCHAR(50)  NOT NULL UNIQUE   
);

CREATE TABLE trial (
    nct_id            VARCHAR(11)   PRIMARY KEY,
    brief_title       VARCHAR(500)  NOT NULL,
    phase             VARCHAR(30)   NULL,          
    overall_status    VARCHAR(30)   NOT NULL,      
    start_date        DATE          NULL,
    completion_date   DATE          NULL,
    enrollment        INT           NULL,
    why_stopped       VARCHAR(500)  NULL,          
    stop_category_id  INT           NULL,         
    CONSTRAINT fk_trial_stop FOREIGN KEY (stop_category_id)
        REFERENCES stop_reason_category (category_id)
);

CREATE TABLE condition_term (
    condition_id    INT           PRIMARY KEY,
    condition_name  VARCHAR(255)  NOT NULL UNIQUE  
);

CREATE TABLE trial_condition (
    nct_id        VARCHAR(11)  NOT NULL,
    condition_id  INT          NOT NULL,
    PRIMARY KEY (nct_id, condition_id),
    INDEX idx_tc_condition (condition_id),
    CONSTRAINT fk_tc_trial FOREIGN KEY (nct_id)
        REFERENCES trial (nct_id) ON DELETE CASCADE,
    CONSTRAINT fk_tc_condition FOREIGN KEY (condition_id)
        REFERENCES condition_term (condition_id) ON DELETE CASCADE
);



-- ============ LOAD ============


LOAD DATA LOCAL INFILE 'data/processed/stop_reason_category.csv'
    INTO TABLE stop_reason_category
    FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '"'
    LINES TERMINATED BY '\n'
    IGNORE 1 LINES
    (category_id, category_name);

-- Blank cells in the CSV become NULL instead of '' or 0
LOAD DATA LOCAL INFILE 'data/processed/trial.csv'
    INTO TABLE trial
    FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '"'
    LINES TERMINATED BY '\n'
    IGNORE 1 LINES
    (nct_id, brief_title, @phase, overall_status, @start_date, @completion_date,
     @enrollment, @why_stopped, @stop_category_id)
    SET phase            = NULLIF(@phase, ''),
        start_date       = NULLIF(@start_date, ''),
        completion_date  = NULLIF(@completion_date, ''),
        enrollment       = NULLIF(@enrollment, ''),
        why_stopped      = NULLIF(@why_stopped, ''),
        stop_category_id = NULLIF(@stop_category_id, '');

LOAD DATA LOCAL INFILE 'data/processed/condition_term.csv'
    INTO TABLE condition_term
    FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '"'
    LINES TERMINATED BY '\n'
    IGNORE 1 LINES
    (condition_id, condition_name);

LOAD DATA LOCAL INFILE 'data/processed/trial_condition.csv'
    INTO TABLE trial_condition
    FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '"'
    LINES TERMINATED BY '\n'
    IGNORE 1 LINES
    (nct_id, condition_id);

--  sanity check printed during build_all.sql
SELECT
    (SELECT COUNT(*) FROM trial)                              AS trials,
    (SELECT COUNT(*) FROM trial WHERE why_stopped IS NOT NULL) AS stopped_with_reason,
    (SELECT COUNT(*) FROM trial WHERE stop_category_id IS NOT NULL) AS stopped_categorized,
    (SELECT COUNT(*) FROM condition_term)                     AS conditions,
    (SELECT COUNT(*) FROM trial_condition)                    AS trial_condition_links;