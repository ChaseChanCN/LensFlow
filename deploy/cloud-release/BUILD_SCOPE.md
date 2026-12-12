# Cloud Release: application image build only

Fresh continuation of the user's Cloud Release Phase 1.2/Phase C authorization,
not an old S1/M2/Roadshow grant. Fixed root@8.138.5.87:22 and ED25519
SHA256:qT+bLn055ajtGhQcpqTVbcEI4jlvMqMB4VmpPkWx/sw. Fixed existing Engine and
LensFlow Project. One SSH/password authentication, no automatic reconnect, client
900s, each remote command <=420s, absolute UTC window <=4h.

Require unchanged preflight host, Engine ID, three existing service/image IDs,
protected systemd properties and TCP listeners; >=2GiB memory and >=10GiB disk.
Only create one new root-owned 0700 release directory beneath the existing
LensFlow releases directory. Upload the frozen context and input SHA manifest,
verify bytes, every member path/type/size/SHA, and reject links, traversal or Env.
The one public source template `deploy/staging-v2/.env.example`, required by the
existing source manifest/runtime, is permitted at that exact reviewed path and
bound member SHA. Actual `.env` files and every other `.env*` path remain forbidden.

Build only the current application on the existing verified API dependency image
sha256:bdeee6cf60007d1becf5b04131e75430ddc055cb239a11f0498913d9e88ae583.
One new release-specific base tag and API tag; no old tag overwrite, pull or
dependency installation. Network disabled; build CPU <=1, memory <=1GiB, 300s.
Source and operator SHA labels must match. Run only a release-labeled ephemeral
network-none/read-only verifier, memory256MiB, CPU0.5, PIDs32, <=30s. Stop only that
exact name+label+image on its own timeout. No global resource cleanup.

No database access, backup/migration, API/PG/proxy replacement, service restart,
provider/OTP/WeChat call, private .env read, Env/log inspection, production file
replacement, other-project access or CDN/DNS/host configuration change. Private
build logs may remain only in the new 0700 directory. Preserve failures and
existing volumes/resources. Successful build is NOT deployment or migration.
