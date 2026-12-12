# Cloud Release Phase A — fresh single-connection read-only scope

This scope is independent of every historical S1/M2/Roadshow grant. It grants no
deployment, configuration change, provider call, SMS charge, migration, account
creation, token issuance, service reload, or filesystem mutation on the server.

Target: root@8.138.5.87:22. ED25519 SHA256:qT+bLn055ajtGhQcpqTVbcEI4jlvMqMB4VmpPkWx/sw.
Expected host iZ7xvc6kgcbss4vkj304raZ, Engine 12711407-d20e-43a0-817e-81d4f2a255e7,
socket /run/docker.sock, project lensflow_s1_de6826c95049bd23,
root /opt/lensflow-staging-v3. Any mismatch stops collection before deeper reads.

One new SSH connection, one password authentication, no automatic reconnect or
retry. Client wall-clock limit 180 seconds, remote 120 seconds. A fresh absolute
UTC authorization window of at most four hours must bind the frozen plan hash.
The local create-only ledger is consumed before opening the network socket,
including authentication or host-pin failure. Password comes only from a native
TTY getpass prompt and is never saved or emitted. ED25519 pin is checked before
authentication. No agent/key authentication fallback is used.

Allowed projections: fixed protected systemd properties, listening TCP endpoints,
available memory/disk; system Engine identity/version/storage/cgroup; container
IDs/names/images/status and ownership labels, own three services' explicit
resource caps, users, port bindings, mounts, networks and log caps; global network
and volume metadata/ownership (no contents); actual Compose layer path/stat/SHA
only. .env contents, container Env, logs, full inspect, cmdline, secrets and media
are forbidden. Unknown ownership, incomplete/truncated lists, wrong health,
unbounded caps or changed original-service baselines prevent admission.

Own PG16 database only: bounded BEGIN READ ONLY with statement/lock timeouts via
psql -X -q -w -At; server/database/revision/schema metadata, exact aggregate row
counts, unvalidated constraints and limited orphan counts. For the three approved
phone targets only: masked label, matching User IDs, role, active/has-password
booleans, verified identity/source, membership IDs/role/status/capabilities,
WeChat-binding boolean, own customer booking/order counts. No full phone, email,
OpenID, password hashes or business-row bodies may be emitted. Existing admin
output is limited to ID and candidate trusted-login booleans. Missing provenance
on pre-f3 schemas remains explicitly unclassified, never assumed SMS-verified.

At most five anonymous HTTP probes: loopback health, ready, auth/me and public
HTTPS root HEAD plus health, with TLS verification, no redirect following and no
tokens. Only lensflow.icu exact candidate site configs may be read in memory;
output is limited to SHA plus safe routing/static-root projections and optional
index.html SHA, never complete config or headers. Includes/other sites are not
followed. Unavailable site projection is NOT_CONFIRMED and does not authorize a
broader scan or a second connection. Before/after fixed original services and
public listeners are frozen in the local structured evidence.

All subprocess stdin is DEVNULL. Failures export sanitized reason codes, never
raw stderr. The structured evidence explicitly says remoteStateWrites=0 and
deploymentAuthorized=false. The driver preserves consumed attempts and all
partial/failed evidence. No historical grant may authorize this attempt.
