CREATE TABLE password_reset (
  staff_id BIGINT PRIMARY KEY,
  token_hash CHAR(64) NOT NULL UNIQUE,
  expires_at DATETIME(3) NOT NULL,
  FOREIGN KEY (staff_id) REFERENCES staff(id)
);
