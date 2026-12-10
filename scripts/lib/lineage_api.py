"""Bounded property graph over the authoritative task and branch records."""

from collections import deque
from dataclasses import dataclass
import json
import re

from . import (
    agent_assets, business_receipts, connection, context_merge, continuity_sources, continuity_work, db4a2a,
    identity_api, lineage_execution, organization_api, task_origins,
)
from .continuity_state import ContinuityConflict, ContinuityError


REVISION_KINDS = {"SOURCE": "SOURCE_REVISION", "MEMORY": "MEMORY_VERSION", "KNOWLEDGE": "KNOWLEDGE_REVISION"}


@dataclass(frozen=True)
class Ref:
    kind: str
    identifier: str

    @property
    def key(self):
        return f"{self.kind}:{self.identifier}"


def _node(ref, *, label=None, status=None, created_at=None, **properties):
    if hasattr(label, "read"):
        label = label.read()
    return {
        "id": ref.key, "object_id": ref.identifier, "entity_type": ref.kind,
        "label": str(label or ref.identifier)[:256], "status": status, "created_at": created_at, **properties,
    }


def _read_task(tx, actor, identifier, *, lock=False):
    identity_api._require(actor, "tasks.read")
    row = tx.query_one(
        "SELECT PLAN_ID, AGENT_ID, GOAL, STATUS, BRANCH_ID, CREATED_AT FROM TASK_PLANS WHERE PLAN_ID=:id"
        + getattr(connection, "TASK_PLAN_PARTITION_FILTER", "") + (" FOR UPDATE" if lock else ""),
        {"id": context_merge.native_id(identifier)},
    )
    if not row or not row.get("agent_id"):
        raise PermissionError("task access denied")
    if identity_api.effective_access(actor, "agents.read.all")["decision"] != "ALLOW":
        context_merge.authorize_agent(tx, actor, row["agent_id"])
    return row


def _read_dispatch(tx, actor, identifier):
    identity_api._require(actor, "tasks.read")
    row = tx.query_one(
        "SELECT DISPATCH_ID, SENDER_PRINCIPAL_ID, CONTEXT_REF, CHILD_BRANCH_ID, SOURCE_BRANCH, "
        "RECEIVER_AGENT_ID, STATUS, SNAPSHOT_DIGEST, EXPECTED_VERSION, BRANCH_POLICY, TRANSPORT, CREATED_AT "
        "FROM CX_DB4A2A_DISPATCHES WHERE DISPATCH_ID=:id "
        "AND (RECEIVER_AGENT_ID=:actor OR SENDER_PRINCIPAL_ID=:actor)",
        {"id": identifier, "actor": actor},
    )
    if not row:
        raise PermissionError("dispatch access denied")
    return row


def _read_task_linked_dispatch(tx, actor, task_id, dispatch_id):
    """Project dispatch metadata only when the caller can read its linked task."""
    identity_api._require(actor, "tasks.read")
    task = _read_task(tx, actor, task_id)
    row = tx.query_one(
        "SELECT d.DISPATCH_ID, d.SENDER_PRINCIPAL_ID, d.CONTEXT_REF, d.CHILD_BRANCH_ID, "
        "d.SOURCE_BRANCH, d.RECEIVER_AGENT_ID, d.STATUS, d.SNAPSHOT_DIGEST, d.EXPECTED_VERSION, "
        "d.BRANCH_POLICY, d.TRANSPORT, d.CREATED_AT FROM CX_DB4A2A_DISPATCHES d "
        "JOIN CX_TASK_CONTINUITY_LINKS c ON c.LINK_KIND='DB4A2A' AND c.LINK_ID=d.DISPATCH_ID "
        "AND c.CANONICAL_TASK_ID=:task WHERE d.DISPATCH_ID=:dispatch",
        {"task": str(task["plan_id"]), "dispatch": dispatch_id},
    )
    if not row:
        raise PermissionError("dispatch is not linked to the authorized task")
    return row


def _dispatch_node(ref, row, *, access_basis):
    return _node(
        ref, status=row["status"], created_at=row["created_at"],
        audit_projection=True, access_basis=access_basis,
        sender_principal_id=row["sender_principal_id"],
        receiver_agent_id=row["receiver_agent_id"], context_ref=row["context_ref"],
        snapshot_digest=row["snapshot_digest"], expected_version=row["expected_version"],
        branch_policy=row["branch_policy"], transport=row["transport"],
        context_access="REFERENCE_ONLY",
    )


def bind_sdd_revision(tx, actor, plan_id, revision_id, content_digest, reason):
    identity_api._require(actor, "tasks.write")
    identity_api._require(actor, "specs.write")
    task = _read_task(tx, actor, plan_id, lock=True)
    revision, _ = lineage_execution.read(tx, actor, "SDD_REVISION", revision_id, read_task=_read_task)
    if revision["revision_state"] != "APPROVED_BASELINE" or revision["content_digest"] != content_digest:
        raise ContinuityConflict("SDD_REVISION_CHANGED", "The approved SDD revision does not match the reference")
    if not reason.strip():
        raise ValueError("link reason is required")
    if not tx.query_one(
        "SELECT PRINCIPAL_ID FROM CX_PRINCIPALS WHERE PRINCIPAL_ID=:actor AND STATUS='ACTIVE' FOR UPDATE",
        {"actor": actor},
    ):
        raise PermissionError("task actor unavailable")
    params = {"plan": task["plan_id"], "revision": revision_id}
    existing = tx.query_one(
        "SELECT REVISION_DIGEST FROM CX_TASK_SDD_LINKS WHERE PLAN_ID=:plan AND REVISION_ID=:revision", params,
    )
    if existing:
        if existing["revision_digest"] != content_digest:
            raise ContinuityConflict("SDD_REVISION_CHANGED", "The existing link has a different revision digest")
        return {"plan_id": plan_id, "revision_id": revision_id, "replayed": True}
    tx.execute(
        "INSERT INTO CX_TASK_SDD_LINKS (PLAN_ID,REVISION_ID,REVISION_DIGEST,ACTOR_ID,REASON) "
        "VALUES (:plan,:revision,:digest,:actor,:reason)",
        {**params, "digest": content_digest, "actor": actor, "reason": reason},
    )
    identity_api._audit_tx(tx, actor, "TASK_SDD_LINK", "TASK", plan_id, "ALLOW", reason)
    return {"plan_id": plan_id, "revision_id": revision_id, "replayed": False}


