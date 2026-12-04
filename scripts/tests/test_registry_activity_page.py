from lib import context_merge, identity_api


def test_scoped_registry_activity_filters_relationships_and_rechecks_workspace(monkeypatch):
    statements = []
    decisions = {"agents.read", "workspaces.read", "collab.read"}
    monkeypatch.setattr(identity_api, "effective_access", lambda actor, action: {
        "decision": "ALLOW" if action in decisions else "DENY"})
    monkeypatch.setattr(identity_api, "_agent_visibility_clause", lambda actor: "p.PRINCIPAL_ID=:principal_id")

    class Transaction:
        def query(self, sql, params):
            statements.append(sql)
            if "FROM AGENT_REGISTRY" in sql:
                assert "p.PRINCIPAL_ID=r.AGENT_ID" in sql and params["principal_id"] == "reader"
                return [{"agent_id": "visible"}]
            if "FROM AGENT_SESSION" in sql:
                assert params == {"a0": "visible"}
                return [{"agent_id": "visible", "session_id": "s", "workspace_id": "private", "branch_id": None}]
            assert "p.PRINCIPAL_ID=c.TARGET_AGENT_ID" in sql and "NULL AS ENTITY_ID" in sql
            assert params["a0"] == "visible" and params["principal_id"] == "reader"
            return []

    def deny(tx, actor, workspace, *, operation):
        assert (actor, workspace, operation) == ("reader", "private", "workspaces.read")
        raise PermissionError

    monkeypatch.setattr(context_merge, "authorize_workspace", deny)
    monkeypatch.setattr(identity_api.connection, "execute_transaction_callback", lambda cb: cb(Transaction()))
    page = identity_api.registry_activity_page("reader", page_size=20, cursor="")
    assert page["agents"] == [{"agent_id": "visible"}]
    assert page["sessions"] == page["collaborations"] == [] and not page["has_more"]
    assert len(statements) == 3
    decisions.difference_update({"workspaces.read", "collab.read"})
    statements.clear()
    page = identity_api.registry_activity_page("reader", page_size=20, cursor="")
    assert len(statements) == 1 and page["agents"] and not page["sessions"] and not page["collaborations"]
