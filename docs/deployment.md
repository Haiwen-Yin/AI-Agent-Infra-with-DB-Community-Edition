# Deployment guide v5.1.6

> Installed product: **Chuanxu Community Edition**; supported backends: **oracle, pg, yashandb**; edition: **Community**; license: **Apache-2.0**. Other backends and Enterprise-only capabilities discussed below describe differences; they do not extend this package's scope.

[简体中文](deployment_zh.md)

## Site HTTPS

New installations and upgrades default to HTTPS. Before first start set `CX_SITE_HOST` to the DNS name or IPv4 address users visit. A wildcard bind address such as `0.0.0.0` cannot identify a site. The configured port is retained. Replace the example hostname and port below.

- Automatic mode issues a certificate on first start and reuses it. Run `./start_web_server.sh tls status` to view the address, expiry and SHA-256 fingerprint. Verify the fingerprint through a trusted independent channel before trusting the public certificate in browsers and Agent environments. Use the same address, port and verified fingerprint in Desktop. Only the service account should read the private key.
- For an existing certificate run `./start_web_server.sh tls init managed agent.example.org --port 8000 --cert /secure/chain.pem --key /secure/key.pem` before first start. The certificate must be valid with an exact site SAN.
- For an existing HTTPS proxy run `./start_web_server.sh tls init proxy agent.example.org --port 443`. Restrict the backend to local loopback. Check the public proxy address and certificate. Independently verify any observed proxy fingerprint.
- Valid settings persist. To replace a certificate explicitly use `tls rotate` in place of `tls init`, restart and verify again. Fix expired certificates, naming errors and unreadable keys before proceeding. Never disable verification.
- For direct TLS check `curl --cacert /secure/trust.pem https://agent.example.org:8000/api/ready` with the issuing CA or verified self-signed certificate. Persist `.runtime/site-tls` beside the configuration or the selected `CX_SITE_TLS_DIR` across service and container restarts.

### systemd services

After installation and database verification, adapt the directory, service user and hostname below. Complete the configuration wizard before first start. The service reads the database type from the verified site configuration. Use a directory where the host policy permits service execution. Grant the service account read access to configuration and write access to its private runtime directory. Manage the process with systemctl. Foreground mode does not create a background PID file.

```ini
[Service]
Type=simple
User=chuanxu
WorkingDirectory=/opt/chuanxu
Environment=CX_CONFIG_PATH=/opt/chuanxu/config.json
Environment=CX_SITE_HOST=agent.example.org
ExecStart=/opt/chuanxu/start_web_server.sh serve
Restart=on-failure
```

## Product and database selection

The v5 delivery model has five packages with seven database acceptance targets. Unified
Chuanxu Community selects Oracle, PostgreSQL or YashanDB in one package.
OpenTenBase AgentX supports PostgreSQL only. The three Enterprise packages each
support their named backend. This package supports **oracle, pg, yashandb** and is
licensed under **Apache-2.0**. Enterprise-only modules and SQL are physically
excluded from Community packages.

Tasks, Steps, Memory, Knowledge, property graphs, identities, grants and audit
remain database entities. Changing the backend is not an online switch and does
not copy application data. Prepare a separate target and restart the process.

## Prepare the environment

Use Python 3.14+ and supported Linux with glibc 2.34+. Control-plane compatibility
does not prove that the host can isolate local Agents; see
[platform compatibility](linux-platform-compatibility.md) and
[runtime isolation](runtime-isolation.md).

Keep the complete package, including offline dependencies in `vendor/`.
YashanDB requires the matching bundled native client. Database versions and
bounded owner privileges are described in [minimum privileges](minimum-privileges.md).
Oracle and YashanDB use dedicated PDBs; PostgreSQL uses a dedicated database and
non-superuser Schema Owner. Do not put host root or database SYS credentials in
the platform's runtime configuration.

## Configure and install

