-- Existing MySQL/MariaDB database: run once before starting the updated backend.
-- Existing records receive an empty description; no portfolio/member rows are deleted.
ALTER TABLE research_portfolio
    ADD COLUMN description VARCHAR(500) NOT NULL DEFAULT '';
