CREATE TABLE agent_action (
  id CHAR(36) PRIMARY KEY,
  author BIGINT NOT NULL,
  kind VARCHAR(20) NOT NULL,
  payload JSON,
  expires BIGINT NOT NULL,
  status VARCHAR(16) NOT NULL,
  receipt JSON,
  FOREIGN KEY (author) REFERENCES staff(id),
  INDEX action_expiry(status,expires)
);