1. Extract into a trusted directory and work from the package root. Copy
   `config.example.json` to `config.json`. For the unified package, instead
   select `config.oracle.example.json`, `config.pg.example.json` or
   `config.yashandb.example.json`.
2. Set configuration permissions to `0600`. Enter explicit `database.type`,
   connection details, `security.secret_key`, model/Embedding settings and the
   server listener. PostgreSQL uses `host/port/dbname`; Oracle and YashanDB
   use `dsn`.
3. For an external private configuration, first run
   `export CX_CONFIG_PATH=/absolute/path/config.json`; otherwise retain the
   package-root `config.json`. The installer and launcher read this environment
   variable. The deployment CLI does not use it as the default for `--config`,
   so pass `--config "$CX_CONFIG_PATH"` explicitly when selecting an external file.
   Set the same exported path again in a new shell or service manager; deployment
   does not persist the selection for later launcher commands.
4. Run `bash scripts/install_offline.sh --database pg` (replace `pg` with your
   backend) to create the package's `.venv`.
   `PYTHON_BIN` selects Python and `CX_VENV_DIR` selects the environment.
   To install before configuring, set `CX_DATABASE_DIALECT=pg` or another
   supported backend. Only that backend's native requirements are selected.

`CX_DATABASE_DIALECT` must agree with configuration. Missing, unsupported or
conflicting selection is rejected before driver import. The process pins its
selected backend.

### Separate backend installation paths

The unified Community archive contains three alternatives. Run only the selected
path, from its own installation directory, and edit `config.json` before database
initialization. In a single-backend archive use `config.example.json` instead;
other backend selections are rejected.

Oracle:

```bash
install -m 600 config.oracle.example.json config.json
bash scripts/install_offline.sh --database oracle
```

PostgreSQL:

```bash
install -m 600 config.pg.example.json config.json
bash scripts/install_offline.sh --database pg
```

YashanDB:

```bash
install -m 600 config.yashandb.example.json config.json
bash scripts/install_offline.sh --database yashandb
```

Each `requirements/<database>.txt` is complete: shared packages plus only that
backend's driver. The root `requirements.txt` in the unified archive contains
shared packages only; installing it alone is not a complete deployment.
`vendor/` carries alternatives for offline use, not a request to install every
driver. The installer validates CLI, environment and configuration agreement
before changing the Python environment, and refuses a virtual environment that
already contains a different backend's driver.

Use separate installation directories for simultaneous backends. When selecting
`CX_VENV_DIR=/absolute/path/to/private-venv`, keep the same value for the offline
installer, `install_platform.sh` and `start_web_server.sh`. For a different backend,
prepare a separate environment; do not repurpose a running service's environment.

For manual Oracle/PG pip installation, first create and activate a dedicated
Python 3.14+ virtual environment. Choose exactly one command:

```bash
python -m pip install --no-index --find-links vendor -r requirements/oracle.txt
```

```bash
python -m pip install --no-index --find-links vendor -r requirements/pg.txt
```

These profile paths apply to the unified archive; single-backend archives use
their complete root `requirements.txt`. YashanDB's `yaspy` is a bundled native
extension, not a pip distribution: use `install_offline.sh --database yashandb`
to install it and the client libraries together. Do not run pip directly against
`requirements/yashandb.txt`. From a configured package, verify the selected
offline dependency set with `.venv/bin/python scripts/verify_deps.py --database pg`
(replace the interpreter and database when applicable). This verifies bundled
files; the installer separately imports the installed driver. Database readiness
still requires the initialization/verification steps below.

`server.host` controls the bind address and `server.port` the port. External
access also requires appropriate routing and firewall rules. With a reverse
proxy, configure HTTPS, trusted forwarding and `CX_PUBLIC_BASE_URL`. Do not
use an unverified forwarded address as a model gateway endpoint.

## Initialize a prepared empty target

A database administrator first prepares the dedicated empty PDB/database,
tablespaces, extensions and bounded owner privileges according to the selected
`0_*_database_prerequisites.sql`. Deployment privileges are different from
ordinary Agent privileges. Business Agents cannot fall back to owner credentials.

