# v5.0.6 release notes / 版本说明

Release date / 发布日期 · 2026-12-08

## Defect fixes and reliability / 缺陷修复与稳定性改进

迁移 126 为新委派保存 UTC 截止时刻，可区分夏令时回拨时重复的本地时间。历史委派沿用原先记录的本地时间。迁移 127 根据原会话、工作区和 Agent 的匹配关系，将缺少分支引用的旧检查点重新关联到活动分支。工作区 SDK 交接可传入 `expected_session_id`（空工作区传 `None`）。响应丢失后可用原条件重试，前序会话已变更时请调用 `recover_workspace` 核对。Gateway 频道事件可用本页末条消息 ID 作为 `before` 继续读取。

Migration 126 preserves the UTC instant of new delegation deadlines across repeated local hours. Existing deadlines retain their recorded local time. Migration 127 reconnects legacy checkpoints to their active branch when their session, workspace and Agent establish ownership. SDK callers can pass `expected_session_id` (use `None` for an empty workspace) and reconcile stale retries with `recover_workspace`. To continue paging Gateway channel events, pass the last message ID as `before`.

工作区 SDK 在同一事务中完成交接。中断会回滚本次交接，并发交接按工作区顺序执行。创建委派时会拒绝已经到期的截止时间；含时区的时间按对应时刻生效，无时区的时间按数据库会话当地时间解释。

Workspace SDK handoffs commit in one transaction. An interrupted handoff rolls back, and concurrent handoffs on one workspace execute in sequence. Delegation creation rejects elapsed deadlines. Timestamps with an offset identify an absolute instant; timestamps without an offset use the database session's local time.

从检查点创建并行分支或交接分支时，分支树与属性图会指向该检查点所属的父分支。迁移 125 会依据同一工作区的分叉检查点校正历史记录。

Parallel and handoff branches inherit their parent from the fork checkpoint. Migration 125 reconciles historical parents using fork checkpoints in the same workspace.

SDK 工作区交接从前序会话及其分支选择最近的可读上下文，避免引用并行分支中尚未合并的建议。上下文历史按数据库原始时间戳排序。

Workspace SDK handoffs now select the latest readable context of the predecessor session and its branch. Workspace history uses the full database timestamp.

同一会话并发保存检查点时，每次 SDK 调用都返回自己写入的记录 ID，供后续交接按 ID 回读正文。

Concurrent SDK checkpoint calls in one session now return the ID of their own write so a handoff can retrieve the corresponding content.

工作区与任务溯源按当前用户可读的节点填充查询窗口。排在前面的不可读记录不会遮住后续可读任务。

Workspace and task lineage now fill the node window with records the reader can access. Earlier inaccessible records no longer hide later readable tasks.

知识图读取有派生来源的条目时，会批量筛除已停用安全域或缺少当前读者成员资格的条目。其余条目仍逐一校验原始来源、修订和授权。

The Knowledge graph filters out derived entries in inactive domains or domains where a current reader lacks membership in one batch. The remaining entries retain their original-source, revision and authorization checks.

记忆图读取在单次请求内复用身份权限判定，仍逐条核验当前记忆、来源链及安全域授权。

Memory graph reads reuse identity permission decisions within one request while continuing to validate each current Memory, its source chain and security-domain access.

在崖山数据库上沿知识关系查找邻居时，查询同时核对当前用户和 Agent 对起点、邻居的读取权限。升级验收库在 512 MiB 共享池下通过了包含撤权和任务组装的原生回归；共享池容量需结合实际用户数、对象数与负载确定。

On YashanDB, Knowledge relationship queries check the current user’s and Agent’s access to both endpoints. The upgrade validation database passed the native regression suite, including revocation and task assembly, with a 512 MiB shared pool. Size the pool for the deployment’s users, objects and workload.

从 PostgreSQL 实体图检索关联实体时，循环关系会按同一实体编号去重，结果中排除查询起点。

Related-entity searches on PostgreSQL deduplicate entities in cycles and exclude the starting entity from the results.

企业版分配已发布的合规控制模板时，管理员可以按名称或 ID 搜索可见的 Agent，也可以翻页选择目标，再提交分配审批。

When assigning a published compliance profile in Enterprise, administrators can search visible Agents by name or ID, or load more candidates before requesting approval.

在 PostgreSQL 上，审阅者从任务属性图展开已关联的 DB4A2A 派发时，可以核对发送方、接收方和快照摘要。读取上下文正文仍需相应授权。

On PostgreSQL, task reviewers can follow a linked DB4A2A dispatch in the task graph to verify the sender, receiver and snapshot digest. Reading the context body requires its own authorization.

传统智能体管理页可分页加载注册表，查看有权访问的活跃会话和协作记录。请求失败时，页面保留已有记录并提供重试入口。

