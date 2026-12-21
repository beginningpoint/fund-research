-- 仅适用于 e54c825 版 MySQL 8。停服、备份并选中目标库后执行一次；DDL 会隐式提交。
-- 不删除过往申请或历史预警；旧系统未记录的出库批次不推测。执行后提交 recompute。
SET NAMES utf8mb4;
ALTER TABLE fund MODIFY is_complex BOOL NULL;

ALTER TABLE alert_rule
    ADD COLUMN rating_value VARCHAR(40),
    ADD COLUMN comparison VARCHAR(5),
    ADD COLUMN version INTEGER NOT NULL DEFAULT '1',
    ADD COLUMN updated_at DATETIME,
    ADD COLUMN retired_at DATETIME;

ALTER TABLE fund_company
    ADD COLUMN size_date DATE,
    ADD COLUMN full_name VARCHAR(200),
    ADD COLUMN performance JSON;

ALTER TABLE fund_manager
    ADD COLUMN tenure_return NUMERIC(20, 10),
    ADD COLUMN representative_ids JSON;

ALTER TABLE audit_log
    ADD COLUMN trace_id VARCHAR(64);

ALTER TABLE research_portfolio
    ADD COLUMN data_date DATE,
    ADD COLUMN updated_at DATETIME,
    ADD COLUMN version INTEGER NOT NULL DEFAULT '1';

ALTER TABLE diagnosis_cache
    ADD COLUMN generated_at DATETIME;

ALTER TABLE fund_alert
    ADD COLUMN resolved_by VARCHAR(64),
    ADD COLUMN resolution_note TEXT,
    ADD COLUMN library_entry_id VARCHAR(64),
    ADD COLUMN evidence JSON COMMENT '触发时的规则版本、阈值、观测值和统计区间',
    ADD COLUMN active_key VARCHAR(135);

ALTER TABLE fund_snapshot
    ADD COLUMN return_1m NUMERIC(20, 10),
    ADD COLUMN return_3m NUMERIC(20, 10),
    ADD COLUMN return_6m NUMERIC(20, 10),
    ADD COLUMN return_3y NUMERIC(20, 10),
    ADD COLUMN drawdown_3y NUMERIC(20, 10),
    ADD COLUMN risk_3y JSON,
    ADD COLUMN windows JSON,
    ADD COLUMN as_of_date DATE,
    ADD COLUMN calculation_version VARCHAR(80);

ALTER TABLE library_application
    ADD COLUMN alert_id VARCHAR(64),
    ADD COLUMN library_entry_id VARCHAR(64);

ALTER TABLE portfolio_member
    ADD COLUMN snapshot JSON;

ALTER TABLE fund_library
    ADD COLUMN library_entry_id VARCHAR(64) NULL;

CREATE INDEX ix_audit_log_trace_id ON audit_log (trace_id);

CREATE INDEX ix_fund_snapshot_drawdown_3y ON fund_snapshot (drawdown_3y);

CREATE INDEX ix_fund_snapshot_return_1m ON fund_snapshot (return_1m);

CREATE INDEX ix_fund_snapshot_return_3m ON fund_snapshot (return_3m);

CREATE INDEX ix_fund_snapshot_return_3y ON fund_snapshot (return_3y);

CREATE INDEX ix_fund_snapshot_return_6m ON fund_snapshot (return_6m);

CREATE INDEX ix_library_application_alert_id ON library_application (alert_id);

CREATE INDEX ix_library_application_library_entry_id ON library_application (library_entry_id);

CREATE TABLE library_history (
	library_entry_id VARCHAR(64) NOT NULL,
	fund_id VARCHAR(64) NOT NULL,
	application_id VARCHAR(64),
	entered_at DATETIME NOT NULL,
	due_diligence TEXT NOT NULL,
	exit_application_id VARCHAR(64),
	exited_at DATETIME,
	PRIMARY KEY (library_entry_id),
	FOREIGN KEY(fund_id) REFERENCES fund (fund_id),
	UNIQUE (application_id),
	FOREIGN KEY(application_id) REFERENCES library_application (application_id),
	UNIQUE (exit_application_id),
	FOREIGN KEY(exit_application_id) REFERENCES library_application (application_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE INDEX ix_history_fund ON library_history (fund_id, entered_at);

UPDATE alert_rule SET comparison=CASE metric WHEN 'latest_size_cny' THEN 'lt' ELSE 'gt' END,
    updated_at=UTC_TIMESTAMP();
UPDATE fund_library SET library_entry_id=REPLACE(UUID(),'-','');
ALTER TABLE fund_library MODIFY library_entry_id VARCHAR(64) NOT NULL, ADD UNIQUE (library_entry_id);
INSERT INTO library_history(library_entry_id,fund_id,application_id,entered_at,due_diligence)
    SELECT library_entry_id,fund_id,application_id,entered_at,due_diligence FROM fund_library;
UPDATE library_application a JOIN fund_library l ON l.fund_id=a.fund_id
    SET a.library_entry_id=l.library_entry_id
    WHERE a.application_id=l.application_id OR (a.status='pending' AND a.request_type='exit');
UPDATE fund_alert a JOIN fund_library l ON l.fund_id=a.fund_id
    SET a.library_entry_id=l.library_entry_id WHERE a.resolved_at IS NULL;
UPDATE fund_alert SET active_key=CONCAT(fund_id,':',rule_id) WHERE resolved_at IS NULL;
ALTER TABLE fund_alert ADD UNIQUE (active_key), ADD FOREIGN KEY (resolved_by) REFERENCES app_user(user_id);
UPDATE diagnosis_cache SET generated_at=created_at;
UPDATE research_portfolio SET updated_at=created_at;