def bind_business_object(tx, actor, plan_id, namespace, external_key, revision_id, digest):
    identity_api._require(actor, "tasks.write")
    task = _read_task(tx, actor, plan_id, lock=True)
    revision, _ = _read_revision(tx, actor, Ref("SOURCE_REVISION", revision_id))
    domain = revision["security_domain_id"]
    if not task_origins._domain_member(tx, task["agent_id"], domain):
        raise PermissionError("task Agent outside business source domain")
    if revision["content_digest"] != digest:
        raise ContinuityConflict("BUSINESS_SOURCE_CHANGED", "The business source revision differs from the request")
    identifier = "BO_" + db4a2a.context_snapshot([domain, namespace, external_key]).removeprefix("sha256:")
    keys = {"object_id": identifier, "plan": task["plan_id"]}
    previous = tx.query_one(
        "SELECT SOURCE_REVISION_ID,SOURCE_DIGEST FROM CX_TASK_BUSINESS_LINKS WHERE OBJECT_ID=:object_id AND PLAN_ID=:plan",
        keys,
    )
    if previous:
        if previous["source_revision_id"] != revision_id or previous["source_digest"] != digest:
            raise ContinuityConflict("BUSINESS_LINK_CONFLICT", "This task has an existing link for the business object")
        return {"object_id": identifier, "replayed": True}
    tx.execute(
        "INSERT INTO CX_TASK_BUSINESS_LINKS (OBJECT_ID,PLAN_ID,SECURITY_DOMAIN_ID,NAMESPACE,EXTERNAL_KEY,"
        "SOURCE_REVISION_ID,SOURCE_DIGEST,ACTOR_ID) VALUES (:object_id,:plan,:domain,:namespace,:external_key,:rev,:digest,:actor)",
        {**keys, "domain": domain, "namespace": namespace, "external_key": external_key,
         "rev": revision_id, "digest": digest, "actor": actor},
    )
    identity_api._audit_tx(tx, actor, "TASK_BUSINESS_LINK", "TASK", plan_id, "ALLOW", identifier)
    return {"object_id": identifier, "replayed": False}


def _business_source(tx, actor, row):
    revision, _ = _read_revision(tx, actor, Ref("SOURCE_REVISION", row["source_revision_id"]))
    if revision["content_digest"] != row["source_digest"] or revision["security_domain_id"] != row["security_domain_id"]:
        raise PermissionError("business source unavailable")


def attach_business_receipt(tx, actor, plan_id, object_id, attempt_id, revision_id, digest):
    task = _read_task(tx, actor, plan_id, lock=True)
    link = tx.query_one(
        "SELECT SECURITY_DOMAIN_ID,SOURCE_REVISION_ID,SOURCE_DIGEST FROM CX_TASK_BUSINESS_LINKS "
        "WHERE PLAN_ID=:plan AND OBJECT_ID=:object_id", {"plan": task["plan_id"], "object_id": object_id},
    )
    if not link:
        raise PermissionError("business object unavailable")
    _business_source(tx, actor, link)
    return business_receipts.attach(tx, actor, task, object_id, attempt_id, revision_id, digest)


def _read_merge(tx, actor, identifier, *, task_graph_domain=None, task_workspace_ids=None):
    row = tx.query_one(
        "SELECT SOURCE_BRANCH_ID,TARGET_BRANCH_ID,FORK_CONTEXT_ID,RESULT_CONTEXT_ID,EVIDENCE_JSON,CREATED_AT "
        "FROM CX_CONTEXT_MERGES WHERE MERGE_ID=:id", {"id": identifier},
    )
    if not row:
        raise PermissionError("merge access denied")
    for key in ("source_branch_id", "target_branch_id"):
        branch = context_merge.branch_row(tx, row[key])
        if task_graph_domain is None:
            context_merge.authorize_branch(tx, actor, branch)
        else:
            _authorize_task_workspace(tx, actor, branch["workspace_id"], task_graph_domain,
                                      task_workspace_ids)
            context_merge.authorize_agent(tx, actor, branch["agent_id"])
    return row


def _read_revision(tx, actor, ref):
    queries = {
        "SOURCE_REVISION": (
            "SELECT r.SOURCE_ID AS ENTITY_ID,r.REVISION_ID,r.CONTENT_DIGEST,r.OBSERVED_AT AS CREATED_AT,"
            "r.LIFECYCLE_STATE AS STATUS,s.SECURITY_DOMAIN_ID FROM CX_AGENT_SOURCE_REVISIONS r "
            "JOIN CX_AGENT_SOURCES s ON s.SOURCE_ID=r.SOURCE_ID WHERE r.REVISION_ID=:id", "SOURCE",
        ),
        "MEMORY_VERSION": (
            "SELECT FAMILY_ID AS ENTITY_ID,VERSION_ID AS REVISION_ID,CONTENT_DIGEST,CREATED_AT,"
            "LIFECYCLE_STATE AS STATUS,SECURITY_DOMAIN_ID FROM CX_MEMORY_VERSIONS WHERE VERSION_ID=:id", "MEMORY",
        ),
        "KNOWLEDGE_REVISION": (
            "SELECT a.ARTIFACT_ID AS ENTITY_ID,r.REVISION_ID,r.CONTENT_DIGEST,r.CREATED_AT,a.STATUS,a.SECURITY_DOMAIN_ID "
            "FROM CX_CONTINUITY_ARTIFACT_REVS r JOIN CX_CONTINUITY_ARTIFACTS a ON a.ARTIFACT_ID=r.ARTIFACT_ID "
            "WHERE a.FAMILY='KNOWLEDGE' AND r.NATIVE_ENTITY_ID=:id", "KNOWLEDGE",
        ),
    }
    sql, family = queries[ref.kind]
    row = tx.query_one(sql, {"id": ref.identifier})
    if not row:
        raise PermissionError("source revision unavailable")
    try:
        resolved = task_origins.resolve(tx, actor, row["security_domain_id"], family, row["entity_id"],
                                        row["revision_id"], row["content_digest"])
    except ContinuityError as exc:
        raise PermissionError("source revision unavailable") from exc
    row["family"] = family
    source_context = resolved.get("source_context") or {}
    row["original_sources"] = source_context.get("sources", [])
    passage = source_context.get("passage")
    return row, _node(ref, label=row["entity_id"], source_kind=family, source_id=row["entity_id"],
                      revision_id=row["revision_id"], security_domain_id=row["security_domain_id"],
                      status=row["status"], created_at=row["created_at"], digest=row["content_digest"],
                      **({"source_passage": passage} if passage else {}))


def _revision_reference(tx, family, entity, revision):
    if family == "KNOWLEDGE":
        row = tx.query_one(
            "SELECT NATIVE_ENTITY_ID FROM CX_CONTINUITY_ARTIFACT_REVS WHERE ARTIFACT_ID=:entity AND REVISION_ID=:revision",
            {"entity": entity, "revision": revision},
        )
        return row["native_entity_id"] if row else None
    return revision


def _authorize_task_workspace(tx, actor, workspace_id, domain, workspace_ids):
    if workspace_ids is None or str(workspace_id) not in workspace_ids:
        raise PermissionError("workspace is outside the Agent task")
    identity_api._require(actor, "workspaces.read")
    workspace = tx.query_one(
        "SELECT WORKSPACE_ID, WORKSPACE_NAME, OWNER_USER_ID, CURRENT_AGENT_ID, STATUS "
        "FROM WORKSPACES WHERE WORKSPACE_ID=:id",
        {"id": context_merge.native_id(workspace_id)},
    )
    if (not workspace or workspace["status"] != "ACTIVE"
            or not task_origins._domain_member(tx, actor, domain)
            or not workspace.get("current_agent_id")
            or not task_origins._domain_member(tx, workspace["current_agent_id"], domain)):
        raise PermissionError("workspace outside Agent security domain")
    return workspace