For an Oracle or YashanDB target, the DBA also reviews and separately runs
the native-identity prerequisite in that exact application PDB:

| Backend | Additional administrator script |
|---|---|
| Oracle | `0_oracle_v5_0_1_native_identity_prerequisites.sql` |
| YashanDB | `0_yashandb_v5_0_1_native_identity_prerequisites.sql` |

These files are under `scripts/deploy/` in single-backend packages and
`scripts/deploy/<database>/` in unified Community. Set `TARGET_PDB` and
`SCHEMA_OWNER` to the exact target; connect as SYS in that PDB, not the CDB root
or a different PDB. The read-only `SYS.CX_AGENT_ACCOUNT_STATUS` view exposes only
`USERNAME, ACCOUNT_STATUS`, with SELECT for that Owner only. It does not grant
access to the full source dictionary or grant management authority to Agents.
The application never creates the view or repairs its grants automatically.
Missing, inaccessible or incompatible prerequisites block the read-only
`NATIVE_IDENTITY_STATUS_VIEW` preflight check.
See [native identity operations](native-identity.md) for verification and limits.

A single-backend package has one `scripts/deploy/baseline_v*.json`; the unified
package has one per backend under `scripts/deploy/<database>/`. v5.0.0 ends at
`102_v5_0_0_network_access.sql`. v5.0.1 extends that checksum-bound chain with
`103_v5_0_1_memory_quality.sql`, `104_v5_0_1_context_assets.sql` and
`105_v5_0_1_answer_quality.sql`; each has a backend-specific schema manifest.
Use the baseline generated for the exact package version. Historical filenames
and applied checksums are not renamed.

The v5.0.2 baseline adds `106_v5_0_2_model_capacity.sql`,
`107_v5_0_2_processing_recovery.sql`,
`108_v5_0_2_governed_model_turns.sql` and
`109_v5_0_2_observed_answer_reviews.sql`, with a schema manifest for each
migration on each backend. Migration 108 retains structured/governed model
turns; 109 adds immutable Human reviews of imported observed answers. The
PostgreSQL also adds migration110 to reconcile the historical overlapping
organization-approval entity constraints. Its terminal is110 and postflight
verifies103–110. Oracle and YashanDB retain terminal109 and verify103–109.
The PostgreSQL successor preserves the four supported entity types, rejection
of unsupported types, approval status and ordinary decision authority; unknown
constraint definitions stop deployment. Historical SQL and checksums remain
unchanged. The declared
v5.0.1 transition verifies the actual predecessor
103–105 structures, APPLIED state and exact checksums before applying the new
chain. New runtime tables retain independent business-Agent SQL denials and
native immutable history. Do not serve the new runtime on a partial chain.
See [model capacity](model-endpoint-capacity.md),
[processing recovery](processing-recovery.md) and
[governed model workflows](model-workflows.md). Installing these contracts does
not enable a model, tool, framework or new capability by default.

