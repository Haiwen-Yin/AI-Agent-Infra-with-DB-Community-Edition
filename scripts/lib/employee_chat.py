"""Employee direct chat. Ownership is a current relationship, never a client claim."""

from . import connection, identity_api, native_agent_api


def channels(actor):
    """Membership only, even for a viewer with administrative visibility."""
    identity_api._require(actor, "channels.read")
    return identity_api._required_query(
        "SELECT DISTINCT c.CHANNEL_ID,c.CHANNEL_NAME,m.MEMBER_ROLE FROM CX_CHANNELS c "
        "JOIN CX_CHANNEL_MEMBERS m ON m.CHANNEL_ID=c.CHANNEL_ID "
        "JOIN CX_DOMAIN_MEMBERS d ON d.SECURITY_DOMAIN_ID=c.SECURITY_DOMAIN_ID "
        "AND d.PRINCIPAL_ID=m.PRINCIPAL_ID "
        "WHERE m.PRINCIPAL_ID=:actor AND c.STATUS='ACTIVE' AND m.STATUS='ACTIVE' "
        "AND c.CHANNEL_ID<>'CH_PLATFORM_ADMINISTRATION' AND d.STATUS='ACTIVE' "
        "AND (m.VALID_UNTIL IS NULL OR m.VALID_UNTIL>CURRENT_TIMESTAMP) "
        "AND (d.VALID_UNTIL IS NULL OR d.VALID_UNTIL>CURRENT_TIMESTAMP) "
        "ORDER BY c.CHANNEL_NAME,c.CHANNEL_ID", {"actor": actor})


