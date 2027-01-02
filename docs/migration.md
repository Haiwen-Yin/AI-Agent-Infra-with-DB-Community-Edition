# Migration guide v5.1.6

> Installed product: **Chuanxu Community Edition**; supported backends: **oracle, pg, yashandb**; edition: **Community**; license: **Apache-2.0**. Other backends and Enterprise-only capabilities discussed below describe differences; they do not extend this package's scope.

[简体中文](migration_zh.md)

## Current contract

Verify the archive digest and signature against the existing trusted policy. Stop if verification fails.

Upgrade from v5.1.5 to v5.1.6 using the matching edition. Back up the database, private configuration and historical keys separately. Verify the migration ledger through 134 on PostgreSQL or 132 on Oracle and YashanDB. This application upgrade adds no SQL steps. Verify the inherited checksums and terminal entry. Its original version can be 5.1.5 on a fresh predecessor or 5.1.4 on an upgraded site. Preserve the original entry. Verify steps 132–134 on PostgreSQL and 130–132 on Oracle and YashanDB. Do not repeat the prior Oracle Enterprise repair 128a. Test recovery with the original keys before retiring them.

Preserve `.runtime/site-tls` beside the configuration, the site certificate and its private key. For an HTTP predecessor, plan the HTTPS address using the [deployment guide](deployment.md). Update browser trust, Desktop pins, Agents and health probes. Check that the original program and backup can restore service. On certificate failure stop the cutover, restore the prior site configuration and verify it again.

With Enterprise replay writer coordination enabled, a Dashboard operator with `users.security.manage` and `model_usage.manage` can register recovery dependencies in the current policy scope. POST an integer `policy_version` and the backup file's lowercase 64-digit hexadecimal `backup_sha256` to `/api/security/crypto/replay/writer/backup-holds`. Register each affected epoch separately. Repeating a registration returns the same reference. Never send backup contents or keys.

POST only `policy_version` to `destruction-check` under the same path. The response includes a reference and blocking reasons. Active writers, registered backups and replay snapshots potentially sharing the provider and version block destruction. Offline copies remain unverified even without visible dependencies. This release appends holds and decisions. It cannot clear holds, erase keys or prevent external administrators from removing files.

The v5.1.1 upgrade verifies the v5.1.0 schema without replaying historical SQL. The terminal migrations remain 130 on PostgreSQL and 128 on Oracle and YashanDB.

Migration 126 preserves the UTC instant of new delegation deadlines across repeated local hours. Existing deadlines retain their recorded local time. Migration 127 reconnects legacy checkpoints to their active branch when their session, workspace and Agent establish ownership.

Upgrading from v5.0.8 to v5.1.0 applies migration 130 on PostgreSQL and migration 128 on Oracle and YashanDB. The migration snapshots existing templates and binds matching Agents and requests to their initial versions. Back up data and configuration before upgrading. Run verify and check historical bindings before restarting services.

PostgreSQL migration 129 in v5.0.8 removes direct runtime grants on seven platform-managed tables. Upgrades preserve business records and history. New installations include system settings and built-in templates. Examples are optional.

### Review existing PostgreSQL data separately

1. Pause writes, take a full backup and verify a restore in isolation. Check registrations, workspaces, tasks, related sessions and receipts. Names and dates alone cannot establish origin.
2. Preview the copy with the read-only queries below. Record approved IDs and original states after checking ownership, linked work and receipts. Retain ambiguous records and any with business dependencies.
3. On the copy, disable only approved test identities with a matching principal through product administration. Verify tasks, workspaces and receipts. Keep unmatched registry rows for review. Disabling an identity revokes instances and credentials. Re-enabling it cannot restore those sessions. For a full rollback, switch back to the verified backup while writes are paused and check configuration and login.

```sql
BEGIN READ ONLY;
SELECT agent_id, status FROM public.agent_registry ORDER BY agent_id;
SELECT workspace_id, current_agent_id, status FROM public.workspaces ORDER BY workspace_id;
SELECT plan_id, agent_id, status FROM public.task_plans ORDER BY plan_id, status;
ROLLBACK;
```

