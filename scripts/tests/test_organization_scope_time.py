"""Organization scope never anticipates a future membership/reporting fact."""
import sqlite3

import pytest

from lib import organization_api


@pytest.mark.parametrize('scope',['OWNED','ASSIGNED','ORG_SUBTREE','DIRECT_REPORTS'])
def test_organization_scope_uses_current_membership_and_reporting(scope,monkeypatch):
    monkeypatch.setattr(organization_api,'_access',lambda *args:dict(scopes=[scope]))
    db=sqlite3.connect(':memory:')
    db.executescript('''
        CREATE TABLE CX_ORGANIZATIONS(ORGANIZATION_ID TEXT, ORGANIZATION_TYPE TEXT,
            RESPONSIBLE_PRINCIPAL_ID TEXT, STATUS TEXT, VALID_FROM TEXT, VALID_UNTIL TEXT);
        CREATE TABLE CX_PRINCIPALS(PRINCIPAL_ID TEXT, PRINCIPAL_TYPE TEXT, STATUS TEXT);
        CREATE TABLE CX_ORGANIZATION_MEMBERS(ORGANIZATION_ID TEXT,PRINCIPAL_ID TEXT,
            MEMBERSHIP_KIND TEXT,STATUS TEXT,VALID_FROM TEXT,VALID_UNTIL TEXT);
        CREATE TABLE CX_ORGANIZATION_CLOSURE(ANCESTOR_ID TEXT,DESCENDANT_ID TEXT);
        CREATE TABLE CX_DEPT_LEADER_ORG_SCOPE(DEPARTMENT_ID TEXT, ORGANIZATION_ID TEXT);
        CREATE TABLE CX_REPORTING_RELATIONSHIPS(PRINCIPAL_ID TEXT,MANAGER_PRINCIPAL_ID TEXT,
            RELATIONSHIP_TYPE TEXT,STATUS TEXT,VALID_FROM TEXT,VALID_UNTIL TEXT);
        INSERT INTO CX_ORGANIZATIONS VALUES('org','DEPARTMENT',NULL,'ACTIVE','2000-01-01',NULL);
        INSERT INTO CX_ORGANIZATION_CLOSURE VALUES('org','org');
        INSERT INTO CX_ORGANIZATION_MEMBERS VALUES('org','actor','PRIMARY','ACTIVE','2000-01-01',NULL);
        INSERT INTO CX_REPORTING_RELATIONSHIPS VALUES('actor','actor','DIRECT','ACTIVE','2000-01-01',NULL);
    ''')
    try:
        clause,params=organization_api._scope_clause('actor')
        visible=lambda:db.execute('SELECT o.ORGANIZATION_ID FROM CX_ORGANIZATIONS o WHERE '+clause,params).fetchall()
        assert visible()==[('org',)]
        db.execute("UPDATE CX_ORGANIZATION_MEMBERS SET VALID_FROM='2999-01-01'")
        assert visible()==[]
        db.execute("UPDATE CX_ORGANIZATION_MEMBERS SET VALID_FROM='2000-01-01',VALID_UNTIL='2001-01-01'")
        assert visible()==[]
        db.execute('UPDATE CX_ORGANIZATION_MEMBERS SET VALID_UNTIL=NULL')
        assert visible()==[('org',)]
        if scope=='DIRECT_REPORTS':
            db.execute("UPDATE CX_REPORTING_RELATIONSHIPS SET VALID_FROM='2999-01-01'")
            assert visible()==[]
    finally:
        db.close()