def channel_reads(actor, channel_ids, *, message_ids=(), reader=""):
    """Count unread messages in the recent visible page. Acknowledge only rendered IDs."""
    ids = list(dict.fromkeys(channel_ids))
    if (not 1 <= len(ids) <= 100 or len(message_ids) > 100
            or any(not isinstance(i, str) or not 1 <= len(i) <= 128 for i in [*ids, *message_ids])
            or (message_ids and (len(ids) != 1 or not reader))):
        raise ValueError("Invalid channel page")
    if not identity_api.entry_allowed(actor, "APP"):
        raise PermissionError("Application access is disabled")
    identity_api._require(actor, "channels.read")

    def work(tx):
        if message_ids:
            # Serialize acknowledgements from both clients, without locking the entire channel.
            if not tx.query_one("SELECT MEMBER_ID FROM CX_CHANNEL_MEMBERS "
                                "WHERE CHANNEL_ID=:cid AND PRINCIPAL_ID=:actor FOR UPDATE",
                                {"cid":ids[0], "actor":actor}):
                raise PermissionError("Channel unavailable")
        org = _organization(actor, tx.query)
        params = {"actor":actor, **{f"chan{i}":key for i,key in enumerate(ids)}}
        selected = ",".join(f":chan{i}" for i in range(len(ids)))
        members = native_agent_api._rows(tx.query(
            "SELECT m.CHANNEL_ID,m.MEMBER_ID,d.MEMBERSHIP_ID FROM CX_CHANNEL_MEMBERS m "
            "JOIN CX_CHANNELS c ON c.CHANNEL_ID=m.CHANNEL_ID "
            "JOIN CX_DOMAIN_MEMBERS d ON d.SECURITY_DOMAIN_ID=c.SECURITY_DOMAIN_ID "
            "AND d.PRINCIPAL_ID=m.PRINCIPAL_ID "
            f"WHERE m.CHANNEL_ID IN ({selected}) AND m.PRINCIPAL_ID=:actor "
            "AND c.CHANNEL_ID<>'CH_PLATFORM_ADMINISTRATION' AND c.STATUS='ACTIVE' "
            "AND m.STATUS='ACTIVE' AND (m.VALID_UNTIL IS NULL OR m.VALID_UNTIL>CURRENT_TIMESTAMP) "
            "AND d.STATUS='ACTIVE' AND (d.VALID_UNTIL IS NULL OR d.VALID_UNTIL>CURRENT_TIMESTAMP)", params))
        scopes = {row["channel_id"]:native_agent_api._digest([actor, org, row]) for row in members}
        if message_ids and scopes.get(ids[0]) != reader:
            raise PermissionError("Channel access changed")
        if not scopes:
            return {}
        params = {"actor":actor}
        choices = []
        for index,(cid,scope) in enumerate(scopes.items()):
            choices.append(f"WHEN :cid{index} THEN :scope{index}")
            params[f"cid{index}"] = cid
            params[f"scope{index}"] = scope
        allowed = ",".join(f":cid{i}" for i in range(len(scopes)))
        # Match list_channel_messages ordering, private participants and redaction.
        # A streaming placeholder must stay unread when its final answer replaces it.
        sql = ("SELECT v.CHANNEL_ID,v.MESSAGE_ID FROM ("
               "SELECT m.CHANNEL_ID,m.MESSAGE_ID,m.MESSAGE_TYPE,m.PRINCIPAL_ID,"
               "ROW_NUMBER() OVER (PARTITION BY m.CHANNEL_ID ORDER BY m.CREATED_AT DESC,m.MESSAGE_ID DESC) AS RN "
               "FROM CX_CHANNEL_MESSAGES m JOIN CX_PRINCIPALS p ON p.PRINCIPAL_ID=m.PRINCIPAL_ID "
               f"WHERE m.CHANNEL_ID IN ({allowed}) AND m.REDACTED_AT IS NULL "
               "AND (m.THREAD_TYPE NOT IN ('PRIVATE','DIRECT') OR EXISTS ("
               "SELECT 1 FROM CX_CHANNEL_THREAD_MEMBERS tm WHERE tm.THREAD_ID=m.THREAD_ID "
               "AND tm.PRINCIPAL_ID=:actor AND tm.STATUS='ACTIVE' "
               "AND (tm.VALID_UNTIL IS NULL OR tm.VALID_UNTIL>CURRENT_TIMESTAMP)))) v "
               "WHERE v.RN<=100 AND v.PRINCIPAL_ID<>:actor AND v.MESSAGE_TYPE<>'AGENT_RESPONSE_STREAMING' "
               "AND NOT EXISTS (SELECT 1 FROM CX_CHANNEL_READS r WHERE r.MESSAGE_ID=v.MESSAGE_ID "
               "AND r.READER_DIGEST=CASE v.CHANNEL_ID " + " ".join(choices) + " END)")
        unread = native_agent_api._rows(tx.query(sql, params))
        acknowledged = set(message_ids) & {row["message_id"] for row in unread}
        if acknowledged:
            binds = {f"mid{i}":mid for i,mid in enumerate(sorted(acknowledged))}
            wanted = ",".join(":"+key for key in binds)
            tx.execute("INSERT INTO CX_CHANNEL_READS(READER_DIGEST,MESSAGE_ID) "
                       "SELECT :reader,MESSAGE_ID FROM CX_CHANNEL_MESSAGES WHERE CHANNEL_ID=:cid "
                       f"AND MESSAGE_ID IN ({wanted})", dict(binds,reader=reader,cid=ids[0]))
        result = {key:dict(reader=value, unread=0) for key,value in scopes.items()}
        for row in unread:
            if row["message_id"] not in acknowledged:
                result[row["channel_id"]]["unread"] += 1
        return result

    return connection.execute_transaction_callback(work)