def _read(tx, actor, ref, *, task_graph_domain=None, task_workspace_ids=None):
    identifier = ref.identifier
    if ref.kind == "TASK":
        row = _read_task(tx, actor, identifier)
        return row, _node(ref, label=row["goal"], status=row["status"], created_at=row["created_at"])
    if ref.kind == "BRANCH":
        row = context_merge.branch_row(tx, identifier)
        if task_graph_domain is None:
            context_merge.authorize_branch(tx, actor, row)
        else:
            _authorize_task_workspace(tx, actor, row["workspace_id"], task_graph_domain,
                                      task_workspace_ids)
            context_merge.authorize_agent(tx, actor, row["agent_id"])
        return row, _node(ref, label=row["branch_name"], status=row["status"])
    if ref.kind == "WORKSPACE":
        if task_graph_domain is None:
            row = context_merge.authorize_workspace(tx, actor, identifier, operation="workspaces.read")
        else:
            row = _authorize_task_workspace(tx, actor, identifier, task_graph_domain,
                                            task_workspace_ids)
        return row, _node(ref, label=row["workspace_name"], status=row["status"])
    if ref.kind == "CONTEXT":
        row = context_merge.context_row(tx, identifier)
        if task_graph_domain is None:
            context_merge.authorize_context(tx, actor, row)
        else:
            _authorize_task_workspace(tx, actor, row["workspace_id"], task_graph_domain,
                                      task_workspace_ids)
            context_merge.authorize_agent(tx, actor, row["agent_id"])
            if row["agent_id"] == actor:
                db4a2a._check_context_reader(actor, str(row["context_id"]))
            if str(row["visibility"]).upper() == "PRIVATE" and actor != row["agent_id"]:
                raise PermissionError("private context unavailable to this task Agent")
        return row, _node(ref, context_type=row["context_type"], created_at=row["created_at"],
                          source_kind="CONTEXT", source_id=identifier, revision_id=identifier,
                          digest=db4a2a.context_snapshot(row["context_data"]))
    if ref.kind == "SESSION":
        created = "CREATED_AT" if connection.DATABASE_DIALECT in {"pg", "postgresql"} else "START_TIME"
        row = tx.query_one(
            "SELECT SESSION_ID,WORKSPACE_ID,BRANCH_ID,AGENT_ID,PREDECESSOR_SESSION_ID,IS_ACTIVE,"
            f"{created} AS CREATED_AT FROM AGENT_SESSION WHERE SESSION_ID=:id "
            f"ORDER BY {created} DESC FETCH FIRST 1 ROWS ONLY", {"id": context_merge.native_id(identifier)},
        )
        if not row or not row["workspace_id"] or not row["agent_id"]:
            raise PermissionError("workspace session unavailable")
        if task_graph_domain is None:
            context_merge.authorize_workspace(tx, actor, row["workspace_id"], operation="workspaces.read")
        else:
            _authorize_task_workspace(tx, actor, row["workspace_id"], task_graph_domain,
                                      task_workspace_ids)
        context_merge.authorize_agent(tx, actor, row["agent_id"])
        if row["branch_id"] is not None:
            branch = context_merge.branch_row(tx, row["branch_id"])
            if task_graph_domain is None:
                context_merge.authorize_branch(tx, actor, branch)
            else:
                _authorize_task_workspace(tx, actor, branch["workspace_id"], task_graph_domain,
                                          task_workspace_ids)
                context_merge.authorize_agent(tx, actor, branch["agent_id"])
        status = "ACTIVE" if row["is_active"] in {True, "Y"} else "INACTIVE"
        return row, _node(ref, status=status, created_at=row["created_at"])
    if ref.kind == "MESSAGE":
        row = task_origins.read_message(tx, actor, identifier)
        return row, _node(ref, source_kind="MESSAGE", source_id=identifier, revision_id=identifier,
                          security_domain_id=row["security_domain_id"],
                          created_at=row["created_at"], digest=row["content_digest"])
    if ref.kind == "MERGE":
        row = _read_merge(tx, actor, identifier, task_graph_domain=task_graph_domain,
                          task_workspace_ids=task_workspace_ids)
        return row, _node(ref, status="MERGED", created_at=row["created_at"])
    if ref.kind == "DB4A2A":
        row = _read_dispatch(tx, actor, identifier)
        return row, _dispatch_node(ref, row, access_basis="PARTICIPANT")
    if ref.kind == "TASK_SOURCE":
        _read_task(tx, actor, identifier)
        row = tx.query_one(
            "SELECT SOURCE_KIND,SOURCE_ID,REVISION_ID,SOURCE_DIGEST,SECURITY_DOMAIN_ID,CREATED_AT "
            "FROM CX_TASK_ORIGINS WHERE PLAN_ID=:id", {"id": context_merge.native_id(identifier)},
        )
        if not row:
            raise PermissionError("task source unavailable")
        try:
            task_origins.resolve(
                tx, actor, row["security_domain_id"], row["source_kind"], row["source_id"],
                row["revision_id"], row["source_digest"],
            )
        except ContinuityError as exc:
            raise PermissionError("task source unavailable") from exc
        return row, _node(ref, label=row["source_id"], source_kind=row["source_kind"],
                          revision_id=row["revision_id"], created_at=row["created_at"],
                          digest=row["source_digest"])
    if ref.kind in REVISION_KINDS.values():
        return _read_revision(tx, actor, ref)
    if ref.kind == "BUSINESS_OBJECT":
        candidates = lineage_execution.relation_pages(tx,
            "SELECT PLAN_ID,SECURITY_DOMAIN_ID,NAMESPACE,EXTERNAL_KEY,SOURCE_REVISION_ID,SOURCE_DIGEST,CREATED_AT "
            "FROM CX_TASK_BUSINESS_LINKS WHERE OBJECT_ID=:id ORDER BY CREATED_AT,PLAN_ID",
            {"id": identifier}, 81,
        )
        visible = []
        for candidate in candidates:
            try:
                _read_task(tx, actor, str(candidate["plan_id"]))
                _business_source(tx, actor, candidate)
            except PermissionError:
                continue
            visible.append(candidate)
        if not visible:
            raise PermissionError("business object unavailable")
        row = visible[0]
        return {"links": visible}, _node(ref, label=row["external_key"], namespace=row["namespace"],
                                        status="LINKED", created_at=row["created_at"])
    if ref.kind == "BUSINESS_RECEIPT":
        row = tx.query_one(
            "SELECT r.OBJECT_ID,r.PLAN_ID,r.ATTEMPT_ID,r.SOURCE_DIGEST,r.OPERATION_KIND,r.OUTCOME,r.CREATED_AT,"
            "l.SECURITY_DOMAIN_ID,l.NAMESPACE,l.SOURCE_REVISION_ID AS ORIGIN_REVISION_ID,l.SOURCE_DIGEST AS ORIGIN_DIGEST "
            "FROM CX_BUSINESS_RECEIPTS r JOIN CX_TASK_BUSINESS_LINKS l ON l.OBJECT_ID=r.OBJECT_ID AND l.PLAN_ID=r.PLAN_ID "
            "WHERE r.SOURCE_REVISION_ID=:id", {"id": identifier},
        )
        if not row:
            raise PermissionError("business receipt unavailable")
        _read_task(tx, actor, str(row["plan_id"]))
        lineage_execution.read(tx, actor, "ATTEMPT", row["attempt_id"], read_task=_read_task)
        _business_source(tx, actor, {**row, "source_revision_id": row["origin_revision_id"], "source_digest": row["origin_digest"]})
        receipt = business_receipts._read_snapshot(tx, actor, row["security_domain_id"], row["namespace"], identifier, row["source_digest"])
        return row, _node(ref, label=receipt.receipt_id, status=row["outcome"], operation=row["operation_kind"],
                          created_at=row["created_at"], digest=row["source_digest"])
    if ref.kind == "WORK_CONTRACT":
        try:
            row = continuity_work._read_work(tx, actor, identifier)
        except ContinuityError as exc:
            raise PermissionError("work contract unavailable") from exc
        return row, _node(ref, label=row["content"]["objective"], status=row["status"],
                          revision_id=str(row["revision_no"]), digest=row["content_digest"])
    if ref.kind == "CONTEXT_ASSEMBLY":
        row = tx.query_one(
            "SELECT ASSEMBLY_ID,SECURITY_DOMAIN_ID,STATUS,PURPOSE,CONTENT_DIGEST,CREATED_AT "
            "FROM CX_CONTEXT_ASSEMBLIES WHERE ASSEMBLY_ID=:id AND PRINCIPAL_ID=:actor",
            {"id": identifier, "actor": actor},
        )
        if not row or not task_origins._domain_member(tx, actor, row["security_domain_id"]):
            raise PermissionError("context assembly access denied")
        identity_api._require(actor, "workspaces.read")
        delivery = tx.query_one(
            "SELECT STATUS FROM CX_CONTEXT_INPUT_USES WHERE ASSEMBLY_ID=:id", {"id": identifier},
        )
        return row, _node(ref, status=row["status"], delivery_status=delivery["status"] if delivery else "UNSENT",
                          digest=row["content_digest"], created_at=row["created_at"])
    if ref.kind == "ASSEMBLY_SOURCE":
        assembly_id, separator, item_no = identifier.rpartition(":")
        if not separator or not item_no.isascii() or not item_no.isdecimal() or len(item_no) > 6:
            raise PermissionError("context item unavailable")
        assembly, _ = _read(tx, actor, Ref("CONTEXT_ASSEMBLY", assembly_id))
        row = tx.query_one(
            "SELECT i.FAMILY,i.ENTITY_ID,i.REVISION_ID,i.CONTENT_DIGEST,g.PUBLICATION_ID,r.REPRESENTATION,r.DELIVERY_STATUS "
            "FROM CX_CONTEXT_ASSEMBLY_ITEMS i LEFT JOIN CX_CONTEXT_ITEM_GRANTS g "
            "ON g.ASSEMBLY_ID=i.ASSEMBLY_ID AND g.ITEM_NO=i.ITEM_NO LEFT JOIN CX_CONTEXT_REPRESENTATIONS r "
            "ON r.ASSEMBLY_ID=i.ASSEMBLY_ID AND r.ITEM_NO=i.ITEM_NO WHERE i.ASSEMBLY_ID=:id AND i.ITEM_NO=:item",
            {"id": assembly_id, "item": int(item_no)},
        )
        if not row or row["family"] == "WORK":
            raise PermissionError("context item unavailable")
        source = {field: row[field] for field in ("family", "entity_id", "revision_id", "content_digest")}
        try:
            continuity_sources.resolve(
                tx, actor, assembly["security_domain_id"], source, purpose=assembly["purpose"],
                publication_id=row["publication_id"], require_publication_binding=True,
            )
        except ContinuityError as exc:
            raise PermissionError("context item unavailable") from exc
        return {**row, "assembly_id": assembly_id}, _node(
            ref, label=row["entity_id"], source_kind=row["family"], revision_id=row["revision_id"],
            digest=row["content_digest"], representation=row["representation"],
            delivery_status=row["delivery_status"],
        )
    if ref.kind == "AGENT":
        identity_api._require(actor, "agents.read")
        context_merge.authorize_agent(tx, actor, identifier)
        row = tx.query_one(
            "SELECT PRINCIPAL_ID, DISPLAY_NAME, STATUS FROM CX_PRINCIPALS "
            "WHERE PRINCIPAL_ID=:id AND PRINCIPAL_TYPE='AGENT'", {"id": identifier},
        )
        if row:
            return row, _node(ref, label=row["display_name"], status=row["status"])
    if ref.kind == "AGENT_ASSET":
        try:
            asset = agent_assets.load(actor, identifier, metadata_only=True, transaction=tx)
        except ContinuityError as exc:
            raise PermissionError("Agent asset unavailable") from exc
        binding = tx.query_one("SELECT AGENT_ID,CREATED_AT FROM CX_AGENT_ASSET_BINDINGS WHERE BINDING_ID=:id", {"id": identifier})
        return {**asset, **binding}, _node(ref, label=asset["name"], version=asset["version"],
                                         resolution_policy=asset["resolution_policy"], created_at=binding["created_at"])
    if ref.kind == "PERSON":
        identity_api._require(actor, "users.read")
        if not identity_api._principal_visible_to(actor, identifier):
            raise PermissionError("person access denied")
        row = tx.query_one(
            "SELECT PRINCIPAL_ID, DISPLAY_NAME, STATUS FROM CX_PRINCIPALS "
            "WHERE PRINCIPAL_ID=:id AND PRINCIPAL_TYPE='HUMAN'", {"id": identifier},
        )
        if row:
            return row, _node(ref, label=row["display_name"], status=row["status"])
    if ref.kind == "ORGANIZATION":
        if not organization_api._visible_organization(actor, identifier):
            raise PermissionError("organization access denied")
        row = tx.query_one(
            "SELECT ORGANIZATION_ID,ORGANIZATION_NAME,PARENT_ID,STATUS FROM CX_ORGANIZATIONS WHERE ORGANIZATION_ID=:id",
            {"id": identifier},
        )
        if row:
            return row, _node(ref, label=row["organization_name"], status=row["status"])
    if ref.kind in lineage_execution.EVIDENCE:
        row, properties = lineage_execution.read(tx, actor, ref.kind, identifier, read_task=_read_task)
        return row, _node(ref, **properties)
    raise PermissionError("lineage object access denied")