def test_department_leader_directory_is_scoped_and_revocable(monkeypatch):
    with sqlite3.connect(":memory:") as db:
        db.row_factory = sqlite3.Row
        db.executescript("""
            CREATE TABLE CX_ORGANIZATIONS(ORGANIZATION_ID TEXT, ORGANIZATION_TYPE TEXT,
                RESPONSIBLE_PRINCIPAL_ID TEXT, STATUS TEXT, VALID_FROM TEXT, VALID_UNTIL TEXT);
            CREATE TABLE CX_ORGANIZATION_MEMBERS(MEMBERSHIP_ID TEXT, ORGANIZATION_ID TEXT, PRINCIPAL_ID TEXT,
                MEMBERSHIP_KIND TEXT, STATUS TEXT, VALID_FROM TEXT, VALID_UNTIL TEXT);
            CREATE TABLE CX_ORGANIZATION_CLOSURE(ANCESTOR_ID TEXT, DESCENDANT_ID TEXT);
            CREATE TABLE CX_DEPT_LEADER_ORG_SCOPE(DEPARTMENT_ID TEXT, ORGANIZATION_ID TEXT);
            CREATE TABLE CX_PRINCIPALS(PRINCIPAL_ID TEXT, PRINCIPAL_TYPE TEXT, STATUS TEXT, DISPLAY_NAME TEXT);
            CREATE TABLE CX_AGENT_RELATIONSHIPS(RELATIONSHIP_ID TEXT, AGENT_ID TEXT, PRINCIPAL_ID TEXT,
                RELATIONSHIP_ROLE TEXT, STATUS TEXT, RESPONSIBLE_ORGANIZATION_ID TEXT);
            CREATE TABLE CX_HUMAN_IDENTITIES(PRINCIPAL_ID TEXT, STATUS TEXT);
            INSERT INTO CX_ORGANIZATIONS VALUES
                ('dept','DEPARTMENT','leader','ACTIVE','2000-01-01',NULL),
                ('child','TEAM',NULL,'ACTIVE','2000-01-01',NULL),
                ('sibling','DEPARTMENT',NULL,'ACTIVE','2000-01-01',NULL),
                ('grandchild','DEPARTMENT',NULL,'ACTIVE','2000-01-01',NULL);
            INSERT INTO CX_ORGANIZATION_CLOSURE VALUES
                ('dept','dept'),('dept','child'),('child','child'),('sibling','sibling'),
                ('dept','grandchild'),('child','grandchild'),('grandchild','grandchild');
            INSERT INTO CX_PRINCIPALS VALUES
                ('leader','HUMAN','ACTIVE','Leader'),('child_owner','HUMAN','ACTIVE','Child Owner'),
                ('sibling_owner','HUMAN','ACTIVE','Sibling Owner'),('moved','AGENT','ACTIVE','Moved Agent'),
                ('delegated','AGENT','ACTIVE','Delegated Agent'),('child_agent','AGENT','ACTIVE','Child Agent'),
                ('sibling_agent','AGENT','ACTIVE','Sibling Agent');
            INSERT INTO CX_ORGANIZATION_MEMBERS VALUES
                ('m1','dept','leader','PRIMARY','ACTIVE','2000-01-01',NULL),
                ('m2','child','child_owner','PRIMARY','ACTIVE','2000-01-01',NULL),
                ('m3','sibling','sibling_owner','PRIMARY','ACTIVE','2000-01-01',NULL);
            INSERT INTO CX_ORGANIZATION_MEMBERS VALUES
                ('m4','grandchild','sibling_owner','SECONDARY','ACTIVE','2000-01-01',NULL);
            INSERT INTO CX_AGENT_RELATIONSHIPS VALUES
                ('r1','child_agent','child_owner','PRIMARY_OWNER','ACTIVE',NULL),
                ('r2','sibling_agent','sibling_owner','PRIMARY_OWNER','ACTIVE',NULL),
                ('r3','moved','child_owner','PRIMARY_OWNER','ACTIVE','sibling'),
                ('r4','delegated','sibling_owner','PRIMARY_OWNER','ACTIVE','child'),
                ('r5','sibling_agent','child_owner','VIEWER','ACTIVE',NULL);
            INSERT INTO CX_HUMAN_IDENTITIES VALUES ('leader','ACTIVE'),('sibling_owner','ACTIVE');
        """)
        roles = {"organizations.read"}
        overrides = set()

        def access(actor, action):
            return {"decision": "ALLOW" if action in roles else "DENY", "scopes": ["OWNED", "ASSIGNED"],
                    "sources": ["override:administrator"] if action in overrides else ["role:END_USER"]}

        monkeypatch.setattr(organization_api.identity_api, "effective_access", access)
        monkeypatch.setattr(organization_api, "_query", lambda sql, params: [dict(row) for row in db.execute(sql, params)])
        monkeypatch.setattr(organization_api, "_dialect", lambda: "pg")

        def visible_agents(actor, organization):
            return {row["AGENT_ID"] for row in organization_api.list_agent_relationships(actor, organization_id=organization)}

        assert {row["PRINCIPAL_ID"] for row in organization_api.list_people("leader", "child")} == {"child_owner"}
        assert visible_agents("leader", "child") == {"child_agent", "delegated"}
        assert visible_agents("leader", "sibling") == set()
        assert visible_agents("child_owner", "child") == set()
        assert organization_api.list_people("leader", "grandchild")
        db.execute("INSERT INTO CX_DEPT_LEADER_ORG_SCOPE VALUES ('dept','dept'),('dept','child')")
        assert organization_api.list_people("leader", "dept")
        assert visible_agents("leader", "child") == {"child_agent", "delegated"}
        assert organization_api.list_people("leader", "grandchild") == []
        db.execute("DELETE FROM CX_DEPT_LEADER_ORG_SCOPE WHERE ORGANIZATION_ID='child'")
        assert visible_agents("leader", "child") == set()
        db.execute("INSERT INTO CX_DEPT_LEADER_ORG_SCOPE VALUES ('dept','child')")
        db.execute("DELETE FROM CX_ORGANIZATION_CLOSURE WHERE ANCESTOR_ID='dept' AND DESCENDANT_ID='child'")
        assert visible_agents("leader", "child") == set()
        db.execute("INSERT INTO CX_ORGANIZATION_CLOSURE VALUES ('dept','child')")
        with pytest.raises(PermissionError):
            organization_api._scope_clause("leader", action=organization_api.CHANGE_ACTION)
        overrides.add(organization_api.AGENT_ACTION)
        with pytest.raises(PermissionError):
            visible_agents("leader", "child")
        overrides.clear()

        organization_api._require_department_leader_member(lambda sql, params: db.execute(sql, params).fetchone(), "dept", "leader")
        with pytest.raises(organization_api.OrganizationError, match="active primary member"):
            organization_api._require_department_leader_member(lambda sql, params: db.execute(sql, params).fetchone(), "dept", "sibling_owner")
        db.execute("UPDATE CX_ORGANIZATIONS SET RESPONSIBLE_PRINCIPAL_ID=NULL WHERE ORGANIZATION_ID='dept'")
        assert visible_agents("leader", "child") == set()
        db.execute("UPDATE CX_ORGANIZATIONS SET RESPONSIBLE_PRINCIPAL_ID='leader' WHERE ORGANIZATION_ID='dept'")
        db.execute("UPDATE CX_ORGANIZATION_MEMBERS SET VALID_UNTIL='2001-01-01' WHERE MEMBERSHIP_ID='m1'")
        assert organization_api.list_people("leader", "child") == []