def _relationships(actor, agent_id=None, *, transaction=None):
    if any(identity_api.effective_access(actor, action)["decision"] != "ALLOW"
           for action in ("agents.read", "agents.operate")):
        return []
    visibility = ("1=1" if identity_api.effective_access(actor, "agents.read.all")["decision"] == "ALLOW"
                  else identity_api._agent_visibility_clause(actor))
    params = {"principal_id": actor}
    target = ""
    if agent_id is not None:
        target = " AND a.AGENT_ID=:agent_id"
        params["agent_id"] = agent_id
    query = transaction.query if transaction is not None else connection.execute_query
    return native_agent_api._rows(query(
        "SELECT a.AGENT_ID,p.DISPLAY_NAME,a.STATUS,a.ACTIVATION_STATE,r.RELATIONSHIP_ID,"
        "r.RELATIONSHIP_ROLE FROM CX_NATIVE_AGENTS a "
        "JOIN CX_PRINCIPALS p ON p.PRINCIPAL_ID=a.AGENT_ID "
        "JOIN CX_AGENT_RELATIONSHIPS r ON r.AGENT_ID=a.AGENT_ID "
        "JOIN CX_PRINCIPALS h ON h.PRINCIPAL_ID=r.PRINCIPAL_ID "
        "WHERE h.PRINCIPAL_ID=:principal_id AND h.PRINCIPAL_TYPE='HUMAN' AND h.STATUS='ACTIVE' "
        "AND p.PRINCIPAL_TYPE='AGENT' AND p.STATUS='ACTIVE' "
        "AND a.SOURCE='PLATFORM_CREATED' AND a.AGENT_KIND='BUSINESS' AND a.IS_PROTECTED='N' "
        "AND r.STATUS='ACTIVE' AND r.RELATIONSHIP_ROLE IN ('PRIMARY_OWNER','OPERATOR') "
        "AND (" + visibility + ")" + target +
        " ORDER BY a.AGENT_ID,r.RELATIONSHIP_ROLE DESC,r.RELATIONSHIP_ID", params))


def list_agents(actor, *, with_unread=False):
    with identity_api.cached_authorization():
        result = {}
        grants = {}
        for row in _relationships(actor):
            grants.setdefault(row["agent_id"], row["relationship_id"])
            # A current owner with an additional operator grant appears only once.
            result.setdefault(row["agent_id"], {
                "agent_id": row["agent_id"], "display_name": row["display_name"],
                "group": "OWNED" if row["relationship_role"] == "PRIMARY_OWNER" else "AUTHORIZED",
                "available": row["status"] == row["activation_state"] == "ACTIVE",
            })
        if with_unread and result:
            org = _organization(actor, connection.execute_query)
            keys = {native_agent_api._digest([actor, agent, grants[agent], org]): agent
                    for agent in result if result[agent]["available"]}
            conversations = list(keys)
            for start in range(0, len(keys), 100):
                params = {f"c{i}": key for i, key in enumerate(conversations[start:start+100])}
                rows = connection.execute_query(
                    "SELECT t.CONVERSATION_ID,e.AGENT_ID,COUNT(*) AS UNREAD_COUNT FROM CX_EMPLOYEE_TURNS t "
                    "JOIN CX_RUNTIME_EXECUTIONS e ON e.EXECUTION_ID=t.EXECUTION_ID "
                    "WHERE t.READ_AT IS NULL AND e.STATUS='COMPLETED' AND t.CONVERSATION_ID IN ("
                    + ",".join(":"+name for name in params) + ") GROUP BY t.CONVERSATION_ID,e.AGENT_ID", params)
                for row in native_agent_api._rows(rows):
                    agent = keys.get(row["conversation_id"])
                    if agent and row["agent_id"] == agent:
                        result[agent]["unread"] = int(row["unread_count"])
        return list(result.values())


def require_agent(actor, agent_id, *, relationship_id=None, transaction=None):
    """Pin retries, queued work and results to the original grant, even after regrant."""
    rows = _relationships(actor, agent_id, transaction=transaction) if agent_id else []
    if (not rows or rows[0]["status"] != "ACTIVE" or rows[0]["activation_state"] != "ACTIVE"
            or (relationship_id is not None and rows[0]["relationship_id"] != relationship_id)):
        raise PermissionError("Private Agent conversation is unavailable")
    return rows[0]


def _conversation(actor, agent_id, tx=None):
    if not identity_api.entry_allowed(actor, "APP"):
        raise PermissionError("Application access is disabled")
    grant = require_agent(actor, agent_id, transaction=tx)
    query = tx.query if tx else connection.execute_query
    return native_agent_api._digest([actor, agent_id, grant["relationship_id"], _organization(actor, query)])