def _relations(tx, actor, ref, row, items):
    def link(kind, identifier, name, *, incoming=False, digest=None):
        if identifier is not None:
            yield Ref(kind, str(identifier)), name, incoming, digest

    def related(sql, identifier):
        return lineage_execution.relation_pages(tx, sql, {"id": identifier}, items)

    def source(family, entity, revision, digest, relation):
        kind = REVISION_KINDS.get(family)
        if kind:
            yield from link(kind, _revision_reference(tx, family, entity, revision), relation, digest=digest)

    key = ref.identifier
    if ref.kind == "TASK":
        yield from link("AGENT", row["agent_id"], "ASSIGNED_TO")
        yield from link("BRANCH", row["branch_id"], "ON_BRANCH")
        yield from link("TASK_SOURCE", key, "ORIGINATED_FROM")
        for business in related("SELECT OBJECT_ID,SECURITY_DOMAIN_ID,SOURCE_REVISION_ID,SOURCE_DIGEST FROM CX_TASK_BUSINESS_LINKS "
                                "WHERE PLAN_ID=:id ORDER BY OBJECT_ID", row["plan_id"]):
            try:
                _business_source(tx, actor, business)
            except PermissionError:
                continue
            yield from link("BUSINESS_OBJECT", business["object_id"], "CONCERNS_OBJECT")
        for workspace in related("SELECT WORKSPACE_ID FROM WORKSPACE_TASKS WHERE PLAN_ID=:id ORDER BY WORKSPACE_ID", row["plan_id"]):
            yield from link("WORKSPACE", workspace["workspace_id"], "CONTAINS", incoming=True)
        dispatches = lineage_execution.relation_pages(tx,
            "SELECT LINK_ID FROM CX_TASK_CONTINUITY_LINKS WHERE CANONICAL_TASK_ID=:id AND LINK_KIND='DB4A2A' "
            "ORDER BY CREATED_AT,LINK_ID",
            {"id": key}, items,
        )
        for dispatch in dispatches:
            yield from link("DB4A2A", dispatch["link_id"], "DISPATCHED_AS")
        for kind, relation in (("STEP", "HAS_STEP"), ("TOOL_CALL", "CALLED_TOOL")):
            for identifier in lineage_execution.related_rows(tx, kind, "PLAN_ID", row["plan_id"], items):
                yield from link(kind, identifier, relation)
        for identifier in lineage_execution.related_rows(tx, "CONTINUITY", "CANONICAL_TASK_ID", key, items):
            yield from link("CONTINUITY", identifier, "HAS_EXECUTION_LINK")
        for identifier in lineage_execution.related_rows(tx, "MODEL_TOOL_TURN", "TASK_ID", key, items):
            yield from link("MODEL_TOOL_TURN", identifier, "HAS_GOVERNED_TURN")
        binding = tx.query_one(
            "SELECT GRAPH_RUN_ID FROM GRAPH_COMPAT_BINDINGS WHERE LEGACY_KIND='TASK_PLAN' AND LEGACY_ID=:id",
            {"id": key},
        )
        if binding:
            yield from link("GRAPH_RUN", binding["graph_run_id"], "EXECUTION_RECORD")
        engineering = lineage_execution.relation_pages(tx,
            "SELECT REVISION_ID,REVISION_DIGEST FROM CX_TASK_SDD_LINKS WHERE PLAN_ID=:id "
            "ORDER BY REVISION_ID",
            {"id": row["plan_id"]}, items,
        )
        for entry in engineering:
            yield from link("SDD_REVISION", entry["revision_id"], "ENGINEERING_BASELINE", digest=entry["revision_digest"])
        works = lineage_execution.relation_pages(tx,
            "SELECT WORK_CONTRACT_ID FROM CX_WORK_EXECUTION_LINKS WHERE ENTITY_ID=:id AND LINK_KIND='TASK' "
            "ORDER BY WORK_CONTRACT_ID",
            {"id": key}, items,
        )
        for work in works:
            yield from link("WORK_CONTRACT", work["work_contract_id"], "BINDS_EXECUTION", incoming=True)
    if ref.kind == "WORKSPACE":
        for kind, table, column in (("BRANCH", "CONTEXT_BRANCHES", "BRANCH_ID"),
                                    ("SESSION", "AGENT_SESSION", "SESSION_ID"),
                                    ("TASK", "WORKSPACE_TASKS", "PLAN_ID")):
            sql = f"SELECT {column} FROM {table} WHERE WORKSPACE_ID=:id ORDER BY {column}"
            for entry in related(sql, row["workspace_id"]):
                yield from link(kind, entry[column.lower()], "CONTAINS")
    if ref.kind == "BUSINESS_OBJECT":
        for record in row["links"]:
            yield from link("TASK", record["plan_id"], "CONCERNS_OBJECT", incoming=True)
            yield from link("SOURCE_REVISION", record["source_revision_id"], "BUSINESS_SOURCE", digest=record["source_digest"])
        for receipt in related("SELECT SOURCE_REVISION_ID FROM CX_BUSINESS_RECEIPTS WHERE OBJECT_ID=:id ORDER BY SOURCE_REVISION_ID", key):
            yield from link("BUSINESS_RECEIPT", receipt["source_revision_id"], "HAS_CONNECTOR_RECEIPT")
    if ref.kind == "BUSINESS_RECEIPT":
        yield from link("BUSINESS_OBJECT", row["object_id"], "HAS_CONNECTOR_RECEIPT", incoming=True)
        yield from link("ATTEMPT", row["attempt_id"], "OBSERVES_ATTEMPT")
        yield from link("SOURCE_REVISION", key, "RECORDED_IN", digest=row["source_digest"])
    if ref.kind == "ATTEMPT":
        for receipt in related("SELECT SOURCE_REVISION_ID FROM CX_BUSINESS_RECEIPTS WHERE ATTEMPT_ID=:id ORDER BY SOURCE_REVISION_ID", key):
            yield from link("BUSINESS_RECEIPT", receipt["source_revision_id"], "OBSERVES_ATTEMPT", incoming=True)
    if ref.kind == "BRANCH":
        yield from link("WORKSPACE", row["workspace_id"], "CONTAINS", incoming=True)
        yield from link("AGENT", row["agent_id"], "ASSIGNED_TO")
        yield from link("CONTEXT", row["fork_context_id"], "FORKED_AT")
        yield from link("SESSION", row.get("fork_session_id"), "FORKED_IN_SESSION")
        if connection.DATABASE_DIALECT in {"pg", "postgresql"}:
            for point in related("SELECT CONTEXT_ID FROM WORKSPACE_CONTEXT WHERE BRANCH_ID=:id "
                                 "AND CONTEXT_TYPE='BRANCH_POINT' AND SESSION_ID IS NOT NULL ORDER BY CONTEXT_ID",
                                 row["branch_id"]):
                yield from link("CONTEXT", point["context_id"], "ON_BRANCH", incoming=True)
        # This reverse of SESSION -> ON_BRANCH also works for earlier handoffs
        # whose branch lacks a recorded fork session. The session owns its own
        # predecessor edge and each endpoint goes through normal authorization.
        for session in related("SELECT DISTINCT SESSION_ID FROM AGENT_SESSION WHERE BRANCH_ID=:id ORDER BY SESSION_ID", row["branch_id"]):
            yield from link("SESSION", session["session_id"], "ON_BRANCH", incoming=True)
        yield from link("BRANCH", row["parent_branch_id"], "PARENT_BRANCH")
        branches = lineage_execution.relation_pages(tx,
            "SELECT BRANCH_ID FROM CONTEXT_BRANCHES WHERE PARENT_BRANCH_ID=:id "
            "ORDER BY BRANCH_ID",
            {"id": row["branch_id"]}, items,
        )
        for branch in branches:
            yield from link("BRANCH", branch["branch_id"], "PARENT_BRANCH", incoming=True)
        merges = lineage_execution.relation_pages(tx,
            "SELECT MERGE_ID,SOURCE_BRANCH_ID FROM CX_CONTEXT_MERGES "
            "WHERE SOURCE_BRANCH_ID=:id OR TARGET_BRANCH_ID=:id ORDER BY CREATED_AT,MERGE_ID",
            {"id": row["branch_id"]}, items,
        )
        for merge in merges:
            relation = "MERGED_SOURCE" if merge["source_branch_id"] == row["branch_id"] else "MERGED_TARGET"
            yield from link("MERGE", merge["merge_id"], relation)
    if ref.kind == "CONTEXT":
        yield from link("CONTEXT", row["parent_context_id"], "PARENT_CONTEXT")
        yield from link("BRANCH", row["branch_id"], "ON_BRANCH")
        yield from link("SESSION", row["session_id"], "CONTAINS", incoming=True)
        origins = lineage_execution.relation_pages(tx,
            "SELECT PLAN_ID FROM CX_TASK_ORIGINS WHERE SOURCE_KIND='CONTEXT' AND SOURCE_ID=:id "
            "ORDER BY PLAN_ID",
            {"id": key}, items,
        )
        for origin in origins:
            yield from link("TASK_SOURCE", origin["plan_id"], "LOCATES_CONTEXT", incoming=True)
    if ref.kind == "SESSION":
        yield from link("WORKSPACE", row["workspace_id"], "CONTAINS", incoming=True)
        yield from link("BRANCH", row["branch_id"], "ON_BRANCH")
        yield from link("SESSION", row["predecessor_session_id"], "PREDECESSOR_SESSION")
        for context in related("SELECT CONTEXT_ID FROM WORKSPACE_CONTEXT WHERE SESSION_ID=:id ORDER BY CONTEXT_ID", row["session_id"]):
            yield from link("CONTEXT", context["context_id"], "CONTAINS")
    if ref.kind == "MESSAGE":
        origins = related("SELECT PLAN_ID FROM CX_TASK_ORIGINS WHERE SOURCE_KIND='MESSAGE' AND SOURCE_ID=:id ORDER BY PLAN_ID", key)
        for origin in origins:
            yield from link("TASK_SOURCE", origin["plan_id"], "LOCATES_MESSAGE", incoming=True)
    if ref.kind == "AGENT":
        configured = tx.query_one("SELECT LLM_PROFILE_ID FROM CX_NATIVE_AGENTS WHERE AGENT_ID=:id", {"id": key})
        if configured:
            yield from link("MODEL_PROFILE", configured["llm_profile_id"], "CONFIGURED_PROFILE")
        for asset in related("SELECT BINDING_ID FROM CX_AGENT_ASSET_BINDINGS WHERE AGENT_ID=:id AND STATUS='ACTIVE' ORDER BY BINDING_ID", key):
            yield from link("AGENT_ASSET", asset["binding_id"], "CONFIGURED_ASSET")
        plans = lineage_execution.relation_pages(tx,
            "SELECT PLAN_ID FROM TASK_PLANS WHERE AGENT_ID=:id" + getattr(connection, "TASK_PLAN_PARTITION_FILTER", "")
            + " ORDER BY PLAN_ID", {"id": key}, items,
        )
        for plan in plans:
            yield from link("TASK", plan["plan_id"], "ASSIGNED_TO", incoming=True)
        for request in lineage_execution.related_rows(tx, "MODEL_REQUEST", "AGENT_ID", key, items):
            yield from link("MODEL_REQUEST", request, "CALLED_MODEL")
        relationships = lineage_execution.relation_pages(tx,
            "SELECT PRINCIPAL_ID,RELATIONSHIP_ROLE FROM CX_AGENT_RELATIONSHIPS WHERE AGENT_ID=:id "
            "AND STATUS='ACTIVE' AND ENDED_AT IS NULL ORDER BY RELATIONSHIP_ROLE,PRINCIPAL_ID",
            {"id": key}, items,
        )
        for owner in relationships:
            yield from link("PERSON", owner["principal_id"], owner["relationship_role"], incoming=True)
    if ref.kind == "AGENT_ASSET":
        yield from link("AGENT", row["agent_id"], "CONFIGURED_ASSET", incoming=True)
        item = row["source"]
        yield from source(item["family"], item["entity_id"], item["revision_id"], item["content_digest"], "REFERENCED_SOURCE")
    if ref.kind == "PERSON":
        memberships = lineage_execution.relation_pages(tx,
            "SELECT ORGANIZATION_ID FROM CX_ORGANIZATION_MEMBERS WHERE PRINCIPAL_ID=:id AND STATUS='ACTIVE' "
            "AND (VALID_UNTIL IS NULL OR VALID_UNTIL>CURRENT_TIMESTAMP) "
            "ORDER BY ORGANIZATION_ID",
            {"id": key}, items,
        )
        for membership in memberships:
            yield from link("ORGANIZATION", membership["organization_id"], "MEMBER_OF")
        owned = lineage_execution.relation_pages(tx,
            "SELECT AGENT_ID, RELATIONSHIP_ROLE FROM CX_AGENT_RELATIONSHIPS WHERE PRINCIPAL_ID=:id "
            "AND STATUS='ACTIVE' AND ENDED_AT IS NULL ORDER BY RELATIONSHIP_ROLE,AGENT_ID",
            {"id": key}, items,
        )
        for relationship in owned:
            yield from link("AGENT", relationship["agent_id"], relationship["relationship_role"])
    if ref.kind == "ORGANIZATION":
        yield from link("ORGANIZATION", row["parent_id"], "PARENT_ORGANIZATION")
    if ref.kind == "TASK_SOURCE":
        yield from link("TASK", key, "ORIGINATED_FROM", incoming=True)
        if row["source_kind"] == "CONTEXT":
            yield from link("CONTEXT", row["source_id"], "LOCATES_CONTEXT", digest=row["source_digest"])
        elif row["source_kind"] == "MESSAGE":
            yield from link("MESSAGE", row["source_id"], "LOCATES_MESSAGE", digest=row["source_digest"])
        else:
            yield from source(row["source_kind"], row["source_id"], row["revision_id"], row["source_digest"], "RESOLVES_SOURCE")
    if ref.kind in REVISION_KINDS.values():
        for original in row["original_sources"]:
            yield from source(original["family"], original["entity_id"], original["revision_id"],
                              original["content_digest"], "DERIVED_FROM")
        parameters = {"family": row["family"], "entity": row["entity_id"], "rev": row["revision_id"],
                      "digest": row["content_digest"]}
        prior = lineage_execution.relation_pages(tx,
            "SELECT PLAN_ID FROM CX_TASK_ORIGINS WHERE SOURCE_KIND=:family AND SOURCE_ID=:entity "
            "AND REVISION_ID=:rev AND SOURCE_DIGEST=:digest ORDER BY PLAN_ID",
            parameters, items,
        )
        for origin in prior:
            yield from link("TASK_SOURCE", origin["plan_id"], "RESOLVES_SOURCE", incoming=True)
        usages = lineage_execution.relation_pages(tx,
            "SELECT ASSEMBLY_ID,ITEM_NO FROM CX_CONTEXT_ASSEMBLY_ITEMS WHERE FAMILY=:family "
            "AND ENTITY_ID=:entity AND REVISION_ID=:rev AND CONTENT_DIGEST=:digest "
            "ORDER BY ASSEMBLY_ID,ITEM_NO",
            parameters, items,
        )
        for item in usages:
            yield from link("ASSEMBLY_SOURCE", f"{item['assembly_id']}:{item['item_no']}", "REFERENCED_SOURCE", incoming=True)
        outputs = lineage_execution.relation_pages(tx,
            "SELECT r.NATIVE_ENTITY_ID FROM CX_CANDIDATE_SOURCES s JOIN CX_CONTINUITY_ARTIFACT_REVS r "
            "ON r.CANDIDATE_ID=s.CANDIDATE_ID AND r.CANDIDATE_REVISION_NO=s.REVISION_NO "
            "JOIN CX_CONTINUITY_ARTIFACTS a ON a.ARTIFACT_ID=r.ARTIFACT_ID "
            "WHERE a.FAMILY='KNOWLEDGE' AND s.FAMILY=:family AND s.ENTITY_ID=:entity "
            "AND s.SOURCE_REVISION_ID=:rev AND s.CONTENT_DIGEST=:digest "
            "ORDER BY r.NATIVE_ENTITY_ID", parameters, items,
        )
        for item in outputs:
            yield from link("KNOWLEDGE_REVISION", item["native_entity_id"], "DERIVED_FROM",
                            incoming=True, digest=row["content_digest"])
        if ref.kind == "SOURCE_REVISION":
            yield from link("BUSINESS_RECEIPT", key, "RECORDED_IN", incoming=True, digest=row["content_digest"])
            businesses = lineage_execution.relation_pages(tx,
                "SELECT OBJECT_ID,PLAN_ID FROM CX_TASK_BUSINESS_LINKS WHERE SOURCE_REVISION_ID=:id AND SOURCE_DIGEST=:digest "
                "ORDER BY OBJECT_ID,PLAN_ID",
                {"id": key, "digest": row["content_digest"]}, items,
            )
            for business in businesses:
                try:
                    _read_task(tx, actor, str(business["plan_id"]))
                except PermissionError:
                    continue
                yield from link("BUSINESS_OBJECT", business["object_id"], "BUSINESS_SOURCE", incoming=True, digest=row["content_digest"])
    if ref.kind == "WORK_CONTRACT":
        for item in row["execution_links"]:
            kind = "GRAPH_RUN" if item["link_kind"] == "GRAPH" else item["link_kind"]
            yield from link(kind, item["entity_id"], "BINDS_EXECUTION")
        for item in row["content"]["sources"]:
            yield from source(item["family"], item["entity_id"], item["revision_id"], item["content_digest"], "REFERENCED_SOURCE")
    if ref.kind == "CONTINUITY":
        context = tx.query_one(
            "SELECT ASSEMBLY_ID FROM CX_TASK_CONTINUITY_CONTEXT WHERE CONTINUITY_ID=:id", {"id": key},
        )
        if context:
            yield from link("CONTEXT_ASSEMBLY", context["assembly_id"], "PREPARED_INPUT")
    if ref.kind == "CONTEXT_ASSEMBLY":
        items_used = lineage_execution.relation_pages(tx,
            "SELECT ITEM_NO FROM CX_CONTEXT_ASSEMBLY_ITEMS WHERE ASSEMBLY_ID=:id "
            "ORDER BY ITEM_NO", {"id": key}, items,
        )
        for item in items_used:
            yield from link("ASSEMBLY_SOURCE", f"{key}:{item['item_no']}", "ASSEMBLED_SOURCE")
    if ref.kind == "ASSEMBLY_SOURCE":
        yield from link("CONTEXT_ASSEMBLY", row["assembly_id"], "ASSEMBLED_SOURCE", incoming=True)
        yield from source(row["family"], row["entity_id"], row["revision_id"], row["content_digest"], "REFERENCED_SOURCE")
    if ref.kind == "SDD_REVISION":
        software_tasks = lineage_execution.relation_pages(tx,
            "SELECT PLAN_ID FROM CX_TASK_SDD_LINKS WHERE REVISION_ID=:id AND REVISION_DIGEST=:digest "
            "ORDER BY PLAN_ID",
            {"id": key, "digest": row["content_digest"]}, items,
        )
        for item in software_tasks:
            yield from link("TASK", item["plan_id"], "ENGINEERING_BASELINE", incoming=True)
    if ref.kind == "DB4A2A":
        if row["transport"] == "DB_MEDIATED":
            yield from link("CONTEXT", row["context_ref"], "REFERENCED_CONTEXT", digest=row["snapshot_digest"])
            yield from link("BRANCH", row["source_branch"], "SOURCE_BRANCH")
        yield from link("BRANCH", row["child_branch_id"], "CREATED_BRANCH")
        yield from link("AGENT", row["receiver_agent_id"], "ASSIGNED_TO")
    if ref.kind == "MERGE":
        yield from link("BRANCH", row["source_branch_id"], "MERGED_SOURCE", incoming=True)
        yield from link("BRANCH", row["target_branch_id"], "MERGED_TARGET", incoming=True)
        yield from link("CONTEXT", row["fork_context_id"], "COMMON_CONTEXT")
        yield from link("CONTEXT", row["result_context_id"], "RESULT_CONTEXT")
        raw = row["evidence_json"]
        evidence = json.loads(raw.read() if hasattr(raw, "read") else raw)
        for context in evidence["accepted"]:
            yield from link("CONTEXT", context["context_id"], "ACCEPTED_CONTEXT", digest=context["digest"])
    if ref.kind in lineage_execution.EVIDENCE:
        for kind, identifier, relation, incoming in lineage_execution.relations(tx, ref.kind, key, row, items):
            yield from link(kind, identifier, relation, incoming=incoming)