The legacy Agent Dashboard pages through the registry and shows authorized active sessions and collaborations. If a request fails, the page retains the loaded records and offers a retry.

按授权范围查询实体图时，服务将当前读者身份绑定到可见性条件，并在读取实体详情或遍历关系时检查起点与相邻实体。

Scoped entity graph reads bind the current reader to the visibility filter and check the starting entity and its neighbors when opening details or traversing a relationship.

兼容管理页面使用当前 Dashboard 会话的 CSRF 凭据提交表单。恢复暂停的分支会创建一个会话，重复恢复保留该会话；已关闭的分支拒绝恢复，对不存在的分支执行状态操作返回 404。

Legacy management forms submit the current Dashboard session’s CSRF token. Resuming a paused branch creates one session and repeating the request keeps that session. Closed branches reject resume requests, and state changes on missing branches return 404.

分支上下文链默认返回最早的 50 条记录，按入库时间和上下文 ID 稳定排序。分支统计显示实际会话数。标记经验时会返回已保存的知识 ID；提取经验可先预览错误记录和最近一条摘要，确认后可沿来源关系回查上下文。

Branch history opens on the earliest 50 contexts, ordered by their stored timestamps and IDs. Branch statistics include the recorded session count. Saving a lesson returns its Knowledge ID. Extraction previews error contexts and the latest summary, then links confirmed lessons to their source contexts.

工作区交接会保存分叉时的来源会话。受托审阅者可以从分支查看有权读取的交接会话，并沿其前序关系追溯交接来源。历史记录也可沿已保存的会话关系查询。

Workspace handoffs retain the session at the fork. An authorized reviewer can start at a branch, open its handoff session and follow its recorded predecessor, including for earlier handoffs.

Task 与 Loop 推进 Graph 节点时会指定绑定的运行 ID。同名节点同时就绪时，各次运行独立推进。恢复 PostgreSQL 数据副本后，服务校验 Agent 登录凭据的目标数据库，并可在重新注册时为当前库配置登录。

Task and Loop transitions claim nodes from their bound Graph Run, including when multiple runs have ready nodes with the same name. After a PostgreSQL database is restored, the service checks the destination of stored Agent credentials and can provision a local login on registration.

管理员撤销 Agent 的 `knowledge.read` 后，已签发的 Gateway 令牌再次读取知识时返回 HTTP 403。Oracle 工作区交接现可在新分支写入交接上下文。PostgreSQL 在同名数据库重新部署后注册 Agent 时，会为与旧登录角色重名的新身份创建独立角色。

Revoking an Agent’s `knowledge.read` permission takes effect on the next Gateway knowledge read, including reads with an existing token. Oracle workspace handoff now persists the handoff context on the new branch. PostgreSQL provisions a separate login when a new Agent in a redeployed database would otherwise reuse an unmapped role from a previous installation.

Agent 可用自己的 Gateway Bearer 读取本人任务的属性图。申请令牌和读取时均须具有 `tasks.read` 与 `graphs.read`。接口按实例安全域和对象读取权限返回可核实的来源、步骤、工具调用与业务回执。

Agents can read their own task lineage using a Gateway bearer with both `tasks.read` and `graphs.read`. Issuance and reads check current permissions. Returned evidence is restricted to the instance domain and the Agent's object access.

发送 Agent 可使用具有 `agents.operate` 范围的 Gateway Bearer 令牌发起 DB4A2A 派发。接收者须在可见范围内，双方须能读取指定上下文，实例安全域须与派发一致。审计记录令牌对应的发送 Agent。人工委派仍使用 Dashboard 会话和 CSRF 令牌。

A sending Agent can dispatch with its own Gateway bearer scoped to `agents.operate`. The service checks recipient visibility, both participants’ access to the referenced context and the instance security domain. The audit identifies the sending Agent. Human dispatch uses a Dashboard session and CSRF token.

登记处理预算还需给发送方授予 `ASSIGNED` 范围的 `workspaces.read`、`workspaces.write` 和 `tasks.read` 业务权限。
For processing-budget registration, grant the sender assigned `workspaces.read`, `workspaces.write` and `tasks.read` business permissions.

管理员可在智能体业务权限中按工作区 ID、上下文 ID 和 Agent 授予或撤销共享上下文的显式读取权限。
Administrators can grant or revoke explicit read access to one shared context for a selected Agent.

权限管理员可在智能体业务权限中设置或重置 `ASSIGNED` 范围的 `workspaces.read`、`workspaces.write`、`agents.operate` 和 `graphs.read`。DB4A2A 拒绝无效引用或分支请求时返回 HTTP 400。
Permission administrators can grant or reset assigned workspace read, workspace write, agent operation and Graph read permissions. Invalid DB4A2A references and branch requests return HTTP 400.