def _organization(actor, query):
    orgs = native_agent_api._rows(query(
        "SELECT MEMBERSHIP_ID,ORGANIZATION_ID FROM CX_ORGANIZATION_MEMBERS "
        "WHERE PRINCIPAL_ID=:actor AND MEMBERSHIP_KIND='PRIMARY' AND STATUS='ACTIVE' "
        "AND (VALID_UNTIL IS NULL OR VALID_UNTIL>CURRENT_TIMESTAMP)", {"actor": actor}))
    if len(orgs) != 1:
        raise PermissionError("An active primary organization is required")
    return orgs[0]


def check_execution(execution, *, actor=None, tx=None):
    """Recheck the actual human grant before processing and again before delivery."""
    execution_id = execution["execution_id"]
    payload = native_agent_api._parse(execution.get("input_json"), {})
    meta = payload.get("employee_chat") if isinstance(payload, dict) else None
    if not execution_id.startswith("EXE_DM_") and meta is None:
        return
    if not isinstance(meta, dict) or not execution_id.startswith("EXE_DM_"):
        raise PermissionError("Invalid direct conversation")
    owner = meta["actor"]
    if (actor is not None and actor != owner) or meta["conversation"] != _conversation(owner, execution["agent_id"], tx):
        raise PermissionError("Conversation access changed")
    query = tx.query_one if tx else connection.execute_query_one
    if not query("SELECT TURN_NO FROM CX_EMPLOYEE_TURNS WHERE EXECUTION_ID=:execution "
                 "AND CONVERSATION_ID=:conversation AND REQUEST_DIGEST=:digest",
                 {"execution": execution_id, "conversation": meta["conversation"],
                  "digest": native_agent_api._digest(payload)}):
        raise PermissionError("Conversation input changed")


def _turns(conversation, agent_id, tx, *, limit=40, before=None):
    params = {"conversation": conversation, "agent": agent_id, "limit": limit}
    older = ""
    if before is not None:
        older = " AND t.TURN_NO<:before"
        params["before"] = before
    rows = native_agent_api._rows(tx.query(
        "SELECT t.TURN_NO,t.EXECUTION_ID,t.REQUEST_DIGEST,t.READ_AT,e.STATUS,e.INPUT_JSON,e.OUTPUT_JSON "
        "FROM CX_EMPLOYEE_TURNS t JOIN CX_RUNTIME_EXECUTIONS e ON e.EXECUTION_ID=t.EXECUTION_ID "
        "WHERE t.CONVERSATION_ID=:conversation AND e.AGENT_ID=:agent" + older +
        " ORDER BY t.TURN_NO DESC" + identity_api._limit_clause(), params))
    turns = []
    for row in reversed(rows):
        payload = native_agent_api._parse(row["input_json"], {})
        if (payload.get("employee_chat", {}).get("conversation") != conversation
                or native_agent_api._digest(payload) != row["request_digest"]):
            raise PermissionError("Conversation integrity check failed")
        answer = native_agent_api._parse(row["output_json"], {}) if row["status"] == "COMPLETED" else {}
        turns.append(dict(turn=int(row["turn_no"]), execution_id=row["execution_id"], status=row["status"],
                          reply_digest=native_agent_api._digest(answer.get("content")) if answer.get("content") else None,
                          request_id=payload["employee_chat"]["request_id"], body=payload["messages"][-1]["content"],
                          reply=answer.get("content", ""), unread=row["read_at"] is None and row["status"] == "COMPLETED"))
    return turns


def history(actor, agent_id, before=None):
    def read(tx):
        key = _conversation(actor, agent_id, tx)
        return {"conversation": key, "items": _turns(key, agent_id, tx, before=before)}
    return connection.execute_transaction_callback(read)


