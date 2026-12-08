# Context and task lineage

> Installed product: **Chuanxu Community Edition**; supported backends: **oracle, pg, yashandb**; edition: **Community**; license: **Apache-2.0**. Other backends and Enterprise-only capabilities discussed below describe differences; they do not extend this package's scope.

Enrolled Agents can query `GET /api/gateway/lineage/TASK/{object_id}?depth=2&limit=40` with their Gateway bearer. Request both `tasks.read` and `graphs.read`. The task must belong to the Agent and resolve to its instance domain. The response includes only independently readable evidence with a verifiable domain or task binding. Depth ranges from 1 to 3 and the node budget from 2 to 80.

For Agent task queries, the graph may follow the task's associated workspace and its branches, sessions, contexts, and merges. The Agent must hold `workspaces.read`, own the task, and share its active Security Domain with the workspace's current Agent. Workspace objects must be linked to that task. Branch, session, and context objects must belong to that workspace and an Agent in the same Security Domain. Private contexts remain visible only to their owning Agent. Both sides of a merge must satisfy the workspace and domain bounds. This supports handoff history without exposing unrelated workspace records or cross-domain participants.

In Dashboard, open a Task or a Context Branch and select a node in its relationship graph. The **Object lineage** view under Graphs also accepts a record ID. A task created from a Channel message, workspace context, Memory version, Knowledge revision or synced Source retains the exact source reference and digest. The graph follows the stored source and execution links, subject to the current reader's permissions. The timeline shows the times recorded by the owning services.

A reviewer who can read a Task can follow its exact registered DB4A2A link to inspect bounded dispatch audit metadata, including sender, receiver, context reference, snapshot digest, expected version, branch policy, transport, and dispatch status. The projection contains references and audit metadata only. It does not expose context contents or replace the receiver Agent's independent access permissions. Direct lookup by dispatch ID remains limited to dispatch participants, and Task authority is rechecked during traversal.

For a branch merge, select the target and review the changes against the recorded fork point. Choose which source context entries to accept and enter the reason. If either branch changes during review, refresh the preview before submitting. The committed target checkpoint references the accepted entries. The merge record resolves their content under current access rules.

Branch-specific context writes and merge commits lock the same branch row. A write that wins the lock appears in the next preview; a write after the merge transition is rejected. Session checkpoints retain their session's branch ID so they follow the same rule. A `409` response requires a new preview before the reviewer can retry.

For production records such as a batch, an authorized task writer can register the namespaced external key and exact Source revision at `POST /api/tasks/{plan_id}/lineage/business-object`. Multiple tasks in the same Security Domain may refer to that key. The task association and the connector's observation have distinct records. The SDD link accepts the ID and digest of an approved baseline at `POST /api/tasks/{plan_id}/lineage/sdd`.

## External connector receipts

An installation operator can pin the documented receipt feed by configuring `CX_BUSINESS_RECEIPT_SOURCES` in the server configuration. For example, use `{"production-batch":{"source_id":"SRC_PRODUCTION_RECEIPTS","config_digest":"<registered source configuration digest>"}}`. The source must be an authorized HTTPS Document source. A completed managed source sync must have acquired the exact revision using the pinned configuration. Use a separate feed with operator-controlled publishing permissions for each business namespace.

The feed returns one JSON object with `schema_version` set to `1`, `receipt_id`, `namespace`, `object_key`, `attempt_id`, `request_digest`, `operation` (`READ` or `WRITE`) and `outcome` (`CONFIRMED` or `REJECTED`). The connector should emit the receipt after checking the authoritative operation result. The task writer attaches the captured revision using `POST /api/tasks/{plan_id}/lineage/business-receipt` with `object_id`, `attempt_id`, `source_revision_id` and `source_digest`. Authorization, source identity, source digest, business key and exact attempt digest are checked before attachment.

Reading or attaching a receipt records evidence and leaves the original execution lifecycle intact. An absent receipt leaves the external outcome unobserved. The application continues to enforce current access to the task, attempt, original business source and receipt source when it projects these relationships.
