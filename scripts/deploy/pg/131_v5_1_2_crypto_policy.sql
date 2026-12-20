CREATE TABLE IF NOT EXISTS cx_crypto_policies (
    scope_id varchar(64) NOT NULL,
    policy_version integer NOT NULL,
    product_key varchar(64) NOT NULL,
    domain_id varchar(128) NOT NULL,
    subject_id varchar(128) NOT NULL,
    purpose varchar(64) NOT NULL,
    key_ref varchar(128) NOT NULL,
    key_version varchar(128) NOT NULL,
    provider_id varchar(64) NOT NULL,
    signature_mode varchar(24) NOT NULL,
    policy_status varchar(24) NOT NULL,
    created_by varchar(128) NOT NULL,
    created_at timestamp NOT NULL,
    PRIMARY KEY (scope_id, policy_version),
    CHECK (policy_version > 0)
);
CREATE TABLE IF NOT EXISTS cx_crypto_keys (
    key_ref varchar(128) NOT NULL,
    key_version varchar(128) NOT NULL,
    provider_id varchar(64) NOT NULL,
    algorithm_id varchar(48) NOT NULL,
    usage_kind varchar(32) NOT NULL,
    key_status varchar(24) NOT NULL,
    created_at timestamp NOT NULL,
    expires_at timestamp,
    PRIMARY KEY (key_ref, key_version)
);
CREATE TABLE IF NOT EXISTS cx_crypto_rotations (
    rotation_id varchar(64) NOT NULL,
    scope_id varchar(64) NOT NULL,
    from_version integer NOT NULL,
    to_version integer NOT NULL,
    requested_by varchar(128) NOT NULL,
    approved_by varchar(128),
    rotation_status varchar(24) NOT NULL,
    lease_owner varchar(128),
    lease_until timestamp,
    fence_no integer NOT NULL,
    resume_cursor varchar(256),
    requested_at timestamp NOT NULL,
    PRIMARY KEY (rotation_id),
    CHECK (requested_by <> approved_by),
    CHECK (to_version > from_version),
    UNIQUE (scope_id, to_version)
);
CREATE TABLE IF NOT EXISTS cx_crypto_node_acks (
    rotation_id varchar(64) NOT NULL,
    node_id varchar(128) NOT NULL,
    policy_digest varchar(64) NOT NULL,
    ack_status varchar(24) NOT NULL,
    ack_at timestamp NOT NULL,
    PRIMARY KEY (rotation_id, node_id)
);
CREATE TABLE IF NOT EXISTS cx_crypto_evidence (
    evidence_id varchar(64) NOT NULL,
    scope_id varchar(64) NOT NULL,
    policy_version integer NOT NULL,
    actor_id varchar(128) NOT NULL,
    correlation_id varchar(128) NOT NULL,
    operation_name varchar(48) NOT NULL,
    decision_code varchar(64) NOT NULL,
    object_digest varchar(64),
    observed_at timestamp NOT NULL,
    PRIMARY KEY (evidence_id)
);