### Earlier migrations and upgrade order

In v5.0.7, PostgreSQL migration 128 restores read-only access to the authorized
context view and keeps its grant table internal. Oracle and YashanDB end at 127.

For v5.1.6, use the generated baseline and the explicit upgrade source
v5.1.5. On PostgreSQL, Oracle and YashanDB, migration 122
adds department leader visibility settings and 123 adds context merge and task
provenance records. Oracle and PostgreSQL append migration 124 for individual context read grants. Migration 125 reconciles checkpoint-derived branch parents. Upgrade verifies predecessor objects and applied SQL
digests before applying the missing migrations. Back up the database before
running `upgrade --from-version 5.1.5` with the new package.
Run `verify` independently after the upgrade.
[Property graph guide](property-graph-lineage.md)

This package supports **oracle, pg, yashandb**. Its generated baseline manifest and
checksums define the ordered deployment contract. v5.0.0 preserves the existing
schema and adds `102_v5_0_0_network_access.sql` for source IP policy entities.
Packaging and product identity changes do not justify modifying applied SQL.
v5.0.1 adds migrations 103–105 for memory quality, context assets and final-answer
evaluation; its generated target ends at 105. This target description does not
declare completed database or release acceptance.

v5.0.2 adds migrations 106–109; PostgreSQL also requires 110 for the historical
approval-constraint repair. v5.0.3 retains that backend-specific predecessor
chain and adds the following tail. PostgreSQL/YashanDB end at 117 and Oracle
ends at 118; verify every selected step and manifest, not just that terminal.

| Backend | v5.0.3 additions |
|---|---|
| PostgreSQL, including AgentX | 111–114, then 117 |
| Oracle | 111–114, then 117–118 |
| YashanDB | 111, 115–117 |

Migration 111 stores guided intake metadata. The native Knowledge write guards
use 112–114 on PostgreSQL/Oracle and 115 on YashanDB. YashanDB 116 adds body
search while retaining the title index. Historical 112–114 files remain in the
YashanDB package for checksum/history continuity but are not its selected tail.
Migration 117 adds nullable Task Step start/completion timestamps without a
default or historical backfill. Existing rows, grants and unknown times remain
unchanged. A missing historical time is not evidence that a step never ran.
Oracle 118 adds an explicit redundant member document key and recreates the
existing collaboration Duality View with every original JSON field. The member
primary key, rows and grants are preserved. The exact repair also handles the
matching ORA-40609 during fresh schema execution without rewriting old SQL.

v5.0.4 adds migration 119 for the bounded STATUSPAGE Source kind. PostgreSQL
also selects 120 to recognize both exact historical array-cast forms of its
Source check. The runner applies this prerequisite before unchanged 119, then
verifies both entries and the complete predecessor chain. PostgreSQL ends at
120; Oracle/YashanDB end at 119. No historical SQL/checksum or unrelated native
check is replaced. Bootstrap supports an explicit `--from-version 5.0.3`
upgrade to a packaged v5.0.4 target, with the original backup requirement.
The predecessor check accepts exact historical steps journaled by a fresh
v5.0.3 installation or retained from earlier supported upgrades. It checks the
nearest existing release record first; a failed, running or changed record
cannot fall back to an older success. Native objects and SQL checksums remain
required, and historical records are never relabelled.

v5.0.5 PostgreSQL, including Community and AgentX, appends migration 121 to
restore ACTIVE Agents' native reads of their own workspace context. It uses
the registered dedicated login and existing `current_agent_identity()`;
it grants no shared-context or write access. Fresh installations execute 121
after the complete historical chain. An explicit `--from-version 5.0.4`
upgrade verifies that chain before applying 121. Oracle and YashanDB retain
terminal 119 and use an application upgrade. Preserve the original database
backup and historical SQL/checksums; verify own reads, other-context denials,
forged-identity denials and direct-write denials alongside deployment checks.

Single-backend baselines are at `scripts/deploy/baseline_v*.json`. In the
unified Community package, each backend has exactly one baseline under
`scripts/deploy/<database>/`. Use only the selected backend's scripts, driver
and configuration. OpenTenBase AgentX can only use the PostgreSQL chain.