Migration 109 stores typed original observations and Human decisions; importing
an observation makes no model request and creates no native answer-quality run.
Its Dashboard routes require an actual authenticated Human Session, current
`platform.manage` and current Domain, Agent/Profile and source authority; POST
requests require CSRF. A reviewer must differ from both the registering actor
and the original responsible actor. Immutable facts and required audit commit
together. Current-authority reads/exports and independently verified original
capture evidence remain separate requirements; a recorded review does not
establish final release acceptance. See [observed-answer review APIs](api-reference.md#observed-answer-human-reviews).

For v5.0.1, postflight verifies the actual time/note/retrospective, context/asset/
source and answer-quality objects as well as their APPLIED entries and script
digests. A terminal 105 ledger row cannot substitute for missing 103 or 104
structures. These services must not start against an earlier schema. Existing
data, independent Agent SQL denials and the prior Task/Step/continuity chain
remain part of verification; a successful fresh installation does not prove an
existing-database transition.

In v5.1.0 the deployment chain ends at migration 130 on PostgreSQL and 128 on
Oracle and YashanDB. PostgreSQL 128 restores read-only access to the authorized
context view and protects the internal grant table. v5.0.3 introduced the backend-selected 111–118 tail; v5.0.4
added 119 and PostgreSQL's 120 prerequisite, executed before 119. PostgreSQL
121 restores ACTIVE Agents' native reads of their own context without
shared-context or write grants. Migration 122 adds configured department
visibility and 123 adds context-merge and task-lineage records. Fresh
initialization and upgrades from v5.1.5 must verify
the complete chain, actual objects, APPLIED digests and native denial checks.
See [migration](migration.md) for the exact order.

Store the initial administrator password in a private, current-user-owned
regular file with mode `0600`, then run:

```bash
export CX_CONFIG_PATH=/absolute/path/config.json
bash scripts/install_platform.sh initialize \
  --database pg --edition community --version 5.1.6 \
  --config "$CX_CONFIG_PATH" \
  --admin-password-file /absolute/path/admin.password
```

Replace the backend and edition to match this package. Interactive initialization
can instead prompt for the password; it must meet the existing 12-character
policy. There is no universal default administrator password.

Initialization proves the target is empty, executes its manifest and migrations,
creates the Human administrator and native management identities, publishes
current product facts, checks readiness and retires the temporary deployment
identity. An LLM or external Agent is not required for schema initialization.

## Upgrade, resume and verify

An existing database must not be initialized as empty. Confirm database-side
backup/recovery responsibility before `upgrade --confirm-database-backup`.
Inspect journals and select the original `--run-id` for `resume` after an
interrupted, classified deployment. Unknown partial schemas require investigation.
Do not edit applied SQL or delete the migration ledger. See [migration](migration.md).

Private journals and keys are in `.runtime/deployment/`. Preserve configuration,
encryption keys and recovery journals before replacing a program directory.
They must not enter public archives.

```bash
export CX_CONFIG_PATH=/absolute/path/config.json
bash scripts/install_platform.sh verify \
  --database pg --edition community --version 5.1.6 \
  --config "$CX_CONFIG_PATH"
export CX_SITE_HOST=agent.example.org
./start_web_server.sh start
./start_web_server.sh status
```

Dashboard is at `/app/` and Portal at `/portal`. `/api/health` reports process
identity and version; `/api/ready` checks database/control-plane readiness.
Neither alone proves release acceptance. The launcher defaults to the package's
`.runtime/web.pid`, so separate installations have separate PID files.

## Configure governance, registration and models

`CX_RUNTIME_PROFILE` defaults to `production`; it does not change database
governance records. Platform, Graph and model capability matrices remain
authoritative. Missing records or an unavailable database do not mean enabled.
Environment variables cannot expand a license or identity's authority.

Human self-registration and external Agent enrollment have independent controls.
Portal uses local managed Agents. Channel Agents require membership, activation,
a valid runtime target and data/model grants. Policy-permitted answers without
Knowledge matches use the model and show a separate source label.

Save model endpoint, model ID and any private key, then run health and individual
capability probes. Structured output, tools, images and cancellation depend on
the actual provider. MCP, A2A, framework execution, telemetry and diagnostics
retain their specific capability, authorization and isolation gates. See
[Agent extensions](agent-extensions.md) and [operations](operations.md).

The additional workflows are documented in [memory and working notes](memory-working-notes.md),
[Agent assets and source synchronization](agent-context-assets.md) and
[final-answer evaluation](answer-quality.md). Source synchronization and model
retrospectives are explicit jobs; neither deployment nor a page visit enables
automatic publication, schedules or new controlled-capability defaults.

Stop with `./start_web_server.sh stop`, or use `restart`. Preserve Task and
Worker lease records for recovery rather than deleting state to clear errors.
