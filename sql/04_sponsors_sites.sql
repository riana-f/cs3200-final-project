-- 04_sponsors_sites.sql
-- Owner: Sara
-- Tables: sponsor, trial_sponsor, site, trial_site
-- Depends on: 01_trials (trial.nct_id)
-- Loads from: data/processed/sponsors_clean.csv, data/processed/sites_dedup.csv

USE trial_and_error;

-- ============ DDL ============
CREATE TABLE sponsor (
    sponsor_id INT AUTO_INCREMENT PRIMARY KEY,
    sponsor_name VARCHAR(255) NOT NULL,
    agency_class VARCHAR(100)
);

CREATE TABLE trial_sponsor (
    trial_sponsor_id INT AUTO_INCREMENT PRIMARY KEY,
    nct_id VARCHAR(11) NOT NULL,
    sponsor_id INT NOT NULL,
    lead_or_collaborator VARCHAR(20),
    FOREIGN KEY (nct_id) REFERENCES trial(nct_id),
    FOREIGN KEY (sponsor_id) REFERENCES sponsor(sponsor_id)
);

CREATE TABLE site (
    site_id INT AUTO_INCREMENT PRIMARY KEY,
    site_name VARCHAR(255),
    city VARCHAR(100),
    state VARCHAR(100),
    country VARCHAR(100)
);

CREATE TABLE trial_site (
    trial_site_id INT AUTO_INCREMENT PRIMARY KEY,
    nct_id VARCHAR(11) NOT NULL,
    site_id INT NOT NULL,
    FOREIGN KEY (nct_id) REFERENCES trial(nct_id),
    FOREIGN KEY (site_id) REFERENCES site(site_id)
);


-- ============ LOAD ============
-- LOAD DATA LOCAL INFILE 'data/processed/...csv'
--   INTO TABLE ...
--   FIELDS TERMINATED BY ',' ENCLOSED BY '"'
--   LINES TERMINATED BY '\n'
--   IGNORE 1 LINES;
