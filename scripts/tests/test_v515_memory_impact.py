from lib import memory_quality as quality, continuity_sources
import pytest


class Tx:
    def __init__(self, links):
        self.links = links
        self.expanded = []

    def query(self, sql, params):
        version = params["version"]
        if "CX_WORK_SOURCES" in sql:
            return [dict(work_contract_id="task")] if version == "a" else []
        self.expanded.append(version)
        return [dict(source_version_id=version, target_version_id=child,
                     relation_type="CONTRADICTS", confidence=0.0)
                for child in self.links.get(version, [])][:params["lim"]]

    def query_one(self, sql, params):
        assert "CURRENT_VERSION_ID" in sql
        child = params["version"]
        return dict(family_id="m-"+child, security_domain_id="elsewhere" if child=="x" else "d",
                    content_digest="a"*64)


def test_authorized_bounded_impact(monkeypatch):
    monkeypatch.setattr(quality.identity_api,"_limit_clause",lambda name:" LIMIT :lim")
    def resolve(tx,actor,domain,ref,**kwargs):
        assert actor=="u" and domain=="d"
        if ref["revision_id"]=="hidden":
            raise PermissionError()
    monkeypatch.setattr(continuity_sources,"resolve",resolve)
    monkeypatch.setattr(quality.work,"_read_work",lambda *args:dict(
        security_domain_id="d",version=3,content=dict(sources=[dict(family="MEMORY",revision_id="a")]),
        execution_links=[dict(link_kind="TASK",entity_id="t",source_principal_id="private")]))
    tx=Tx(dict(root=["a","x","hidden"],a=["b","root"],hidden=["leak"],b=["far"]))
    result=quality._impact_paths(tx,"u",dict(version_id="root",security_domain_id="d"))
    assert tx.expanded==["root","a"]
    assert [(n["depth"],n["version_id"]) for n in result["neighbors"]]==[(1,"a"),(2,"b")]
    assert result["neighbors"][0]["confidence"]==0
    assert result["contracts"][0]["execution_links"]==[dict(link_kind="TASK",entity_id="t")]
    many=Tx({"root":[str(i) for i in range(30)]})
    assert len(quality._impact_paths(many,"u",dict(version_id="root",security_domain_id="d"))["neighbors"])==12


def test_impact_denied_to_nonowner(monkeypatch):
    monkeypatch.setattr(quality.connection,"execute_transaction_callback",lambda callback:callback(None))
    monkeypatch.setattr(quality,"_restore_target",lambda *args,**kw:dict(owned=False))
    with pytest.raises(PermissionError):
        quality.change_impact("u","m")


def test_impact_receipt_rechecked_before_edit_or_forget(monkeypatch):
    current = dict(owned=True, version_id="v")
    view = dict(neighbors=[], contracts=[dict(work_contract_id="w", version=1)])
    receipt = quality._impact_digest("u", "m", current, view)
    monkeypatch.setattr(quality.connection,"execute_transaction_callback",lambda callback:callback(None))
    monkeypatch.setattr(quality,"_restore_target",lambda *args,**kw:current)
    monkeypatch.setattr(quality,"_impact_paths",lambda *args:view)
    for changed in [dict(neighbors=[],contracts=[]),
                    dict(neighbors=[],contracts=[dict(work_contract_id="w",version=2)]),
                    dict(neighbors=[dict(version_id="changed")],contracts=[])]:
        view.update(changed)
        for action,extra in [("FORGET",{}),("EDIT",dict(title="new",body="corrected"))]:
            with pytest.raises(quality.ContinuityConflict) as conflict:
                quality.change_owned_memory("u","m",dict(action=action,expected_version_id="v",
                    reason="review",impact_digest=receipt,**extra))
            assert conflict.value.code == "STALE_VERSION"