| Previously released version | Terminal migration |
|---|---|
| v4.4.14 | 82 |
| v4.4.15, v4.4.16, v4.5.0 | 97 |
| v4.5.1 | 100 |
| v4.5.2 | 101 |
| v5.0.0 | 102 |
| v5.0.1 | 105 |
| v5.0.2 | PostgreSQL 110; Oracle/YashanDB 109 |
| v5.0.3 | PostgreSQL/YashanDB 117; Oracle 118 |
| v5.0.4 | PostgreSQL 120; Oracle/YashanDB 119 |

These versions were normal releases. Historical migration filenames describe
when a structure was introduced, not the target version to pass to a current
installer. Withdrawn v4.4.8 and unknown partial schemas are not assumed upgrade
sources. Preserve historical evidence and investigate before proceeding.

## Prepare an existing target

Record the current product, database/PDB, owner, running nodes, configuration,
encryption key locations and applied migration checksums. Verify compatibility
with the selected product and edition. Changing databases or moving between
editions is not an automatic data migration.

The database operator owns backup and recovery. Establish and test the relevant
database-native recovery boundary before changing existing data. The client
does not claim to verify a backup. For a noninteractive upgrade, explicit
`--confirm-database-backup` acknowledges that responsibility.

Preserve the private configuration, master encryption key and
`.runtime/deployment/` journal/key files. Never put these in a public release
or support archive. Confirm prerequisites from the selected backend and
[minimum privileges](minimum-privileges.md); an ordinary Agent must not acquire
the deployment owner's credentials.

Before upgrading an Oracle or YashanDB installation, have SYS apply
the selected backend's separate `0_<database>_v5_0_1_native_identity_prerequisites.sql`
in the exact existing application PDB. It creates the narrowly projected,
read-only `SYS.CX_AGENT_ACCOUNT_STATUS` interface and grants only the exact
Owner SELECT without grant option. This administrator action is not an
application migration, is not run automatically by the installer, and does not
change historical SQL/checksums or terminal migration 105. Read-only preflight
must block a missing, inaccessible or incompatible interface; do not bypass the
check with DBA, full dictionary access or Owner credentials for Agents.
See [native identity prerequisites and revocation](native-identity.md).

## Run the journaled upgrade

Use the installed package's Python environment and work from its root:

```bash
bash scripts/install_platform.sh upgrade \
  --database pg --edition community --version 5.1.6 \
  --from-version 5.1.5 \
  --config /absolute/path/config.json \
  --confirm-database-backup
```

The installer checks actual predecessor objects and APPLIED checksums before
applying any migrations required by the selected transition. Use the matching
historical package for each earlier transition. A resumed upgrade retains the declared
predecessor in its original journal; an older undeclared journal cannot be
relabelled as a checked transition. Do not use this argument for initialization
or another version transition.

Replace the database and edition with the supported values for this package.
The installer validates the baseline, source state, ordered script digests and
object postconditions. Already applied entries are accepted only when their
checksums and required structures match. A later migration can satisfy an
earlier structure check only after its own checksum-bound entry is APPLIED.

v5.0.0 republishes current product facts through existing Knowledge entities.
Only exact, unchanged historical product seeds are archived; user edits and
unrelated Knowledge remain. Snapshot publication, public entities, retirement
and audit commit in one transaction. This is not a bulk rewrite of customer
Knowledge or a database conversion.

## Limit the affected write boundary

Drain only writers affected by a migration. Stop new claims for those jobs,
allow bounded in-flight work to finish or reach a safe point, record leases and
resume after strict postflight. Do not impose an undocumented platform-wide
write outage.

Oracle task migration 85 uses resumable copying and checks before the final
cutover. The final boundary covers Task Plan/Step writers, not unrelated
conversations or reads. Preserve its durable phases and fallback objects until
validation permits retirement. Existing task history and dependencies must be
checked, not discarded.

