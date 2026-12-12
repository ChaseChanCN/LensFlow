BEGIN;

-- Running upgrade a8c0e2f4b656 -> c9d1e3f5a767

CREATE TABLE wechat_identities (
    appid VARCHAR(32) NOT NULL, 
    openid_digest VARCHAR(64) NOT NULL, 
    user_id INTEGER NOT NULL, 
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
    consented_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
    consent_version VARCHAR(40) NOT NULL, 
    PRIMARY KEY (appid, openid_digest), 
    CONSTRAINT uq_wechat_app_user UNIQUE (appid, user_id), 
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE wechat_phone_proofs (
    token_digest VARCHAR(64) NOT NULL, 
    appid VARCHAR(32) NOT NULL, 
    openid_digest VARCHAR(64) NOT NULL, 
    phone VARCHAR(16) NOT NULL, 
    purpose VARCHAR(8) NOT NULL, 
    attempts INTEGER NOT NULL, 
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
    expires_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
    consumed_at TIMESTAMP WITHOUT TIME ZONE, 
    PRIMARY KEY (token_digest), 
    CONSTRAINT ck_wechat_proof_purpose CHECK (purpose IN ('enroll','link')), 
    CONSTRAINT ck_wechat_proof_attempts CHECK (attempts BETWEEN 0 AND 5)
);

CREATE INDEX ix_wechat_phone_proofs_expires_at ON wechat_phone_proofs (expires_at);

CREATE TABLE wechat_code_uses (
    code_digest VARCHAR(64) NOT NULL, 
    kind VARCHAR(8) NOT NULL, 
    state VARCHAR(12) NOT NULL, 
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
    expires_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
    PRIMARY KEY (code_digest), 
    CONSTRAINT ck_wechat_code_kind CHECK (kind IN ('phone','login')), 
    CONSTRAINT ck_wechat_code_state CHECK (state IN ('pending','succeeded','rejected','unknown'))
);

CREATE INDEX ix_wechat_code_uses_expires_at ON wechat_code_uses (expires_at);

CREATE TABLE wechat_rate_buckets (
    key VARCHAR(64) NOT NULL, 
    count INTEGER NOT NULL, 
    expires_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
    PRIMARY KEY (key), 
    CONSTRAINT ck_wechat_rate_count CHECK (count >= 0)
);

CREATE INDEX ix_wechat_rate_buckets_expires_at ON wechat_rate_buckets (expires_at);

UPDATE alembic_version SET version_num='c9d1e3f5a767' WHERE alembic_version.version_num = 'a8c0e2f4b656';

COMMIT;

