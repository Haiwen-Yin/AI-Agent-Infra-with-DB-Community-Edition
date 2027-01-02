"""Read-only participant review. Never turn an outcome declaration into approval."""
from typing import Annotated, Literal

from pydantic import Field

from . import connection, continuity_handoff as handoff, continuity_work as work
from .continuity_contracts import Contract, Identifier, Revision
from .continuity_state import ContinuityConflict


class Assessment(Contract):
    criterion_id: Identifier
    assessment: Literal["MET", "PARTIAL", "UNMET"]
    evidence_number: Annotated[int, Field(strict=True, ge=1, le=100)]


class ReviewRequest(Contract):
    work_version: Revision
    outcome_digest: Annotated[str, Field(pattern="^[a-f0-9]{64}$")]
    assessments: Annotated[tuple[Assessment, ...], Field(max_length=100)] = ()


def compare(current, accepted, first, outcome, choices):
    """Only explicit human judgements on an unchanged obligation can be shown."""
    lookup = {c.criterion_id: c for c in choices}
    if len(lookup) != len(choices):
        raise ContinuityConflict("DUPLICATE_CRITERION", "Repeated criterion")
    original = {item["criterion_id"]: item for item in first["criteria"]}
    prior = {item["criterion_id"]: item for item in accepted["criteria"]}
    current_ids = {item["criterion_id"] for item in current["criteria"]}
    changed_context = any(current[k] != accepted[k] for k in ("objective", "constraints", "sources"))
    rows = []
    for criterion in current["criteria"]:
        key = criterion["criterion_id"]
        changed = changed_context or prior.get(key) != criterion
        choice = lookup.pop(key, None)
        status, number = "UNVERIFIED", None
        if choice:
            if changed or choice.evidence_number > len(outcome["evidence"]):
                raise ContinuityConflict("REVIEW_CHANGED", "Recheck the work revision and evidence")
            number = choice.evidence_number
            status = choice.assessment
        rows.append(dict(criterion=criterion, original=original.get(key), accepted=prior.get(key),
                         changed=changed, reported=key in outcome["satisfied_criteria"],
                         assessment=status, evidence_number=number))
    if lookup:
        raise ContinuityConflict("REVIEW_CHANGED", "Unknown criterion")
    return dict(items=rows, removed=[c for k, c in original.items() if k not in current_ids],
                approval_granted=False, persisted=False)


def review(actor, handoff_id, body):
    request = ReviewRequest.model_validate(body)

    def read(tx):
        root, row = handoff._lock_handoff(tx, actor, handoff_id, write=False)
        if handoff.handoff_expired(row) or int(root["version"]) != request.work_version:
            raise ContinuityConflict("REVIEW_CHANGED", "Refresh the handoff and work versions")
        outcome = handoff._read_outcome(tx, actor, handoff_id)
        if outcome["content_digest"] != request.outcome_digest:
            raise ContinuityConflict("REVIEW_CHANGED", "Refresh the outcome")
        wid = row["work_contract_id"]
        offered = int(row["work_revision_no"])
        revisions = {n: work._read_work(tx, actor, wid, n) for n in sorted({1, offered, request.work_version})}
        current = revisions[request.work_version]
        detail = compare(current["content"], revisions[offered]["content"], revisions[1]["content"],
                         outcome, request.assessments)
        reason = tx.query_one("SELECT REASON FROM CX_WORK_REVISIONS WHERE WORK_CONTRACT_ID=:wid "
                              "AND REVISION_NO=:rev", {"wid": wid, "rev": request.work_version})["reason"]
        latest, fresh = handoff._lock_handoff(tx, actor, handoff_id, write=False)
        if (int(latest["version"]) != request.work_version or fresh["version"] != row["version"]
                or handoff.handoff_expired(fresh)):
            raise ContinuityConflict("REVIEW_CHANGED", "Refresh the review")
        return dict(detail, work_version=request.work_version, offered_version=offered,
                    reason=reason.read() if hasattr(reason, "read") else reason,
                    result=outcome["result"], summary=outcome["summary"], evidence=outcome["evidence"])

    return connection.execute_transaction_callback(read)
