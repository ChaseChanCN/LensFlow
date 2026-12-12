# One read-only owned-copy time diagnostic

Fresh pinned SSH, one authentication,120s client/60s remote, no retries. Readonly SELECT on exact retained `lf_cr_restore_f45bb9fcc767295f` through exact existing PG container/app role. Return only revision/database match booleans, candidate count, UTC timezone, numeric deltas between copied OTP timestamps and fixed nonsecret receipt UTC times, and matching proof-audit count. No phone, challengeID/code/hash, password, token, customer rows, config/Env/provider calls, files, writes, role changes, migrations or service actions.

Purpose: diagnose `PREPARATION_CHALLENGE_TIME_MISMATCH` from consumed admin-copy-01. No assumption that it is clock skew; every strict predicate remains until measured. Original failure evidence preserved. Current user Cloud Release task authorizes necessary read-only diagnosis; no previous grant or connection is reused.
