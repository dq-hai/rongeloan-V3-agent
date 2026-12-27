CREATE TABLE customer_revision (
    customer_id BIGINT NOT NULL,
    version BIGINT NOT NULL,
    actor_id BIGINT NOT NULL,
    profile JSON NOT NULL,
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    PRIMARY KEY(customer_id,version),
    FOREIGN KEY(customer_id) REFERENCES customer(id),
    FOREIGN KEY(actor_id) REFERENCES staff(id)
);
ALTER TABLE stored_file ADD COLUMN customer_id BIGINT,
    ADD CONSTRAINT fk_customer_file FOREIGN KEY(customer_id) REFERENCES customer(id);
