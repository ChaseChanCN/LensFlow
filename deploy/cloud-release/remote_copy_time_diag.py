"""Fixed copy-only READ ONLY timestamp deltas, no identity/credential bodies."""

import json
import signal
import subprocess


def run():
    signal.alarm(60)
    copy = PARAMS["copy"]  # noqa: F821 - bound by frozen driver.
    proof = PARAMS["proof"]  # noqa: F821
    # All interpolated strings are frozen ISO8601/owned DB identifiers validated
    # locally, never caller-controlled SQL or HTTP input.
    start, end = proof["issuedAt"], proof["expiresAt"]
    sent, initialized = proof["sentAt"], proof["initializedAt"]
    sql = f"""BEGIN READ ONLY;SET LOCAL statement_timeout='5s';SET LOCAL TIME ZONE 'UTC';
    SELECT json_build_object('databaseMatches',current_database()='{copy}',
      'revisionMatches',(SELECT version_num FROM alembic_version)='f3c4a7b9d10e',
      'timezone',current_setting('TimeZone'),'candidateCount',count(*),
      'createdMinusSendSeconds',max(extract(epoch from(c.created_at-('{sent}'::timestamptz AT TIME ZONE 'UTC')))),
      'consumedMinusInitSeconds',max(extract(epoch from(c.consumed_at-('{initialized}'::timestamptz AT TIME ZONE 'UTC')))),
      'verifiedMinusCreatedSeconds',max(extract(epoch from(p.verified_at-c.created_at))),
      'createdMinusStartSeconds',max(extract(epoch from(c.created_at-('{start}'::timestamptz AT TIME ZONE 'UTC')))),
      'consumedMinusEndSeconds',max(extract(epoch from(c.consumed_at-('{end}'::timestamptz AT TIME ZONE 'UTC')))),
      'consumedMinusExpirySeconds',max(extract(epoch from(c.consumed_at-c.expires_at))),
      'consumedMinusCreatedSeconds',max(extract(epoch from(c.consumed_at-c.created_at))),
      'proofAuditCount',(SELECT count(*) FROM audit_logs WHERE user_id={proof['userID']} AND action='operator.real_phone_proof_recovered'))
    FROM phone_identities p JOIN sms_challenges c ON c.phone=p.phone
    WHERE p.user_id={proof['userID']} AND c.created_at>=('{start}'::timestamptz AT TIME ZONE 'UTC')
      AND c.created_at<('{end}'::timestamptz AT TIME ZONE 'UTC');COMMIT;"""
    result = subprocess.run(['/usr/bin/docker','--host','unix:///run/docker.sock','exec',PARAMS['dbCID'],  # noqa: F821
        'psql','-X','-q','-w','-U','lensflow_s1_de6826c95049bd23_app','-d',copy,'-At','--set','ON_ERROR_STOP=1','-c',sql],
        stdin=subprocess.DEVNULL,capture_output=True,timeout=20,check=False)
    if result.returncode or len(result.stdout)>8192:
        raise RuntimeError('COPY_TIME_QUERY_FAILED')
    return json.loads(result.stdout)


value={'schemaVersion':1,'nonce':PREFLIGHT_NONCE,'remoteStateWrites':0,'deploymentAuthorized':False}  # noqa: F821
try:
    value.update(status='READONLY_VERIFIED',timeDeltas=run())
except Exception:  # noqa: BLE001 - no SQL/PII diagnostics exported.
    value.update(status='NOT_VERIFIED',reason='COPY_TIME_DIAGNOSTIC_FAILED')
print('CLOUD_RELEASE_PREFLIGHT '+json.dumps(value),flush=True)
