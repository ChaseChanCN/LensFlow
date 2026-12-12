# Cloud Release: private backup and restore-copy schema rehearsal

Current user Cloud Release Phase B authorization, independently frozen from all
earlier connections. Fixed pinned root@8.138.5.87, current Engine/Project/service
IDs and original systemd/listener baseline. One SSH/password authentication,
client900s/remote600s, no reconnect. This is not live migration or release approval.

Require the already built image61dc2d95d0d3c682855bcc19687ee061065153d19088186cd0fff1231fc2e2d0
and Source0727129dfe1b0f6d3e44506bc23aa4ccf4aec56b0c7af0b9065ff15fdd493d93.
Under its existing0700 release directory create only one new0700 private-backup
subdirectory and one newly random `lf_cr_restore_<16hex>` database. Source and
restore names must differ, with exact role/comment/locale checks. No drop/downgrade.

Briefly stop only the existing LensFlow API container for consistent read-only
hash/count/schema snapshots and custom PG16 pg_dump. Native dump writes a root0600
file, SHA/size/PGDMP verified; source must remain unchanged across snapshots. Start
the same original API immediately after backup, including on failure, with bounded
health checks. Never recreate it or change its image/config/network/ports.

Restore only to the newly owned database, single transaction, no-owner/no-acl;
compare old schema/all row hashes, including JWT revocations. Migrate only that
copy using the frozen new image, no public port/media volume/provider access,
isolated existing network, memory384MiB/CPU0.5/PIDs64. Check f3 backfill, all FK/
unique/check/index invariants and rolled-back synthetic constraint probes; no
synthetic row may persist and no sequence change may remain.

Read only the six DB connection variables from the confirmed own API process into
remote private memory. Never export those values, read other Env, provider keys,
logs, photos or customer-row bodies. A temporary root0600 migrator env file may
exist under the0700 backup directory and is removed after use; credentials are
not passed in argv, written locally, or included in evidence. Only hashes/counts/
schema/locale/timing/probe SQLSTATE and fixed error codes may be returned.

Retain backup and restore DB on success or failure. Original services/listeners
and old API health must match afterward. Stop only exact own one-off migration
container on timeout; no global cleanup or unknown resource deletion. Final
result is `SCHEMA_RESTORE_VERIFIED_ADMIN_ACCESS_NOT_VERIFIED`, release_ready=false.
No source-DB migration, role/password change, SMS/WeChat/SMTP call, API replacement,
front-end publish, proxy reload, CDN/DNS or other-project/host-service change.

For an explicitly frozen `resumeExistingCopy=true` plan only: reuse the exact
previously created f2 restore DB/owner marker and retained private dump SHA/size;
do not create another DB, overwrite a DB, restore again or dump again. Briefly
quiesce the same old API, recompare current source and copy rows/schema twice,
then resume original API before migrating only that copy. Refuse changed source
rows, unknown copy revision/ownership or backup bytes. The sole observed index
syntax variation is the existing literal-only ARRAY varchar-to-text cast
distribution also used for constraints; names, columns, predicates, literals,
unique/valid/ready flags and every other difference remain exact checks.
