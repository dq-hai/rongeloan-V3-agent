ALTER TABLE loan_case ADD COLUMN funding_requester BIGINT,
 ADD FOREIGN KEY (funding_requester) REFERENCES staff(id);
ALTER TABLE ledger_entry ADD COLUMN snapshot JSON;
CREATE TABLE collection_task (
  case_id VARCHAR(64) PRIMARY KEY,
  assignee BIGINT NOT NULL,
  next_contact DATE NOT NULL,
  promised_on DATE,
  version BIGINT NOT NULL DEFAULT 1,
  FOREIGN KEY (case_id) REFERENCES loan_case(id),
  FOREIGN KEY (assignee) REFERENCES staff(id),
  INDEX idx_tasks(assignee,next_contact)
);
ALTER TABLE collection_note ADD COLUMN promised_on DATE;
INSERT INTO role_permission VALUES ('REVIEW','finance.request'),('MANAGER','collection.assign');
