# M2-R1 gated upgrade — prepared, NOT EXECUTED

Target: root@8.138.5.87:22, ED25519 `SHA256:qT+bLn055ajtGhQcpqTVbcEI4jlvMqMB4VmpPkWx/sw`.

Only `/opt/lensflow-staging-v3/docker-compose.yml`, existing project `lensflow_s1_de6826c95049bd23`, existing PG/API/proxy and its three existing volumes. Fresh approval is required. Historical S1/H authorizations are not used. No other site, MySQL, mail, daemon, DNS, CDN, certificate or security-group changes.

## Current release

Use `release.json` for exact source SHA, tag, Desktop Image ID, OCI config digest, rootfs diff IDs, archive SHA/bytes and override SHA. The Docker26 imported image may use the config digest as Image ID; do not compare it only with the Desktop manifest ID. Check the source label and rootfs mapping as well. This package contains only a new API image; PG/Nginx images and dependencies are unchanged.

`compose.m2-r1.override.json` preserves existing DB credentials, JWT key, networks, volumes, ports and limits. It explicitly selects `APP_ENV=staging`'s `auth-m2-r1` profile, source identity and one worker. SMS/WeChat and Mock are disabled, password compatibility remains existing-admin-only, public password registration and old synthetic login are disabled. Do not enable a provider during this upgrade.

## A. Mandatory read-only gate before any release write

Execute the sealed `remote_precheck.py` through a newly approved, pinned, single SSH session. It only reads project metadata, hashes the Compose file without printing its contents and runs one PostgreSQL READ ONLY transaction. It does not read `.env`, Config.Env, passwords, container logs or customer rows. It must find:

- The expected Engine and exactly the current project db/api/proxy, healthy and without OOM/restarts.
- Current API frozen old identity, PG16, old revision `d0f2a4b6c878`.
- At least one active administrator with a password hash; user approved no ordinary password-login allowlist.
- The expected namespace database.

If any identity/ownership/config differs, stop and amend the change request; do not repair unknown resources automatically. Also record selected current mounts, bound `127.0.0.1:47115`, existing API limits, free disk/RAM and nginx/MySQL/mail/SSH unit states before approval of writes. Do not output full `docker inspect` or resolved Compose config. Free disk must cover the new archive plus backup and restored DB copy, with at least 2GiB reserve. This check is not a long-term capacity claim.

## B. Precise write scope to approve

After A passes, approve a bounded window for: upload to a NEW root-owned directory `/opt/lensflow-staging-v3/releases/m2-r1-<source-prefix>`; import ONLY the API archive; private pre-upgrade pg_dump; create ONE temporary recovery-verification DB; restore and compare metadata there; migrate the existing application database d0→e1; replace ONLY api using the original Compose project and existing volumes; bounded health/auth checks. Preserve old image, all volumes and backups. Stop on any failure. No prune, down -v, volume deletion, production business fixtures, real SMS or real WeChat calls.

The exact approved source/image/override and current Compose SHA must be copied from the sealed release and A receipt. Confirm any source changed after building has NOT been substituted.

## C. Private backup and actual restore gate

Commands below are for an operator AFTER approval. Use `umask 077`; paths must be under the approved release/backup directory. Never print/source the contents of `.env` into evidence.

```sh
cd /opt/lensflow-staging-v3
umask 077
NS=lensflow_s1_de6826c95049bd23
DB=${NS}_app
PGADMIN=${NS}_admin
DBID=$(docker compose --project-name "$NS" --env-file .env -f docker-compose.yml ps -q db)
# Verify DBID against the approved precheck before running the next commands.
docker exec "$DBID" pg_dump -U "$PGADMIN" -d "$DB" --format=custom --no-owner --no-acl > "$APPROVED_BACKUP_FILE"
test -s "$APPROVED_BACKUP_FILE"
sha256sum "$APPROVED_BACKUP_FILE"
docker exec -i "$DBID" pg_restore --list < "$APPROVED_BACKUP_FILE" > "$APPROVED_BACKUP_LIST_FILE"
```

