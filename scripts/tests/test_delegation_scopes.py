import pytest

try:
    from shared.lib.governed_contracts import delegation_decision
except ModuleNotFoundError:  # Generated edition package
    from lib.governed_contracts import delegation_decision


@pytest.mark.parametrize(("scope", "code"), [
    ("ASSIGNED", "DELEGATION_ALLOWED"),
    ("UNKNOWN", "DELEGATION_SCOPE_INVALID"),
    ("ALL", "DELEGATION_SCOPE_EXPANSION"),
])
def test_delegated_workspace_scope(scope, code):
    result = delegation_decision(
        "grantor", "researcher", ["workspaces.write"], scope,
        grantor_permissions={"workspaces.write"}, target_scope="ORG_SUBTREE",
        reason="DB4A2A research",
    )
    assert result.code == code
    assert result.allowed == (scope == "ASSIGNED")
