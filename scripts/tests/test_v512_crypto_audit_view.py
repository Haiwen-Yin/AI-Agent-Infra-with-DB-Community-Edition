from unittest.mock import Mock
import pytest
from lib import crypto_readiness as view


@pytest.mark.parametrize("edition,decision,scope",[
    ("Community","ALLOW","ALL"),("Enterprise","DENY","ALL"),
    ("Enterprise","ALLOW","SECURITY_DOMAIN"),("Enterprise","ALLOW","ASSIGNED"),
    ("Enterprise","ALLOW","ALL")])
def test_read_only_global_audit(monkeypatch,edition,decision,scope):
    monkeypatch.setattr(view.edition_features,"EDITION",edition)
    access=Mock(return_value=dict(decision=decision,scopes=[scope]))
    monkeypatch.setattr(view.identity_api,"effective_access",access)
    query=Mock(return_value=[dict(actor_id="test",decision_code="UNREADABLE")])
    monkeypatch.setattr(view.connection,"execute_query",query)
    if edition=="Community" or decision=="DENY":
        with pytest.raises(PermissionError):
            view.audit_view("reader")
    elif scope!="ALL":
        assert view.audit_view("reader")==dict(available=False,events=[])
    else:
        assert view.audit_view("reader")==dict(available=True,events=query.return_value)
        access.assert_called_once_with("reader","audit.read")
        sql=query.call_args.args[0]
        assert all(field in sql for field in ("SCOPE_ID","ACTOR_ID","CORRELATION_ID","POLICY_VERSION",
                                             "OBSERVED_AT","DECISION_CODE","OPERATION_NAME"))
        assert "*" not in sql and "OBJECT_DIGEST" not in sql and "50" in sql
        return
    query.assert_not_called()
