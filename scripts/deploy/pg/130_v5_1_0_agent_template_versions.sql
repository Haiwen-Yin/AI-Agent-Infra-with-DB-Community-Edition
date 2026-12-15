-- Preserve published template snapshots and bind each request/Agent to one version.
CREATE TABLE IF NOT EXISTS cx_agent_template_versions (
    template_version_id varchar(256) PRIMARY KEY,
    template_id varchar(128) NOT NULL,
    version_no integer NOT NULL,
    display_name varchar(256) NOT NULL,
    category varchar(64) NOT NULL,
    risk_level varchar(32) NOT NULL,
    content_json text NOT NULL,
    content_digest varchar(64) NOT NULL,
    status varchar(32) NOT NULL,
    change_reason varchar(2000) NOT NULL,
    created_by varchar(128) NOT NULL,
    created_at timestamp NOT NULL DEFAULT current_timestamp,
    published_by varchar(128),
    published_at timestamp,
    UNIQUE (template_id, version_no)
);
CREATE INDEX IF NOT EXISTS idx_cx_agent_template_versions_state
    ON cx_agent_template_versions(template_id, status, version_no);
ALTER TABLE cx_native_provision_requests
    ADD COLUMN IF NOT EXISTS template_version_id varchar(256);
ALTER TABLE cx_native_agents
    ADD COLUMN IF NOT EXISTS template_version_id varchar(256);

INSERT INTO cx_agent_template_versions(
    template_version_id, template_id, version_no, display_name, category, risk_level,
    content_json, content_digest, status, change_reason, created_by, published_by, published_at
)
SELECT 'ATV_LEGACY_' || t.template_id, t.template_id, 1, t.display_name,
       CASE WHEN t.template_key LIKE 'office-%' THEN 'ENTERPRISE_OFFICE'
            WHEN t.template_kind = 'BUSINESS' THEN 'GENERAL' ELSE 'PLATFORM' END,
       'LOW', t.content_json, t.content_digest, t.status,
       'Preserve the pre-v5.1.0 published definition as its immutable initial version',
       'SYSTEM_MIGRATION', CASE WHEN t.status = 'PUBLISHED' THEN 'SYSTEM_MIGRATION' END,
       CASE WHEN t.status = 'PUBLISHED' THEN current_timestamp END
FROM cx_agent_templates t
WHERE NOT EXISTS (
    SELECT 1 FROM cx_agent_template_versions v
    WHERE v.template_id = t.template_id AND v.version_no = 1
);

UPDATE cx_native_agents a
SET template_version_id = 'ATV_LEGACY_' || a.template_id
WHERE a.template_id IS NOT NULL AND a.template_version_id IS NULL
  AND EXISTS (SELECT 1 FROM cx_agent_template_versions v
              WHERE v.template_version_id = 'ATV_LEGACY_' || a.template_id);
UPDATE cx_native_provision_requests r
SET template_version_id = 'ATV_LEGACY_' || t.template_id
FROM cx_agent_templates t
WHERE r.template_key = t.template_key AND r.template_version_id IS NULL
  AND EXISTS (SELECT 1 FROM cx_agent_template_versions v
              WHERE v.template_version_id = 'ATV_LEGACY_' || t.template_id);