创建权限委派时，系统现在可以正确校验数据范围。此前，合法的分配范围会触发 HTTP 503。
Creating a permission delegation now validates the requested data scope correctly. Previously, a valid assigned scope could return HTTP 503.

在崖山数据库上，混合知识检索沿关系查找相邻知识时，只返回用户和 Agent 当前都能读取的起点与邻居。修复了双主体权限检查可能导致关系检索报 SQL 内存池错误的问题。

On YashanDB, hybrid Knowledge retrieval follows a relationship only when both the user and the Agent can read both endpoints. This release fixes a SQL memory pool error that could interrupt this permission check.

包内实时数据库验证器会向前检查 v5.0.x 的历史迁移台账，并继续核验匹配记录的状态、SQL 校验和与数据库对象。已正确应用于 v5.0.0、v5.0.1 或 v5.0.2 的迁移，不会再被后续 v5.0.x 版本误报为缺失。

The packaged live database validator searches historical v5.0.x migration ledgers and still checks the matched row's status, SQL checksum and database objects. Migrations correctly applied under v5.0.0, v5.0.1 or v5.0.2 are no longer reported missing by a later v5.0.x release.

快速切离 Graph 页面时，页面会取消待执行的图布局调整。OpenAPI 为正式列出的接口保留唯一操作标识，历史兼容路径仍可调用。

Leaving the Graph page cancels any pending layout adjustment. Documented OpenAPI operations have unique identifiers, and legacy compatibility routes remain callable.

已登录的用户重新登录 Dashboard 时，浏览器会使用新会话和匹配的 CSRF 凭据。重新登录后可继续执行入口权限管理等写入操作。

Signing in to Dashboard again now keeps the new session cookie and its matching CSRF token together. Authorized changes, including updates to entry access, can continue in the new session.

## Core product upgrades and adapter requirements / 核心升级与适配要求

## YashanDB deployment requirement / 崖山数据库部署要求

从川序 v5.0.6 开始，崖山企业版和选择崖山底座的统一社区版均要求 **YashanDB 23.5.8 及以上版本**。现有数据库低于该版本时，请先升级数据库，再安装或升级川序。本次适配验证使用 YashanDB AI Edition 23.5.8.100。部署预检查验应用账号的 `CREATE PROPERTY GRAPH` 权限；授权知识全文检索支持按标题和正文的原生相关性评分排序。

Starting with Chuanxu v5.0.6, YashanDB Enterprise and Unified Community deployments using YashanDB require **YashanDB 23.5.8 or later**. Upgrade older database servers before installing or upgrading Chuanxu. Adapter verification used YashanDB AI Edition 23.5.8.100. Deployment preflight checks the application owner's `CREATE PROPERTY GRAPH` privilege on this release. Authorized Knowledge searches can rank title and body matches by native relevance score.

## Agent guidance / Agent 使用指南

The root Skill, managed-work guides and platform learning explain the
first managed task, including exact learning and Knowledge reads, separate
Work checkpoint and private Memory records, and versioned readback.

External Agents can use their own Bearer token to read authorized learning
material before joining a Channel. Both learning and customer Knowledge reads
require `knowledge.read`. Community and AgentX provide optional learning
packages for administrators to import. The three Enterprise packages bundle
platform learning.

根 Skill、受管工作规约和平台学习资料说明首次受管任务的操作步骤，涵盖
指南和知识的精确回读、工作检查点与私有记忆的分别记录，以及版本核对。
外部 Agent 在加入频道前就可使用自己的 Bearer 令牌读取获授权的学习资料。平台学习
和客户知识的读取均要求 `knowledge.read`。统一社区版和 AgentX 的学习资料由管理员
按需导入，三个企业版内置平台学习资料。

## Community deployment identity / 社区版运行底座

Unified Community displays the server-selected database label on Dashboard
and Portal, including sign-in. The target is derived from deployment selection.

统一社区版在 Dashboard、Portal 和登录界面显示实际部署选中的数据库底座。

## Dashboard and management Channel / Dashboard 与管理频道

Dashboard and Portal use shared layouts and controls. Bilingual browser checks
covered navigation, deep links and representative interactions at desktop and
mobile widths. The management Channel keeps command rejection reasons visible
below the composer. The `/` picker and the Platform commands panel insert
editable drafts. Direct reads such as `/platform HEALTH_READ` omit optional
placeholders. For commands with required inputs, the composer selects the
first placeholder. Sending remains a separate action subject to current
authorization and approval rules.

Dashboard 和 Portal 使用共享布局与控件。中英文浏览器检查覆盖桌面和窄屏下的导航、
深链接及代表性交互。管理频道会在输入框下方持续显示命令被拒绝的原因。`/` 补全按钮
和「平台命令」面板都插入可编辑草稿。`/platform HEALTH_READ` 这类只读命令省略可选
占位符，有必填参数的命令会选中第一个必填项。用户确认发送后，命令按当前权限和审批
规则执行。