ROOT_KINDS = frozenset({
    "TASK", "BRANCH", "WORKSPACE", "SESSION", "CONTEXT", "MESSAGE", "DB4A2A", "MERGE", "AGENT", "TASK_SOURCE",
    "WORK_CONTRACT", "AGENT_ASSET", "BUSINESS_OBJECT", "BUSINESS_RECEIPT",
    "PERSON", "ORGANIZATION", "CONTEXT_ASSEMBLY", "ASSEMBLY_SOURCE",
}) | frozenset(REVISION_KINDS.values()) | lineage_execution.EVIDENCE.keys()


def _agent_task_in_domain(tx, actor, domain, task):
    if task["agent_id"] != actor or not task_origins._domain_member(tx, actor, domain):
        return False
    domains = tx.query(
        "SELECT SECURITY_DOMAIN_ID FROM CX_TASK_ORIGINS WHERE PLAN_ID=:id "
        "UNION SELECT SECURITY_DOMAIN_ID FROM CX_TASK_CONTINUITY_LINKS WHERE CANONICAL_TASK_ID=:key",
        {"id": task["plan_id"], "key": str(task["plan_id"])},
    )
    if not domains:
        # Older tasks have no explicit domain. Only resolve an unambiguous owner.
        domains = tx.query(
            "SELECT m.SECURITY_DOMAIN_ID FROM CX_DOMAIN_MEMBERS m JOIN CX_SECURITY_DOMAINS d "
            "ON d.SECURITY_DOMAIN_ID=m.SECURITY_DOMAIN_ID WHERE m.PRINCIPAL_ID=:actor "
            "AND m.STATUS='ACTIVE' AND d.STATUS='ACTIVE' "
            "AND (m.VALID_UNTIL IS NULL OR m.VALID_UNTIL>CURRENT_TIMESTAMP)", {"actor": actor})
    return {item["security_domain_id"] for item in domains} == {domain}


