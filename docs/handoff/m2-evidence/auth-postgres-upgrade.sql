BEGIN;

-- Running upgrade d0f2a4b6c878 -> e1a3b5c7d989

CREATE TABLE revoked_access_tokens (
    token_digest VARCHAR(64) NOT NULL, 
    user_id INTEGER NOT NULL, 
    expires_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
    revoked_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
    PRIMARY KEY (token_digest), 
    FOREIGN KEY(user_id) REFERENCES users (id)
);

CREATE INDEX ix_revoked_access_tokens_expires_at ON revoked_access_tokens (expires_at);

UPDATE alembic_version SET version_num='e1a3b5c7d989' WHERE alembic_version.version_num = 'd0f2a4b6c878';

COMMIT;

