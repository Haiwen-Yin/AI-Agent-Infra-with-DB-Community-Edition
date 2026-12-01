-- A department's own row marks an explicit list. No rows retains subtree access.
CREATE TABLE IF NOT EXISTS cx_dept_leader_org_scope (
    department_id varchar(128) NOT NULL REFERENCES cx_organizations(organization_id),
    organization_id varchar(128) NOT NULL REFERENCES cx_organizations(organization_id),
    CONSTRAINT pk_cx_dept_leader_scope PRIMARY KEY (department_id, organization_id)
);