Do not put the backup/list into the public release archive. The list may contain private schema metadata. A real restore must precede migration: create the approved uniquely named recovery DB, owned by the existing PG admin, restore with `--no-owner --no-acl --exit-on-error`, verify old revision and table/row counts plus key constraints, then close it. Use recovery verification only; do not use any real customers as functional test fixtures. Dropping that temporary DB requires inclusion in the same precise approval; otherwise retain it privately and record its name. Never restore over the live DB to perform a test.

This procedure was rehearsed on a fresh, independent PostgreSQL16.15 cluster using synthetic users and identities, including a successful custom-format dump/restore. Actual ECS backup and restore remain unverified until this approved step.

## D. Controlled migration and API replacement

1. Record selected original service/container states and mount/volume identities, original API image reference and immutable current Compose hash. Keep the same JWT key; no implicit password, role, User ID or identity changes.
2. Verify uploaded archive SHA; load it once. Inspect ONLY selected ID/source/platform/rootfs fields. Reject unexpected mapping. Do not pull/tag over the old image.
3. Stop only the existing api for migration, retaining db/proxy/volumes. If current traffic/business writes cannot be safely paused, stop and reschedule.
4. Using the new API image in a one-off container with the existing API's DB/network/environment, run source verification, then `alembic current`. Require exactly d0. Use `PGOPTIONS='-c lock_timeout=5000 -c statement_timeout=30000'` and the normal non-superuser app database role.
5. Run `python -m alembic upgrade e1a3b5c7d989` in that one-off container. **Do not use the old `scripts.staging_v2.runtime migrate`; it only supports new empty databases.** Require e1, revocation PK/index, unchanged user/identity counts and constraints. Existing DB remains the original one.
6. Start only api with the original file plus the sealed override:

```sh
docker compose --project-name "$NS" --env-file .env \
  -f docker-compose.yml -f "$APPROVED_RELEASE_DIR/compose.m2-r1.override.json" \
  up -d --no-deps --no-build --pull never api
```

7. Check `/health`, `/ready`, source identity, role restrictions and anonymous 401 on loopback then HTTPS. Operator enters an existing administrator password privately for one login→me→logout→old-token-401 check; do not log token/password. Logout only that new test session, not other administrator sessions. No public registration, paid provider or business fixture writes.
8. Check protected units, same volumes/port/project, API OOM/restarts and bounded resource observation. A failed check stops progression and retains evidence/backup; no other service repair is authorized.

## E. JWT-aware rollback

- Before new traffic/writes, a verified pre-upgrade backup plus old image can be restored under an explicit recovery approval, preserving the old DB identity and volumes. Do not automatically overwrite data.
- After new sessions or revocations/business writes exist, do NOT roll back to the old binary that ignores revocations and do NOT restore the old snapshot over new data. Keep schema e1; first disable Auth providers through the reviewed closed profile, retain existing-admin compatibility, and use a forward fix. If needed, stop only api while retaining all data.
- `alembic downgrade d0f2a4b6c878` intentionally refuses while unexpired revocations exist. Do not delete/backdate revocations to pass it. Reverting to the old verifier requires waiting for relevant JWT expiry or an independently approved global signing-key rotation/session invalidation strategy. No key rotation is included in this upgrade.
- Ordinary old JWTs without jti/iat are compatible with M2 and can be revoked. Old temporary synthetic claims expire/revoke under their original policy; the new profile disables synthetic login.

## F. Provider enablement is a separate approval

Real SMS remains false and Mock is forbidden on public Staging. Later SMS pilot needs reviewed Aliyun credentials/sign/templates, stable OTP pepper, source-bound profile approval flag and caps: global day≤20/minute≤5, phone day≤5, IP hour≤10. The approved five-minute template cannot use TTL>300. Never auto-retry paid sends.

WeChat public AppID supplied by user: `wx17b8a71f38932e97`; client config is updated. AppSecret must be supplied only through private server configuration, stable WeChat pepper must be protected, and request-domain/phone capability must be confirmed. Enabling exchange requires its own approval flag and bounded caps. AppID alone does not verify eligibility. Never enable debug OTP endpoints or put secrets in client code.
