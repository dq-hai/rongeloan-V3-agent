CREATE TABLE agent_report (
    id CHAR(36) PRIMARY KEY,
    case_id VARCHAR(64) NOT NULL,
    case_version BIGINT NOT NULL,
    author BIGINT NOT NULL,
    digest CHAR(64) NOT NULL,
    status ENUM('PENDING','CHECKED','RETURNED') NOT NULL DEFAULT 'PENDING',
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    reviewed_at DATETIME(3),
    FOREIGN KEY(author) REFERENCES staff(id),
    FOREIGN KEY(case_id) REFERENCES loan_case(id),
    INDEX idx_agent_history(author,created_at)
);
