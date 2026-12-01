-- Older PostgreSQL baselines declare context_id NOT NULL but have no unique key.
CREATE UNIQUE INDEX IF NOT EXISTS uq_workspace_context_context_id
    ON workspace_context(context_id);

CREATE TABLE IF NOT EXISTS cx_context_merges (
    merge_id varchar(128) PRIMARY KEY,
    actor_id varchar(128) NOT NULL REFERENCES cx_principals(principal_id),
    idempotency_key varchar(128) NOT NULL,
    request_digest varchar(71) NOT NULL,
    source_branch_id bigint NOT NULL REFERENCES context_branches(branch_id),
    target_branch_id bigint NOT NULL REFERENCES context_branches(branch_id),
    fork_context_id bigint NOT NULL REFERENCES workspace_context(context_id),
    result_context_id bigint NOT NULL REFERENCES workspace_context(context_id),
    evidence_json varchar(32768) NOT NULL,
    created_at timestamp DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT uq_cx_context_merge_request UNIQUE (actor_id, idempotency_key),
    CONSTRAINT uq_cx_context_merge_source UNIQUE (source_branch_id),
    CONSTRAINT uq_cx_context_merge_result UNIQUE (result_context_id)
);
CREATE INDEX IF NOT EXISTS idx_cx_merges_target ON cx_context_merges(target_branch_id, created_at, merge_id);

CREATE TABLE IF NOT EXISTS cx_task_origins (
    plan_id bigint PRIMARY KEY,
    actor_id varchar(128) NOT NULL REFERENCES cx_principals(principal_id),
    security_domain_id varchar(128) NOT NULL REFERENCES cx_security_domains(security_domain_id),
    idempotency_key varchar(128) NOT NULL,
    request_digest varchar(71) NOT NULL,
    source_kind varchar(24) NOT NULL CHECK (source_kind IN ('CONTEXT','KNOWLEDGE','MEMORY','SOURCE','MESSAGE')),
    source_id varchar(128) NOT NULL,
    revision_id varchar(128) NOT NULL,
    source_digest varchar(71) NOT NULL,
    created_at timestamp DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT uq_cx_task_origin_request UNIQUE (actor_id, idempotency_key)
);
CREATE INDEX IF NOT EXISTS idx_cx_task_origins_source
    ON cx_task_origins(source_kind, source_id, revision_id, plan_id);
CREATE TABLE IF NOT EXISTS cx_task_sdd_links (
    plan_id bigint NOT NULL,
    revision_id varchar(128) NOT NULL REFERENCES cx_sdd_revisions(revision_id),
    revision_digest varchar(64) NOT NULL,
    actor_id varchar(128) NOT NULL REFERENCES cx_principals(principal_id),
    reason varchar(1000) NOT NULL,
    created_at timestamp DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT pk_cx_task_sdd_links PRIMARY KEY (plan_id, revision_id)
);
CREATE INDEX IF NOT EXISTS idx_cx_task_sdd_revision ON cx_task_sdd_links(revision_id, plan_id);

CREATE TABLE IF NOT EXISTS cx_task_business_links (
    object_id varchar(128) NOT NULL,
    plan_id bigint NOT NULL,
    security_domain_id varchar(128) NOT NULL REFERENCES cx_security_domains(security_domain_id),
    namespace varchar(64) NOT NULL,
    external_key varchar(128) NOT NULL,
    source_revision_id varchar(128) NOT NULL REFERENCES cx_agent_source_revisions(revision_id),
    source_digest varchar(64) NOT NULL,
    actor_id varchar(128) NOT NULL REFERENCES cx_principals(principal_id),
    created_at timestamp DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT pk_cx_task_business_links PRIMARY KEY (object_id, plan_id)
);
CREATE INDEX IF NOT EXISTS idx_cx_task_business_plan ON cx_task_business_links (plan_id, object_id);
CREATE INDEX IF NOT EXISTS IDX_CX_TASK_BUSINESS_SOURCE ON CX_TASK_BUSINESS_LINKS (SOURCE_REVISION_ID, OBJECT_ID);

CREATE TABLE IF NOT EXISTS CX_BUSINESS_RECEIPTS (
    SOURCE_REVISION_ID VARCHAR(128) PRIMARY KEY REFERENCES CX_AGENT_SOURCE_REVISIONS(REVISION_ID),
    OBJECT_ID VARCHAR(128) NOT NULL,
    PLAN_ID BIGINT NOT NULL,
    ATTEMPT_ID VARCHAR(128) NOT NULL REFERENCES CX_TASK_CONTINUITY_ATTEMPTS(ATTEMPT_ID),
    SOURCE_DIGEST VARCHAR(64) NOT NULL,
    OPERATION_KIND VARCHAR(16) NOT NULL CHECK (OPERATION_KIND IN ('READ','WRITE')),
    OUTCOME VARCHAR(16) NOT NULL CHECK (OUTCOME IN ('CONFIRMED','REJECTED')),
    ACTOR_ID VARCHAR(128) NOT NULL REFERENCES CX_PRINCIPALS(PRINCIPAL_ID),
    CREATED_AT TIMESTAMP DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT FK_CX_BUSINESS_RECEIPT_LINK FOREIGN KEY (OBJECT_ID, PLAN_ID)
        REFERENCES CX_TASK_BUSINESS_LINKS (OBJECT_ID, PLAN_ID)
);
CREATE INDEX IF NOT EXISTS IDX_CX_BUSINESS_RECEIPT_OBJECT ON CX_BUSINESS_RECEIPTS (OBJECT_ID, SOURCE_REVISION_ID);
CREATE INDEX IF NOT EXISTS IDX_CX_BUSINESS_RECEIPT_ATTEMPT ON CX_BUSINESS_RECEIPTS (ATTEMPT_ID, SOURCE_REVISION_ID);
REVOKE ALL ON cx_context_merges, cx_task_origins, cx_task_sdd_links, cx_task_business_links, cx_business_receipts FROM PUBLIC, ai_agent_runtime;

CREATE OR REPLACE FUNCTION public.cx_lock_context_branch() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $lock$
DECLARE branch_state varchar(32);
BEGIN
    IF NEW.branch_id IS NOT NULL THEN
        SELECT status INTO branch_state FROM public.context_branches
            WHERE branch_id=NEW.branch_id FOR UPDATE;
        IF branch_state IS DISTINCT FROM 'ACTIVE' THEN
            RAISE EXCEPTION 'Context Branch is not active';
        END IF;
    END IF;
    RETURN NEW;
END $lock$;
CREATE OR REPLACE TRIGGER cx_lock_context_branch BEFORE INSERT OR UPDATE OF branch_id
    ON public.workspace_context FOR EACH ROW EXECUTE FUNCTION public.cx_lock_context_branch();
REVOKE ALL ON FUNCTION public.cx_lock_context_branch() FROM PUBLIC, ai_agent_runtime;