| Migrations | Main retained structure or boundary |
|---|---|
| 85 | Stable task/step relationships and safe status transitions |
| 86–88 | Continuity entities, bindings and typed native execution links |
| 89–93 | MCP discovery snapshots, exact tool contracts and request provenance |
| 94 | Immutable handoff-policy revisions |
| 95–96 | Worker context and original Gateway credential binding |
| 97 | Native source snapshots and source revalidation |
| 98–100 | Agent extensions, fixed-framework lock and root-filesystem digest |
| 101 | Unified A2A/DB4A2A Task Plan/Step association and fenced attempts |
| 102 | Source IP policy pointer, immutable revisions and rules; default disabled |
| 103 | Memory-time/reconciliation/restore facts, immutable working notes and explicit Task-linked retrospectives |
| 104 | Context budgets/representations, Agent asset bindings, configured source revisions and fenced sync/import checkpoints |
| 105 | Versioned answer rubrics, Task-linked runs, encrypted input/output, exact sources and independent Human reviews |
| 106–109 | Model capacity, processing recovery, governed model turns and observed-answer reviews |
| 110 (PostgreSQL) | Historical approval-constraint repair, preserving ordinary decision authority |
| 111–116 (backend-selected subset) | Guided Knowledge metadata, native shared-write boundaries and backend-specific body search |
| 117 | Observed Task Step start/completion times; historical unknowns stay NULL |
| 118 (Oracle) | Explicit child document key; preserve the complete collaboration JSON projection |
| 119 | Bounded STATUSPAGE Source kind; collection remains separate from review/promotion |
| 120 (PostgreSQL, before 119) | Exact historical Source-kind constraint repair |
| 121 (PostgreSQL) | ACTIVE Agent reads of its own context; no shared-context or write grant |

For a v5.0.1 target, verify all three added scripts and schema manifests, including
their actual tables, keys, constraints and native protection. A successful 105
ledger entry does not imply that 103/104 objects exist. Source/model jobs reuse
the existing Task continuity chain; do not introduce a second scheduler or grant
Agent SQL access to their control-plane tables. New time fields remain unknown
for historical evidence that has no reliable event time; never backfill an
invented local timestamp. See [memory evidence](memory-working-notes.md),
[Agent assets](agent-context-assets.md) and [answer quality](answer-quality.md).

PostgreSQL retains service-side stable-plan validation where the historical
status-partitioned Task Plan table has no global PLAN_ID key. This is an
explicit contract, not permission to skip verification.

## Resume and investigate failures

Inspect the returned run ID, local journal and database migration ledger before
taking action. Do not initialize an existing database, clear the ledger, edit a
checksum, skip a failed fragment or assume an interrupted statement committed.

```bash
bash scripts/install_platform.sh status \
  --database pg --edition community --version 5.1.6 \
  --config /absolute/path/config.json --run-id YOUR_RECORDED_RUN_ID
bash scripts/install_platform.sh resume \
  --database pg --edition community --version 5.1.6 \
  --config /absolute/path/config.json --run-id YOUR_RECORDED_RUN_ID
```

A resume uses the original plan and verified completed-action digests. Supply
the protected administrator password file if initialization stopped before the
administrator was committed. An already adopted administrator can be verified
without retaining plaintext. If the original plan or recovery state cannot be
verified, stop and use the database's documented recovery procedure.

## Verify and return to service

```bash
bash scripts/install_platform.sh verify \
  --database pg --edition community --version 5.1.6 \
  --config /absolute/path/config.json
```

Verify terminal migration, invalid objects, keys/constraints, native identity
denials, product identity and current capability posture. Then check health,
database readiness, login, an authorized read/write workflow, task status
transitions, cancellation/recovery and Agent enrollment where used.

Resume only the drained writers and monitor leases, attempts and errors.
Uncertain external effects require reconciliation; a restart does not authorize
a duplicate send. Retain the former program directory and database recovery
boundary for the approved rollback period.

A verified upgrade does not by itself establish customer capacity, database
cluster HA or RPO/RTO. See [recovery](recovery.md),
[continuity operations](continuity-operations.md) and [deployment](deployment.md).