def share(actor, agent_id, execution_id, channel_id, reply_digest):
    """Copy one reviewed answer, keeping private conversation identifiers out of the channel."""
    from . import content_security
    if (not execution_id.startswith("EXE_DM_") or channel_id == "CH_PLATFORM_ADMINISTRATION"
            or identity_api.is_global_read_only_principal(actor)):
        raise PermissionError("Sharing unavailable")

    def publish(tx):
        execution = native_agent_api._row(tx.query_one(
            "SELECT EXECUTION_ID,AGENT_ID,INPUT_JSON,OUTPUT_JSON,STATUS FROM CX_RUNTIME_EXECUTIONS "
            "WHERE EXECUTION_ID=:execution AND AGENT_ID=:agent FOR UPDATE",
            {"execution": execution_id, "agent": agent_id}))
        if not execution or execution["status"] != "COMPLETED":
            raise PermissionError("Result unavailable")
        check_execution(execution, actor=actor, tx=tx)
        reply = native_agent_api._parse(execution["output_json"], {}).get("content")
        if (not isinstance(reply, str) or not reply.strip() or len(reply) > 100000
                or native_agent_api._digest(reply) != reply_digest
                or reply.lstrip().lower().startswith("/platform")
                or content_security.scan(reply, "OUTPUT")["decision"] != "ALLOW"):
            raise ValueError("Result cannot be shared")
        identity_api._require(actor, "channels.read")
        channel = identity_api._assert_channel_member(actor, channel_id, "channels.write", transaction=tx)
        if (channel["member_role"] not in {"OWNER", "MEMBER", "OPERATOR", "MODERATOR"}
                or not tx.query_one("SELECT MEMBERSHIP_ID FROM CX_DOMAIN_MEMBERS WHERE SECURITY_DOMAIN_ID=:domain_id "
                                    "AND PRINCIPAL_ID=:actor AND STATUS='ACTIVE' "
                                    "AND (VALID_UNTIL IS NULL OR VALID_UNTIL>CURRENT_TIMESTAMP)",
                                    {"domain_id": channel["security_domain_id"], "actor": actor})):
            raise PermissionError("Channel unavailable")
        message_id = "MSG_DM_" + native_agent_api._digest([actor, execution_id, channel_id])[:56]
        params = {"message_id": message_id, "channel_id": channel_id, "actor": actor}
        if tx.query_one("SELECT MESSAGE_ID FROM CX_CHANNEL_MESSAGES WHERE MESSAGE_ID=:message_id "
                        "AND CHANNEL_ID=:channel_id AND PRINCIPAL_ID=:actor", params):
            return {"message_id": message_id, "idempotent": True}
        classification = channel.get("classification") or "INTERNAL"
        refs = {"source": "EMPLOYEE_AGENT_REPLY"}
        tx.execute("INSERT INTO CX_CHANNEL_MESSAGES(MESSAGE_ID,CHANNEL_ID,THREAD_TYPE,PRINCIPAL_ID,"
                   "BODY_TEXT,BODY_CLASSIFICATION,MESSAGE_TYPE,REFERENCE_JSON) VALUES "
                   "(:message_id,:channel_id,'CHANNEL',:actor,:body,:classification,'TEXT',:refs_json)",
                   dict(params, body=reply, classification=classification, refs_json=identity_api._json(refs)))
        identity_api._enqueue_channel_deliveries(message_id, channel_id, reply, "TEXT", refs, classification,
                                                  transaction=tx)
        tx.execute("UPDATE CX_CHANNELS SET UPDATED_AT=CURRENT_TIMESTAMP WHERE CHANNEL_ID=:channel_id",
                   {"channel_id": channel_id})
        identity_api._audit_tx(tx, actor, "EMPLOYEE_RESULT_SHARE", "CHANNEL_MESSAGE", message_id,
                               "ALLOW", "Source " + execution_id + " channel " + channel_id)
        return {"message_id": message_id, "idempotent": False}
    return connection.execute_transaction_callback(publish)


def mark_read(actor, agent_id, execution_id):
    def write(tx):
        key = _conversation(actor, agent_id, tx)
        tx.execute("UPDATE CX_EMPLOYEE_TURNS SET READ_AT=CURRENT_TIMESTAMP WHERE CONVERSATION_ID=:conversation "
                   "AND READ_AT IS NULL AND EXECUTION_ID=:execution AND EXISTS (SELECT 1 FROM CX_RUNTIME_EXECUTIONS "
                   "WHERE EXECUTION_ID=:execution AND STATUS='COMPLETED' AND AGENT_ID=:agent)",
                   {"conversation": key, "execution": execution_id, "agent": agent_id})
        return {"ok": True}
    return connection.execute_transaction_callback(write)


