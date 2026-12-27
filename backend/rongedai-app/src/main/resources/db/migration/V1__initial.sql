-- MySQL 8.4. Currency amounts are CNY; percentages use percentage points.
CREATE TABLE department (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  name VARCHAR(80) NOT NULL UNIQUE
);
CREATE TABLE staff (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  username VARCHAR(64) NOT NULL UNIQUE,
  display_name VARCHAR(100) NOT NULL,
  password_hash VARCHAR(255) NOT NULL,
  department_id BIGINT,
  status ENUM('PENDING','ACTIVE','FROZEN') NOT NULL DEFAULT 'PENDING',
  auth_version INT NOT NULL DEFAULT 1,
  failed_attempts INT NOT NULL DEFAULT 0,
  locked_until DATETIME(3),
  created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  FOREIGN KEY (department_id) REFERENCES department(id),
  INDEX idx_staff_dept (department_id,status)
);
CREATE TABLE app_role (
  code VARCHAR(32) PRIMARY KEY,
  name VARCHAR(60) NOT NULL UNIQUE,
  data_scope ENUM('SELF','DEPARTMENT','ALL') NOT NULL DEFAULT 'SELF'
);
CREATE TABLE staff_role (
  staff_id BIGINT NOT NULL,
  role_code VARCHAR(32) NOT NULL,
  PRIMARY KEY(staff_id,role_code),
  FOREIGN KEY (staff_id) REFERENCES staff(id),
  FOREIGN KEY (role_code) REFERENCES app_role(code)
);
CREATE TABLE role_permission (
  role_code VARCHAR(32) NOT NULL,
  permission_code VARCHAR(64) NOT NULL,
  PRIMARY KEY (role_code,permission_code),
  FOREIGN KEY (role_code) REFERENCES app_role(code)
);
CREATE TABLE login_session (
  id CHAR(36) PRIMARY KEY,
  staff_id BIGINT NOT NULL,
  refresh_hash CHAR(64) NOT NULL UNIQUE,
  expires_at DATETIME(3) NOT NULL,
  revoked_at DATETIME(3),
  FOREIGN KEY (staff_id) REFERENCES staff(id),
  INDEX idx_session_user(staff_id,revoked_at,expires_at)
);
CREATE TABLE audit_log (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  actor_id BIGINT,
  request_id VARCHAR(64) NOT NULL,
  action VARCHAR(60) NOT NULL,
  target_id VARCHAR(96),
  result VARCHAR(32) NOT NULL,
  details JSON,
  created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  FOREIGN KEY (actor_id) REFERENCES staff(id),
  INDEX idx_audit_actor(actor_id,created_at),
  INDEX idx_audit_target(target_id,created_at),
  INDEX idx_audit_request(request_id)
);
CREATE TABLE sys_setting (
  setting_key VARCHAR(64) PRIMARY KEY,
  payload JSON NOT NULL,
  version BIGINT NOT NULL DEFAULT 1
);
CREATE TABLE customer (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  code VARCHAR(64) NOT NULL UNIQUE,
  name VARCHAR(100) NOT NULL,
  owner_id BIGINT NOT NULL,
  department_id BIGINT NOT NULL,
  frozen BOOLEAN NOT NULL DEFAULT FALSE,
  watch BOOLEAN NOT NULL DEFAULT FALSE,
  version BIGINT NOT NULL DEFAULT 1,
  created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  FOREIGN KEY (owner_id) REFERENCES staff(id),
  FOREIGN KEY (department_id) REFERENCES department(id),
  INDEX idx_customer_name(department_id,name)
);
CREATE TABLE customer_detail (
  customer_id BIGINT PRIMARY KEY,
  profile JSON NOT NULL,
  birth_date DATE,
  employed_date DATE,
  FOREIGN KEY (customer_id) REFERENCES customer(id)
);
CREATE TABLE risk_action (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  customer_id BIGINT NOT NULL,
  actor_id BIGINT NOT NULL,
  action VARCHAR(48) NOT NULL,
  note VARCHAR(512) NOT NULL,
  created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  FOREIGN KEY (customer_id) REFERENCES customer(id),
  FOREIGN KEY (actor_id) REFERENCES staff(id),
  INDEX idx_risk_action(customer_id,created_at)
);
CREATE TABLE product (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  code VARCHAR(64) NOT NULL UNIQUE,
  active BOOLEAN NOT NULL DEFAULT FALSE,
  version INT NOT NULL DEFAULT 1
);
CREATE TABLE product_version (
  product_id BIGINT NOT NULL,
  version INT NOT NULL,
  name VARCHAR(100) NOT NULL,
  rate_pct DECIMAL(10,6) NOT NULL,
  fee_pct DECIMAL(10,6) NOT NULL,
  min_amount DECIMAL(18,2) NOT NULL,
  max_amount DECIMAL(18,2) NOT NULL,
  min_term INT NOT NULL,
  max_term INT NOT NULL,
  terms JSON NOT NULL,
  PRIMARY KEY(product_id,version),
  FOREIGN KEY (product_id) REFERENCES product(id),
  CHECK (min_term>0 AND min_term<=max_term),
  CHECK (min_amount>0 AND max_amount>=min_amount),
  CHECK (rate_pct>=0 AND fee_pct>=0 AND fee_pct<100)
);
CREATE TABLE risk_strategy (
  version INT PRIMARY KEY,
  rules JSON NOT NULL,
  status ENUM('DRAFT','PUBLISHED','RETIRED') NOT NULL,
  created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3)
);
CREATE TABLE loan_case (
  id VARCHAR(64) PRIMARY KEY,
  customer_id BIGINT NOT NULL,
  product_id BIGINT NOT NULL,
  product_version INT NOT NULL,
  strategy_version INT,
  creator_id BIGINT NOT NULL,
  state ENUM('DRAFT','INITIAL','SUPPLEMENT','REVIEW','CONTRACT','FUNDING','ACTIVE','SETTLED','REJECTED','WITHDRAWN') NOT NULL,
  amount DECIMAL(18,2) NOT NULL,
  term_months INT NOT NULL,
  approved_amount DECIMAL(18,2),
  approved_term INT,
  repayment_method VARCHAR(32) NOT NULL,
  details JSON NOT NULL,
  version BIGINT NOT NULL DEFAULT 1,
  funded_at DATETIME(3),
  created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  FOREIGN KEY (customer_id) REFERENCES customer(id),
  FOREIGN KEY (creator_id) REFERENCES staff(id),
  FOREIGN KEY (product_id,product_version) REFERENCES product_version(product_id,version),
  FOREIGN KEY (strategy_version) REFERENCES risk_strategy(version),
  INDEX idx_case_customer(customer_id,created_at),
  INDEX idx_case_queue(state,created_at),
  CHECK (amount>0 AND term_months>0),
  CHECK (approved_amount IS NULL OR approved_amount>0),
  CHECK (approved_term IS NULL OR approved_term>0)
);
CREATE TABLE approval_event (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  case_id VARCHAR(64) NOT NULL,
  actor_id BIGINT NOT NULL,
  from_state VARCHAR(32) NOT NULL,
  to_state VARCHAR(32) NOT NULL,
  action VARCHAR(40) NOT NULL,
  note VARCHAR(1024) NOT NULL,
  created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  FOREIGN KEY (case_id) REFERENCES loan_case(id),
  FOREIGN KEY (actor_id) REFERENCES staff(id),
  INDEX idx_history(case_id,id)
);
CREATE TABLE risk_evaluation (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  case_id VARCHAR(64) NOT NULL,
  strategy_version INT NOT NULL,
  evidence JSON NOT NULL,
  created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  FOREIGN KEY (case_id) REFERENCES loan_case(id),
  FOREIGN KEY (strategy_version) REFERENCES risk_strategy(version)
);
CREATE TABLE installment (
  case_id VARCHAR(64) NOT NULL,
  period_no INT NOT NULL,
  due_date DATE NOT NULL,
  principal DECIMAL(18,2) NOT NULL,
  interest DECIMAL(18,2) NOT NULL,
  paid_principal DECIMAL(18,2) NOT NULL DEFAULT 0,
  paid_interest DECIMAL(18,2) NOT NULL DEFAULT 0,
  version BIGINT NOT NULL DEFAULT 1,
  PRIMARY KEY(case_id,period_no),
  FOREIGN KEY (case_id) REFERENCES loan_case(id),
  INDEX idx_due(due_date,case_id),
  CHECK (period_no>0 AND paid_principal BETWEEN 0 AND principal AND paid_interest BETWEEN 0 AND interest)
);
CREATE TABLE ledger_entry (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  case_id VARCHAR(64) NOT NULL,
  channel VARCHAR(32) NOT NULL,
  reference_no VARCHAR(96) NOT NULL,
  kind ENUM('DISBURSE','REPAY','REVERSAL') NOT NULL,
  amount DECIMAL(18,2) NOT NULL,
  reversed_id BIGINT UNIQUE,
  actor_id BIGINT NOT NULL,
  created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  FOREIGN KEY (case_id) REFERENCES loan_case(id),
  FOREIGN KEY (actor_id) REFERENCES staff(id),
  UNIQUE (case_id,id),
  FOREIGN KEY (case_id,reversed_id) REFERENCES ledger_entry(case_id,id),
  UNIQUE (channel,reference_no),
  INDEX idx_ledger(case_id,created_at),
  CHECK (amount>0),
  CHECK ((kind='REVERSAL')=(reversed_id IS NOT NULL))
);
CREATE TABLE request_receipt (
  actor_id BIGINT NOT NULL,
  request_id VARCHAR(64) NOT NULL,
  payload_hash CHAR(64) NOT NULL,
  result JSON NOT NULL,
  created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (actor_id,request_id),
  FOREIGN KEY (actor_id) REFERENCES staff(id)
);
CREATE TABLE collection_note (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  case_id VARCHAR(64) NOT NULL,
  actor_id BIGINT NOT NULL,
  note VARCHAR(1024) NOT NULL,
  next_contact DATE,
  created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  FOREIGN KEY (case_id) REFERENCES loan_case(id),
  FOREIGN KEY (actor_id) REFERENCES staff(id),
  INDEX idx_followup(next_contact)
);
CREATE TABLE stored_file (
  id CHAR(36) PRIMARY KEY,
  owner_id BIGINT NOT NULL,
  case_id VARCHAR(64),
  object_key VARCHAR(250) NOT NULL UNIQUE,
  content_type VARCHAR(100) NOT NULL,
  bytes_size BIGINT NOT NULL,
  sha256 CHAR(64) NOT NULL,
  FOREIGN KEY (owner_id) REFERENCES staff(id),
  FOREIGN KEY (case_id) REFERENCES loan_case(id),
  CHECK (bytes_size>=0)
);
CREATE TABLE knowledge_document (
  code VARCHAR(64) NOT NULL,
  version INT NOT NULL,
  file_id CHAR(36) NOT NULL,
  title VARCHAR(150) NOT NULL,
  status ENUM('DRAFT','PUBLISHED','RETIRED') NOT NULL,
  access_scope VARCHAR(50) NOT NULL,
  PRIMARY KEY(code,version),
  FOREIGN KEY (file_id) REFERENCES stored_file(id)
);
CREATE TABLE import_stage (
  source_id VARCHAR(96) NOT NULL,
  record_type VARCHAR(40) NOT NULL,
  external_id VARCHAR(96) NOT NULL,
  payload JSON NOT NULL,
  issue VARCHAR(500),
  PRIMARY KEY(source_id,record_type,external_id)
);