def _agent_workspace_ids(tx, task):
    workspace_ids = {
        str(item["workspace_id"])
        for item in tx.query(
            "SELECT WORKSPACE_ID FROM WORKSPACE_TASKS WHERE PLAN_ID=:id",
            {"id": task["plan_id"]},
        )
    }
    if task.get("branch_id"):
        branch = tx.query_one(
            "SELECT WORKSPACE_ID FROM CONTEXT_BRANCHES WHERE BRANCH_ID=:id",
            {"id": context_merge.native_id(task["branch_id"])},
        )
        if branch:
            workspace_ids.add(str(branch["workspace_id"]))
    return workspace_ids


def _agent_evidence_in_domain(tx, actor, ref, row, domain, root, task):
    if ref.kind == "TASK":
        return ref == root
    if ref.kind in {"STEP", "TOOL_CALL"}:
        return str(row["plan_id"]) == root.identifier
    if ref.kind == "BUSINESS_OBJECT":
        return all(link["security_domain_id"] == domain and str(link["plan_id"]) == root.identifier
                   for link in row["links"])
    if ref.kind == "BUSINESS_RECEIPT" and str(row["plan_id"]) != root.identifier:
        return False
    if ref.kind == "CONTINUITY" and str(row["canonical_task_id"]) != root.identifier:
        return False
    if ref.kind in {"WORKSPACE", "BRANCH", "SESSION", "CONTEXT", "MERGE"}:
        workspace_ids = _agent_workspace_ids(tx, task)
        if not workspace_ids:
            return False
        if ref.kind == "WORKSPACE":
            return str(row["workspace_id"]) in workspace_ids
        if ref.kind in {"BRANCH", "SESSION", "CONTEXT"}:
            if str(row["workspace_id"]) not in workspace_ids:
                return False
            agent_id = row.get("agent_id")
            return bool(agent_id and task_origins._domain_member(tx, agent_id, domain))
        for branch_id in (row["source_branch_id"], row["target_branch_id"]):
            branch = context_merge.branch_row(tx, branch_id)
            if (not branch or str(branch["workspace_id"]) not in workspace_ids
                    or not task_origins._domain_member(tx, branch["agent_id"], domain)):
                return False
        return True
    return row.get("security_domain_id") == domain