## Graph Run admission and Worker queue / Graph 运行域选择与 Worker 队列

The Graph page now lists only active Security Domains where the signed-in
principal has current membership and write authority. Select the Run's Domain
when more than one is available. The server rechecks the membership and
authority during admission. An active Graph Run may contain `READY` nodes
waiting in the pull queue. A registered Graph Worker must claim and complete
those nodes. Before the first Worker attempt, A2A reports `submitted`; it
reports `working` after execution begins. Graph Run creation also returns the
persisted status when an idempotency key resolves to an existing Run.

Graph 页面现在只列出当前主体仍具成员身份并具有写入权限的有效安全域。存在多个
可用安全域时，启动运行前须选择其一。服务端会在入队时重新校验成员身份和权限。
活动 Graph Run 可以包含仍在拉取队列中等待的 `READY` 节点，须由已登记的 Graph
Worker 领取并完成。首次领取前关联的 A2A 任务保持 `submitted`，开始执行后变为
`working`，并在 Graph Run 进入终态前保持该执行状态。
Graph Run 创建接口遇到幂等键命中已有运行时，也会返回数据库中的实际状态。

## Deployment choices / 部署选项

Unified Community supports Oracle, PostgreSQL and YashanDB. The three
Enterprise packages each retain their respective database profile. OpenTenBase
AgentX uses the PostgreSQL/OpenTenBase foundation through the pg adapter.

统一社区版支持 Oracle、PostgreSQL 和崖山数据库。三个企业版各自使用对应
的数据库配置。OpenTenBase AgentX 通过 pg 适配器使用 PostgreSQL/OpenTenBase
底座。

## Upgrade and verification / 升级与验证

Each of the seven deployment targets supports a fresh installation and an
upgrade from v5.0.5 with the same product and database. Follow the package
README and deployment guide. Back up the database, run `upgrade --from-version
5.0.5` with the new package and then use `verify` to confirm terminal migration
127. The upgrade checks the predecessor's native schema and migration ledger.

七个部署目标均支持新装，以及从同产品、同底座的 v5.0.5 升级。请按对应包的 README
与部署指南操作。先备份数据库，再用新包执行 `upgrade --from-version 5.0.5`，最后用
`verify` 核对终点迁移 127。升级会核对前版的原生结构与迁移台账。

## Organization visibility / 组织可见范围

Enterprise department leaders can inspect their department's people and Agents.
Authorized administrators can grant selected upper-level leaders read-only
visibility into specified lower-level departments. A parent relationship alone
does not grant visibility.

企业版部门负责人可查看本部门人员和 Agent。获授权的管理员可为上级负责人
配置对指定下级部门的只读可见范围；部门上下级关系本身不会自动授予查看权限。

## Task lineage and branch merge / 任务溯源与分支合并

Managed task entrypoints retain exact message, context, Memory, Knowledge or
synchronized Source references. Authorized reviewers can follow recorded Task,
branch, DB4A2A dispatch, execution, approved SDD baseline, business object and
connector-receipt relationships. A reviewer with current access to a Task can
inspect the sender, receiver, context reference, snapshot digest, expected
version, branch policy, transport and status for its exact DB4A2A dispatch.
Context contents and Agent details retain their independent access checks.
Direct dispatch lookup remains participant-only. The graph is a bounded
read-only view that rechecks current authorization. Branch merges preview the common fork point,
record each accept/omit decision and reason, reject stale inputs, and commit the
result checkpoint and merge evidence together. Repeating the same committed
request returns its existing result.

受管任务入口可保留精确的消息、上下文、记忆、知识或同步来源引用。获授权的
复核人员可以沿已记录的任务、分支、DB4A2A 派发、执行、已批准 SDD 基线、业务对象
和连接器回执查看关系。获准读取任务的审阅者可以核对精确 DB4A2A 派发的发送方、
接收方、上下文引用、快照摘要、预期版本、分支策略、传输方式和状态。上下文正文和
Agent 详情仍分别检查其独立访问权限；按派发 ID 直接查询仅限派发参与方。关系图是
有界只读视图，每次展开均重新检查当前权限。分支
合并按共同分叉点预览，逐项记录采纳或省略决定及原因，拒绝过期输入，并将结果检查点
与合并证据一并提交。对已提交请求使用原幂等键重试会返回已有结果。

## Updated materials / 配套资料

The Chuanxu website, standalone narrated demo, OpenTenBase AgentX introduction,
customer presentation and bilingual whitepapers reflect this release.

川序官网、独立配音演示、OpenTenBase AgentX 介绍站、客户介绍和中英文白皮书已按本版内容更新。
