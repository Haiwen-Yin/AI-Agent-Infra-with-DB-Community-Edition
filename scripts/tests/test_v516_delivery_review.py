import pytest

from lib import delivery_review as review
from .test_continuity_handoff import fixture, completed_outcome_fixture, database, handoff, work
from lib.continuity_state import ContinuityConflict


def test_mixed_criteria_do_not_persist_across_participants(fixture):
    from .test_continuity_work import request
    db, _ = fixture
    value = request(key="mixed")
    keys = ["one", "two", "three", "four"]
    value["content"]["criteria"] = [dict(criterion_id=k,description=k,verification="see evidence") for k in keys]
    wid = work.create_work("owner",value)["work_contract_id"]
    hid, outcome = completed_outcome_fixture(wid)
    handoff.submit_outcome("agent",hid,dict(outcome,result="BLOCKED"))
    body = dict(work_version=work.read_work("owner",wid)["version"],
                outcome_digest=handoff.read_outcome("owner",hid)["content_digest"])
    decisions = [dict(criterion_id=k,evidence_number=1,assessment=grade)
                 for k,grade in zip(keys,["MET","PARTIAL","UNMET"])]
    result = review.review("owner",hid,dict(body,assessments=decisions))
    assert [row["assessment"] for row in result["items"]] == ["MET","PARTIAL","UNMET","UNVERIFIED"]
    assert [row["reported"] for row in result["items"]] == [True,False,False,False]
    assert not result["persisted"] and not result["approval_granted"]
    for actor in ("owner","agent"):
        fresh = review.review(actor,hid,body)
        assert all(row["assessment"] == "UNVERIFIED" for row in fresh["items"])
    with pytest.raises(ContinuityConflict):
        review.review("owner",hid,dict(body,assessments=decisions+decisions))
    db.execute("UPDATE CX_HANDOFF_OUTCOME_EVIDENCE SET CONTENT_DIGEST=?",("0"*64,))
    db.commit()
    with pytest.raises((PermissionError,ContinuityConflict)):
        review.review("owner",hid,dict(body,assessments=decisions))


def submitted(fixture, result="COMPLETED"):
    db, wid = fixture
    hid, value = completed_outcome_fixture(wid)
    handoff.submit_outcome("agent", hid, dict(value, result=result))
    outcome = handoff.read_outcome("owner", hid)
    return hid, dict(work_version=work.read_work("owner", wid)["version"],
                     outcome_digest=outcome["content_digest"])


@pytest.mark.parametrize("result", ["COMPLETED", "FAILED", "BLOCKED"])
def test_no_automatic_approval_and_new_authorization(fixture, result):
    db, wid = fixture
    hid, body = submitted(fixture, result)
    if result != "COMPLETED":
        assert handoff.read_handoff("owner", hid)["has_outcome"]
    initial = review.review("owner", hid, body)
    assert initial["items"][0]["assessment"] == "UNVERIFIED"
    assert not initial["approval_granted"]
    for decision in ["MET", "PARTIAL", "UNMET"]:
        body["assessments"] = [dict(criterion_id="one", evidence_number=1, assessment=decision)]
        assert review.review("owner", hid, body)["items"][0]["assessment"] == decision
    with pytest.raises(PermissionError):
        review.review("reader", hid, body)
    with pytest.raises(ContinuityConflict):
        review.review("owner", hid, dict(body, work_version=999))
    db.execute("UPDATE CX_DOMAIN_MEMBERS SET STATUS='REVOKED' WHERE PRINCIPAL_ID='owner'")
    db.commit()
    with pytest.raises(PermissionError):
        review.review("owner", hid, body)


def test_changed_terms_and_missing_evidence(fixture):
    hid, body = submitted(fixture)
    item = dict(criterion_id="one", evidence_number=2, assessment="MET")
    with pytest.raises(ContinuityConflict):
        review.review("owner", hid, dict(body, assessments=[item]))
    db, wid = fixture
    current = work.read_work("owner", wid)["content"]
    changed = dict(current, objective="changed")
    outcome = handoff.read_outcome("owner", hid)
    assert review.compare(changed, current, current, outcome, [])["items"][0]["changed"]
    with pytest.raises(ContinuityConflict):
        review.compare(changed, current, current, outcome, [review.Assessment(**dict(item, evidence_number=1))])
    db.execute("UPDATE CX_HANDOFFS SET EXPIRES_AT='2000-01-01 00:00:00'")
    db.commit()
    with pytest.raises(ContinuityConflict):
        review.review("owner", hid, body)
