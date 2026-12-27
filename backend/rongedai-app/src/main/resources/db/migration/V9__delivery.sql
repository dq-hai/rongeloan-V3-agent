CREATE TABLE catalog_epoch (
    id INT PRIMARY KEY,
    revision CHAR(36) NOT NULL
);
INSERT INTO catalog_epoch VALUES(1,UUID());

CREATE TABLE delivery_outbox (
    id CHAR(36) PRIMARY KEY,
    operation VARCHAR(60) NOT NULL,
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    sent_at DATETIME(3),
    attempts INT NOT NULL DEFAULT 0,
    INDEX idx_unsent(sent_at,created_at)
);
CREATE TABLE delivery_inbox (
    id CHAR(36) PRIMARY KEY,
    received_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    FOREIGN KEY(id) REFERENCES delivery_outbox(id)
);
CREATE TABLE operation_count (
    operation VARCHAR(60) PRIMARY KEY,
    total BIGINT NOT NULL
);
