CREATE TABLE strategy_control (
  id TINYINT PRIMARY KEY CHECK(id=1),
  latest INT NOT NULL DEFAULT 0,
  published INT,
  FOREIGN KEY(published) REFERENCES risk_strategy(version)
);
INSERT INTO strategy_control(id) VALUES(1);
ALTER TABLE risk_strategy ADD COLUMN actor_id BIGINT, ADD FOREIGN KEY (actor_id) REFERENCES staff(id);
ALTER TABLE risk_evaluation ADD COLUMN actor_id BIGINT, ADD FOREIGN KEY (actor_id) REFERENCES staff(id);
ALTER TABLE loan_case ADD COLUMN initial_facts JSON;
CREATE INDEX idx_case_state_owner ON loan_case(customer_id,state,created_at);
ALTER TABLE risk_action ADD COLUMN evaluation_id BIGINT, ADD FOREIGN KEY (evaluation_id) REFERENCES risk_evaluation(id);
