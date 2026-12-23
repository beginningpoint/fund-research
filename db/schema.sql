-- MySQL 8.0.16+，在空库执行；不包含 DROP 或业务数据。

SET NAMES utf8mb4;

CREATE TABLE alert_rule (
	rule_id VARCHAR(64) NOT NULL,
	metric VARCHAR(48) NOT NULL,
	threshold NUMERIC(25, 8) NOT NULL,
	rating_value VARCHAR(40),
	comparison VARCHAR(5),
	version INTEGER NOT NULL DEFAULT '1',
	updated_at DATETIME,
	retired_at DATETIME,
	enabled BOOL NOT NULL,
	PRIMARY KEY (rule_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE app_user (
	user_id VARCHAR(64) NOT NULL,
	username VARCHAR(80) NOT NULL,
	password_hash VARCHAR(180) NOT NULL,
	display_name VARCHAR(80) NOT NULL,
	`role` VARCHAR(20) NOT NULL,
	PRIMARY KEY (user_id),
	CHECK (role IN ('admin','researcher')),
	UNIQUE (username)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE benchmark (
	benchmark_id VARCHAR(64) NOT NULL,
	name VARCHAR(120) NOT NULL,
	PRIMARY KEY (benchmark_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE fund_company (
	company_id VARCHAR(64) NOT NULL,
	name VARCHAR(120) NOT NULL,
	established_date DATE,
	size_cny NUMERIC(22, 2),
	size_date DATE,
	full_name VARCHAR(200),
	performance JSON,
	PRIMARY KEY (company_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE INDEX ix_fund_company_name ON fund_company (name);

CREATE TABLE fund_manager (
	manager_id VARCHAR(64) NOT NULL,
	name VARCHAR(100) NOT NULL,
	career_start DATE,
	education VARCHAR(100),
	tenure_return NUMERIC(20, 10),
	representative_ids JSON,
	PRIMARY KEY (manager_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE INDEX ix_fund_manager_name ON fund_manager (name);

CREATE TABLE audit_log (
	log_id VARCHAR(64) NOT NULL,
	actor_id VARCHAR(64),
	actor_name VARCHAR(80) NOT NULL,
	action VARCHAR(50) NOT NULL,
	resource_type VARCHAR(50) NOT NULL,
	resource_id VARCHAR(64) NOT NULL,
	summary VARCHAR(255) NOT NULL,
	trace_id VARCHAR(64),
	created_at DATETIME NOT NULL,
	PRIMARY KEY (log_id),
	FOREIGN KEY(actor_id) REFERENCES app_user (user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE INDEX ix_audit_log_created_at ON audit_log (created_at);

CREATE INDEX ix_audit_log_trace_id ON audit_log (trace_id);

CREATE TABLE benchmark_quote (
	benchmark_id VARCHAR(64) NOT NULL,
	trade_date DATE NOT NULL,
	close NUMERIC(20, 8) NOT NULL,
	open_price NUMERIC(20, 8),
	high NUMERIC(20, 8),
	low NUMERIC(20, 8),
	volume NUMERIC(22, 2),
	PRIMARY KEY (benchmark_id, trade_date),
	CHECK (close > 0),
	FOREIGN KEY(benchmark_id) REFERENCES benchmark (benchmark_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE fund (
	fund_id VARCHAR(64) NOT NULL,
	fund_code VARCHAR(32) NOT NULL,
	fund_name VARCHAR(160) NOT NULL,
	company_id VARCHAR(64),
	benchmark_id VARCHAR(64),
	fund_type VARCHAR(24),
	is_listed_etf BOOL COMMENT '是否场内 ETF，NULL 表示未确认',
	risk_level VARCHAR(2),
	established_date DATE,
	management_fee_rate NUMERIC(20, 10),
	custody_fee_rate NUMERIC(20, 10),
	subscription_status VARCHAR(16) NOT NULL,
	redemption_status VARCHAR(16) NOT NULL,
	rating VARCHAR(40),
	is_complex BOOL COMMENT 'NULL 表示准入分类待核验',
	complexity_reason VARCHAR(255),
	tags JSON NOT NULL,
	source_name VARCHAR(120) NOT NULL,
	PRIMARY KEY (fund_id),
	CHECK (fund_type IN ('equity','mixed','bond','index_etf','money_market','other')),
	CHECK (risk_level IN ('R1','R2','R3','R4','R5')),
	CHECK (management_fee_rate >= 0 AND custody_fee_rate >= 0),
	CHECK (subscription_status IN ('open','suspended','unknown')),
	CHECK (redemption_status IN ('open','suspended','unknown')),
	UNIQUE (fund_code),
	FOREIGN KEY(company_id) REFERENCES fund_company (company_id),
	FOREIGN KEY(benchmark_id) REFERENCES benchmark (benchmark_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE INDEX ix_fund_fund_type ON fund (fund_type);

CREATE TABLE research_portfolio (
	portfolio_id VARCHAR(64) NOT NULL,
	owner_id VARCHAR(64) NOT NULL,
	name VARCHAR(100) NOT NULL,
	description VARCHAR(500) NOT NULL DEFAULT '',
	criteria JSON NOT NULL,
	data_date DATE,
	updated_at DATETIME,
	version INTEGER NOT NULL DEFAULT '1',
	created_at DATETIME NOT NULL,
	PRIMARY KEY (portfolio_id),
	UNIQUE (owner_id, name),
	FOREIGN KEY(owner_id) REFERENCES app_user (user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE sync_job (
	job_id VARCHAR(64) NOT NULL,
	job_type VARCHAR(20) NOT NULL,
	status VARCHAR(20) NOT NULL,
	progress_percent INTEGER NOT NULL,
	data_date DATE,
	requested_by VARCHAR(64) NOT NULL,
	created_at DATETIME NOT NULL,
	started_at DATETIME,
	finished_at DATETIME,
	error_message VARCHAR(240),
	PRIMARY KEY (job_id),
	CHECK (progress_percent BETWEEN 0 AND 100),
	CHECK (status IN ('queued','running','succeeded','failed')),
	FOREIGN KEY(requested_by) REFERENCES app_user (user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE user_session (
	digest VARCHAR(64) NOT NULL,
	user_id VARCHAR(64) NOT NULL,
	expires_at DATETIME NOT NULL,
	PRIMARY KEY (digest),
	FOREIGN KEY(user_id) REFERENCES app_user (user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE INDEX ix_user_session_expires_at ON user_session (expires_at);

CREATE TABLE announcement (
	announcement_id VARCHAR(64) NOT NULL,
	fund_id VARCHAR(64) NOT NULL,
	title VARCHAR(255) NOT NULL,
	published_date DATE NOT NULL,
	source_name VARCHAR(150) NOT NULL,
	source_url VARCHAR(1000) NOT NULL,
	body_text TEXT NOT NULL,
	PRIMARY KEY (announcement_id),
	FOREIGN KEY(fund_id) REFERENCES fund (fund_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE INDEX ix_notice_date ON announcement (fund_id, published_date);

CREATE TABLE diagnosis_cache (
	fund_id VARCHAR(64) NOT NULL,
	data_date DATE NOT NULL,
	model_version VARCHAR(64) NOT NULL,
	result JSON NOT NULL,
	generated_at DATETIME,
	created_at DATETIME NOT NULL,
	PRIMARY KEY (fund_id, data_date, model_version),
	FOREIGN KEY(fund_id) REFERENCES fund (fund_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE etf_quote (
	fund_id VARCHAR(64) NOT NULL,
	trade_date DATE NOT NULL,
	open_price NUMERIC(20, 8) NOT NULL,
	high NUMERIC(20, 8) NOT NULL,
	low NUMERIC(20, 8) NOT NULL,
	close NUMERIC(20, 8) NOT NULL,
	volume NUMERIC(22, 2),
	PRIMARY KEY (fund_id, trade_date),
	CHECK (low > 0 AND low <= open_price AND open_price <= high),
	CHECK (low <= close AND close <= high),
	CHECK (volume >= 0),
	FOREIGN KEY(fund_id) REFERENCES fund (fund_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE fund_alert (
	alert_id VARCHAR(64) NOT NULL,
	rule_id VARCHAR(64) NOT NULL,
	fund_id VARCHAR(64) NOT NULL,
	reason VARCHAR(255) NOT NULL,
	triggered_at DATETIME NOT NULL,
	resolved_at DATETIME,
	resolved_by VARCHAR(64),
	resolution_note TEXT,
	library_entry_id VARCHAR(64),
	evidence JSON COMMENT '触发时的规则版本、阈值、观测值和统计区间',
	active_key VARCHAR(135),
	PRIMARY KEY (alert_id),
	FOREIGN KEY(rule_id) REFERENCES alert_rule (rule_id),
	FOREIGN KEY(fund_id) REFERENCES fund (fund_id),
	FOREIGN KEY(resolved_by) REFERENCES app_user (user_id),
	UNIQUE (active_key)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE INDEX ix_alert_active ON fund_alert (resolved_at, triggered_at);

CREATE TABLE fund_attribution (
	fund_id VARCHAR(64) NOT NULL,
	period_start DATE NOT NULL,
	period_end DATE NOT NULL,
	model_name VARCHAR(128) NOT NULL,
	model_version VARCHAR(80),
	selection_score NUMERIC(20, 10),
	timing_score NUMERIC(20, 10),
	style_exposures JSON NOT NULL,
	PRIMARY KEY (fund_id, period_start, period_end),
	CHECK (period_start <= period_end),
	FOREIGN KEY(fund_id) REFERENCES fund (fund_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE fund_nav (
	fund_id VARCHAR(64) NOT NULL,
	nav_date DATE NOT NULL,
	unit_nav NUMERIC(20, 8) NOT NULL,
	adjusted_nav NUMERIC(20, 8) NOT NULL COMMENT '分红再投复权净值',
	PRIMARY KEY (fund_id, nav_date),
	CHECK (unit_nav > 0 AND adjusted_nav > 0),
	FOREIGN KEY(fund_id) REFERENCES fund (fund_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE fund_size (
	fund_id VARCHAR(64) NOT NULL,
	report_date DATE NOT NULL,
	disclosed_at DATE NOT NULL,
	size_cny NUMERIC(22, 2) NOT NULL,
	PRIMARY KEY (fund_id, report_date),
	CHECK (size_cny >= 0 AND disclosed_at >= report_date),
	FOREIGN KEY(fund_id) REFERENCES fund (fund_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE fund_snapshot (
	fund_id VARCHAR(64) NOT NULL,
	nav_date DATE,
	unit_nav NUMERIC(20, 8),
	daily_return NUMERIC(20, 10),
	return_1y NUMERIC(20, 10),
	return_1m NUMERIC(20, 10),
	return_3m NUMERIC(20, 10),
	return_6m NUMERIC(20, 10),
	return_3y NUMERIC(20, 10),
	drawdown_3y NUMERIC(20, 10),
	risk_3y JSON,
	windows JSON,
	as_of_date DATE,
	calculation_version VARCHAR(80),
	max_drawdown NUMERIC(20, 10),
	latest_size_date DATE,
	latest_size_cny NUMERIC(22, 2),
	average_size_4q_cny NUMERIC(22, 2),
	period_start DATE,
	period_end DATE,
	metrics JSON NOT NULL,
	radar JSON NOT NULL,
	peer_category VARCHAR(80),
	peer_count INTEGER,
	scoring_version VARCHAR(80),
	external_as_of_date DATE COMMENT '数据组提供的外部指标日期，不随净值刷新',
	PRIMARY KEY (fund_id),
	CHECK (max_drawdown >= 0 AND latest_size_cny >= 0),
	FOREIGN KEY(fund_id) REFERENCES fund (fund_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE INDEX ix_fund_snapshot_drawdown_3y ON fund_snapshot (drawdown_3y);

CREATE INDEX ix_fund_snapshot_latest_size_cny ON fund_snapshot (latest_size_cny);

CREATE INDEX ix_fund_snapshot_max_drawdown ON fund_snapshot (max_drawdown);

CREATE INDEX ix_fund_snapshot_return_1m ON fund_snapshot (return_1m);

CREATE INDEX ix_fund_snapshot_return_1y ON fund_snapshot (return_1y);

CREATE INDEX ix_fund_snapshot_return_3m ON fund_snapshot (return_3m);

CREATE INDEX ix_fund_snapshot_return_3y ON fund_snapshot (return_3y);

CREATE INDEX ix_fund_snapshot_return_6m ON fund_snapshot (return_6m);

CREATE TABLE fund_tenure (
	fund_id VARCHAR(64) NOT NULL,
	manager_id VARCHAR(64) NOT NULL,
	start_date DATE NOT NULL,
	end_date DATE,
	PRIMARY KEY (fund_id, manager_id, start_date),
	FOREIGN KEY(fund_id) REFERENCES fund (fund_id),
	FOREIGN KEY(manager_id) REFERENCES fund_manager (manager_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE INDEX ix_manager_active ON fund_tenure (manager_id, end_date);

CREATE TABLE holding_report (
	report_id VARCHAR(64) NOT NULL,
	fund_id VARCHAR(64) NOT NULL,
	report_date DATE NOT NULL,
	disclosed_at DATE NOT NULL,
	asset_allocation JSON NOT NULL,
	industries JSON NOT NULL,
	PRIMARY KEY (report_id),
	UNIQUE (fund_id, report_date),
	CHECK (disclosed_at >= report_date),
	FOREIGN KEY(fund_id) REFERENCES fund (fund_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE library_application (
	application_id VARCHAR(64) NOT NULL,
	fund_id VARCHAR(64) NOT NULL,
	request_type VARCHAR(10) NOT NULL,
	status VARCHAR(12) NOT NULL,
	pending_fund VARCHAR(64),
	alert_id VARCHAR(64),
	library_entry_id VARCHAR(64),
	reason TEXT NOT NULL,
	due_diligence TEXT,
	applicant_id VARCHAR(64) NOT NULL,
	reviewer_id VARCHAR(64),
	decision_comment TEXT,
	created_at DATETIME NOT NULL,
	decided_at DATETIME,
	PRIMARY KEY (application_id),
	CHECK (request_type IN ('entry','exit')),
	CHECK (status IN ('pending','approved','rejected')),
	CHECK ((status='pending' AND pending_fund IS NOT NULL AND pending_fund=fund_id) OR (status<>'pending' AND pending_fund IS NULL)),
	CHECK (reviewer_id IS NULL OR reviewer_id <> applicant_id),
	FOREIGN KEY(fund_id) REFERENCES fund (fund_id),
	UNIQUE (pending_fund),
	FOREIGN KEY(applicant_id) REFERENCES app_user (user_id),
	FOREIGN KEY(reviewer_id) REFERENCES app_user (user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE INDEX ix_app_owner ON library_application (applicant_id, status, created_at);

CREATE INDEX ix_app_status ON library_application (status, created_at);

CREATE INDEX ix_library_application_alert_id ON library_application (alert_id);

CREATE INDEX ix_library_application_library_entry_id ON library_application (library_entry_id);

CREATE TABLE portfolio_member (
	portfolio_id VARCHAR(64) NOT NULL,
	fund_id VARCHAR(64) NOT NULL,
	position INTEGER NOT NULL,
	snapshot JSON,
	PRIMARY KEY (portfolio_id, fund_id),
	UNIQUE (portfolio_id, position),
	FOREIGN KEY(portfolio_id) REFERENCES research_portfolio (portfolio_id),
	FOREIGN KEY(fund_id) REFERENCES fund (fund_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE sync_log (
	log_id VARCHAR(64) NOT NULL,
	job_id VARCHAR(64) NOT NULL,
	level VARCHAR(12) NOT NULL,
	message VARCHAR(255) NOT NULL,
	created_at DATETIME NOT NULL,
	PRIMARY KEY (log_id),
	FOREIGN KEY(job_id) REFERENCES sync_job (job_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE INDEX ix_job_time ON sync_log (job_id, created_at);

CREATE TABLE sync_state (
	id INTEGER NOT NULL,
	data_date DATE,
	last_success_at DATETIME,
	active_job_id VARCHAR(64),
	PRIMARY KEY (id),
	CHECK (id = 1),
	FOREIGN KEY(active_job_id) REFERENCES sync_job (job_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE watchlist (
	user_id VARCHAR(64) NOT NULL,
	fund_id VARCHAR(64) NOT NULL,
	note TEXT NOT NULL,
	created_at DATETIME NOT NULL,
	updated_at DATETIME NOT NULL,
	PRIMARY KEY (user_id, fund_id),
	FOREIGN KEY(user_id) REFERENCES app_user (user_id),
	FOREIGN KEY(fund_id) REFERENCES fund (fund_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE fund_holding (
	report_id VARCHAR(64) NOT NULL,
	security_code VARCHAR(40) NOT NULL,
	security_name VARCHAR(100) NOT NULL,
	weight NUMERIC(20, 10),
	market_value_cny NUMERIC(22, 2),
	PRIMARY KEY (report_id, security_code),
	FOREIGN KEY(report_id) REFERENCES holding_report (report_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE fund_library (
	fund_id VARCHAR(64) NOT NULL,
	library_entry_id VARCHAR(64) NOT NULL,
	application_id VARCHAR(64),
	entered_at DATETIME NOT NULL,
	due_diligence TEXT NOT NULL,
	PRIMARY KEY (fund_id),
	FOREIGN KEY(fund_id) REFERENCES fund (fund_id),
	UNIQUE (library_entry_id),
	UNIQUE (application_id),
	FOREIGN KEY(application_id) REFERENCES library_application (application_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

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

INSERT INTO sync_state (id) VALUES (1);