def inspect(actor, kind, identifier, *, depth=2, limit=40, agent_domain=None):
    kind = kind.upper()
    if kind not in ROOT_KINDS or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}", identifier):
        raise ValueError("invalid lineage object")
    if not 1 <= depth <= 3 or not 2 <= limit <= 80:
        raise ValueError("lineage traversal exceeds its bounds")
    root = Ref(kind, identifier)

    def work(tx):
        row, node = _read(tx, actor, root)
        if agent_domain is not None and (
            kind != "TASK" or not _agent_task_in_domain(tx, actor, agent_domain, row)
        ):
            raise PermissionError("task outside Agent domain")
        visible = {root: (row, node)}
        task_workspace_ids = _agent_workspace_ids(tx, row) if agent_domain is not None else None
        frontier = deque([(root, 0)])
        denied = set()
        edges = {}
        limit_reached = False
        while frontier:
            current, level = frontier.popleft()
            if level == depth:
                continue
            row, _ = visible[current]
            for other, relation, incoming, digest in _relations(tx, actor, current, row, limit + 1):
                if other in denied:
                    continue
                if agent_domain is not None and other.kind not in {
                    "TASK", "STEP", "TOOL_CALL", "TASK_SOURCE", "CONTINUITY", "BUSINESS_OBJECT",
                    "BUSINESS_RECEIPT", "MESSAGE", *REVISION_KINDS.values(),
                    "WORKSPACE", "BRANCH", "SESSION", "CONTEXT", "MERGE",
                }:
                    continue
                if other not in visible:
                    try:
                        if (current.kind == "TASK" and other.kind == "DB4A2A"
                                and relation == "DISPATCHED_AS" and not incoming):
                            dispatch_row = _read_task_linked_dispatch(
                                tx, actor, current.identifier, other.identifier)
                            item = (dispatch_row, _dispatch_node(other, dispatch_row, access_basis="TASK_LINK"))
                        else:
                            scoped_workspace_read = agent_domain is not None and other.kind in {
                                "WORKSPACE", "BRANCH", "SESSION", "CONTEXT", "MERGE",
                            }
                            if scoped_workspace_read:
                                item = _read(
                                    tx, actor, other, task_graph_domain=agent_domain,
                                    task_workspace_ids=task_workspace_ids,
                                )
                            else:
                                item = _read(tx, actor, other)
                        if agent_domain is not None and not _agent_evidence_in_domain(
                            tx, actor, other, item[0], agent_domain, root, visible[root][0]
                        ):
                            raise PermissionError("evidence outside Agent domain")
                    except (PermissionError, ContinuityError):
                        denied.add(other)
                        continue
                    if len(visible) == limit:
                        limit_reached = True
                        break
                    visible[other] = item
                    frontier.append((other, level + 1))
                left, right = (other, current) if incoming else (current, other)
                evidence = {
                    "from": left.key, "to": right.key, "type": relation,
                    "label": relation, "evidence_id": current.identifier,
                }
                if digest:
                    evidence["observed_digest"] = digest
                    target = visible[right][1]
                    evidence["matches_current"] = (target.get("digest") or target.get("content_digest")) == digest
                edge_key = (left, right, relation)
                if edge_key not in edges or (digest and "observed_digest" not in edges[edge_key]):
                    edges[edge_key] = evidence
        return {
            "root": root.key, "nodes": [node for _, node in visible.values()],
            "edges": list(edges.values()), "limit_reached": limit_reached,
        }

    return connection.execute_transaction_callback(work)