def send(actor, agent_id, conversation, request_id, body, language):
    from . import business_channel_runtime, native_runtime
    if not body.strip() or len(body.encode()) > 48 * 1024:
        raise ValueError("Invalid direct message")
    execution_id = "EXE_DM_" + native_agent_api._digest([conversation, request_id])[:56]

    def reserve(tx):
        agent = native_agent_api._row(tx.query_one(
            "SELECT TEMPLATE_VERSION_ID,TEMPLATE_ID,DEPLOYMENT_TARGET_ID,LLM_PROFILE_ID "
            "FROM CX_NATIVE_AGENTS WHERE AGENT_ID=:agent FOR UPDATE", {"agent": agent_id}))
        if not agent or _conversation(actor, agent_id, tx) != conversation:
            raise PermissionError("Conversation changed")
        existing = native_agent_api._row(tx.query_one(
            "SELECT STATUS,INPUT_JSON FROM CX_RUNTIME_EXECUTIONS WHERE EXECUTION_ID=:execution",
            {"execution": execution_id}))
        if existing:
            check_execution(dict(existing, execution_id=execution_id, agent_id=agent_id), actor=actor, tx=tx)
            original = native_agent_api._parse(existing["input_json"], {})
            if original["messages"][-1]["content"] != body or original["response_language"] != language:
                raise ValueError("Message request ID already used")
            return dict(execution_id=execution_id, status=existing["status"], idempotent=True)
        if not agent.get("llm_profile_id"):
            raise ValueError("Agent model unavailable")
        recent = _turns(conversation, agent_id, tx, limit=6)
        if recent and recent[-1]["status"] not in {"COMPLETED", "FAILED", "CANCELLED"}:
            raise ValueError("Wait for the previous execution")
        level, lang, guidance = business_channel_runtime.business_instructions(tx, agent, body, language)
        instructions = ("Answer the employee privately in " + ("Chinese" if lang == "zh" else "English")
                        + ". Only the supplied conversation is available. Do not claim external actions. "
                        + str(guidance or ""))
        messages = [{"role": "system", "content": instructions}, {"role": "user", "content": body}]
        payload = {"employee_chat": {"actor": actor, "conversation": conversation, "request_id": request_id},
                   "response_language": lang, "messages": messages}
        def fits():
            return len(native_agent_api._json(payload).encode()) <= 256 * 1024
        if not fits():
            raise ValueError("Direct message exceeds runtime input limit")
        for prior in reversed(recent):
            if prior["reply"]:
                messages[1:1] = [{"role": "user", "content": prior["body"]},
                                 {"role": "assistant", "content": prior["reply"]}]
                if not fits():
                    del messages[1:3]
                    break
        digest = native_agent_api._digest(payload)
        tx.execute("INSERT INTO CX_RUNTIME_EXECUTIONS(EXECUTION_ID,AGENT_ID,TARGET_ID,ISOLATION_LEVEL,STATUS,"
                   "INPUT_JSON,CONTEXT_DIGEST) VALUES(:execution,:agent,:target,:isolation,'PENDING',:payload,:digest)",
                   {"execution": execution_id, "agent": agent_id, "target": agent["deployment_target_id"],
                    "isolation": level, "payload": native_agent_api._json(payload), "digest": digest})
        tx.execute("INSERT INTO CX_EMPLOYEE_TURNS(CONVERSATION_ID,TURN_NO,EXECUTION_ID,REQUEST_DIGEST) "
                   "VALUES(:conversation,:turn,:execution,:digest)",
                   {"conversation": conversation, "turn": recent[-1]["turn"] + 1 if recent else 1,
                    "execution": execution_id, "digest": digest})
        native_runtime.bind_model_credential(tx, actor, execution_id, payload, required_scope="agents.operate")
        native_agent_api._audit(tx, actor, "EMPLOYEE_AGENT_CHAT", "EXECUTION", execution_id,
                                "ALLOW", "Agent " + agent_id + " conversation " + conversation)
        return dict(execution_id=execution_id, status="PENDING", idempotent=False)
    return connection.execute_transaction_callback(reserve)
