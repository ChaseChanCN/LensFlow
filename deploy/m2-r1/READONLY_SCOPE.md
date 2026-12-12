# M2-R1 fresh one-connection read-only release precheck

Target root@8.138.5.87:22; existing ED25519 SHA256:qT+bLn055ajtGhQcpqTVbcEI4jlvMqMB4VmpPkWx/sw. A fresh explicit approval is required; no historical grant is reused. At most one SSH connection, one native no-echo password prompt, client120 seconds, program60 seconds, authorization window at most4 hours. No automatic retry/forwarding/key change.

Program: `deploy/m2-r1/remote_precheck.py`; launcher: `scripts/m2_r1_preflight.py`. Local preparation reads only the public known_hosts entry and seals all local source/client/pin hashes; it does not connect. Grant/one-use connection ledger are separate create-only files.

Remote reads are restricted to:

- System Engine ID via the existing `/run/docker.sock`.
- Container ID/service/project/Image ID/running/health/OOM/restart metadata for only `lensflow_s1_de6826c95049bd23`; image's single public source SHA label. No Config.Env, logs or data-volume contents.
- lstat and SHA256 of `/opt/lensflow-staging-v3/docker-compose.yml`; content is not emitted, `.env` is not opened.
- Exactly one `docker exec` of PostgreSQL's native psql, no shell/password prompt/credential extraction. Fixed `BEGIN READ ONLY` transaction, five-second statement timeout: PG version, namespace database/role, Alembic revision, database size/connections and aggregate count of active administrators with a password hash. No customer rows, email, password hash values or phone numbers returned.

The program writes no files, executes no Docker load/build/start/stop/rm, makes no external HTTP/provider calls, changes no database/service/config or other project. Failed query/unknown identity remains NOT_VERIFIED or ADMISSION_BLOCKED; it is not treated as an empty engine. A result is not a deployment approval.
