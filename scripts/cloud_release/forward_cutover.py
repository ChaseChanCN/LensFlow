"""One newly scoped completion connection; never re-migrates the source."""

import argparse
import getpass
import json
import re
import secrets
import socket
import sys
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path

from scripts.cloud_release import cutover
from scripts.cloud_release import preflight as common

ROOT = common.ROOT
PRIOR = ROOT / 'docs/handoff/cloud-release-evidence/cutover-04'
OUT = ROOT / 'docs/handoff/cloud-release-evidence/forward-01'
REMOTE = ROOT / 'deploy/cloud-release/forward_remote.py'
SCOPE = ROOT / 'deploy/cloud-release/FORWARD_SCOPE.md'


def inputs():
    return [*cutover.input_files(), Path(__file__), REMOTE, SCOPE, PRIOR/'plan.json', PRIOR/'result.json']


def program(remote):
    body = 'import sys,types\n'
    for name, path in {**cutover.SOURCES, 'FORWARD': REMOTE}.items():
        source = path.read_text(encoding='utf-8')
        compile(source, name, 'exec')
        body += name + '=types.ModuleType(' + repr('lf_forward_'+name) + ');sys.modules[' + name + '.__name__]=' + name + '\n'
        body += 'exec(' + repr(source) + ',' + name + '.__dict__)\n'
    body += 'FORWARD.main(' + repr(remote) + ',GUARD,SWITCH,WEB,MAIN)\n'
    data = body.encode()
    common.require(len(data) < 512*1024, 'FORWARD_PROGRAM_TOO_LARGE')
    compile(body, 'sealed-forward-completion', 'exec')
    return data


def bindings():
    return {str(path.relative_to(ROOT)).replace('\\', '/'): common.digest(path) for path in inputs()}


def prepare():
    common.require(not OUT.exists(), 'FRESH_FORWARD_EVIDENCE_REQUIRED')
    cutover.verify_artifacts()
    prior, result = [cutover.json_file(PRIOR/name) for name in ('plan.json','result.json')]
    common.require(result['planSHA256'] == common.digest(PRIOR/'plan.json') and result['connectionClosed'] is True
        and result['sourceMigrated'] is True and result['sourcePromoted'] is True
        and result['apiDeployed'] is result['webPublished'] is False
        and result['migration']['status'] == 'SOURCE_F3_ADMIN_PREPARED_OLD_API_QUIESCED'
        and result['api']['reason'] == 'SWITCH_PRESERVED_SERVICE_UNHEALTHY', 'FORWARD_EXACT_PRIOR_STATE_REQUIRED')
    remote = prior['remote']
    remote['completedMigration'] = result['migration']
    remote['forwardNonce'] = secrets.token_hex(8)
    now = datetime.now(UTC)
    end = min(now+timedelta(hours=1), common.utc(remote['expiresAt']))
    common.require((end-now).total_seconds() > 930, 'FORWARD_WINDOW_INSUFFICIENT')
    data = program(remote)
    plan = {'operation':'COMPLETE_VERIFIED_F3_API_WEB_RELEASE','ssh':prior['ssh'],
            'maxSSHConnections':1,'maxAuthentications':1,'automaticRetry':False,
            'issuedAt':now.isoformat(),'expiresAt':end.isoformat(),'clientTimeoutSeconds':900,
            'bindings':bindings(),'remote':remote,'programBytes':len(data),'programSHA256':cutover.sha(data)}
    OUT.mkdir(parents=True)
    common.write_new(OUT/'plan.json', plan)
    common.write_new(OUT/'grant.template.json', {'approved':False,'planSHA256':common.digest(OUT/'plan.json'),
        'scopeSHA256':common.digest(SCOPE),'issuedAt':plan['issuedAt'],'expiresAt':plan['expiresAt'],
        'maxSSHConnections':1,'maxAuthentications':1,'automaticRetry':False,'sourceMigration':False,
        'administratorGrant':False,'apiReplacement':True,'webPublish':True})
    for path in inputs():
        target = OUT/'frozen'/path.relative_to(ROOT)
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(path.read_bytes())
    print(json.dumps({'status':'FORWARD_COMPLETION_FROZEN','planSHA256':common.digest(OUT/'plan.json'),
                      'expiresAt':plan['expiresAt'],'authWindowUnchanged':remote['expiresAt']}))


def load():
    plan, grant = [cutover.json_file(OUT/name) for name in ('plan.json','grant.json')]
    common.require(plan['bindings'] == bindings(), 'FORWARD_FROZEN_INPUT_CHANGED')
    common.require(grant['approved'] is True and grant['planSHA256'] == common.digest(OUT/'plan.json')
        and grant['scopeSHA256'] == common.digest(SCOPE) and grant['sourceMigration'] is grant['administratorGrant'] is False
        and grant['apiReplacement'] is grant['webPublish'] is True
        and plan['maxSSHConnections'] == grant['maxSSHConnections'] == plan['maxAuthentications'] == grant['maxAuthentications'] == 1
        and plan['automaticRetry'] is grant['automaticRetry'] is False, 'FORWARD_EXACT_AUTHORIZATION_REQUIRED')
    common.require(plan['ssh'] == {'host':common.HOST,'port':22,'user':'root','hostKey':common.HOST_KEY},
                   'FORWARD_FIXED_HOST_REQUIRED')
    common.require(plan['issuedAt'] == grant['issuedAt'] and plan['expiresAt'] == grant['expiresAt']
        and common.utc(plan['issuedAt']) <= datetime.now(UTC) < common.utc(plan['expiresAt'])-timedelta(seconds=930)
        and common.utc(plan['expiresAt'])-common.utc(plan['issuedAt']) <= timedelta(hours=1), 'FORWARD_WINDOW_INVALID')
    data = program(plan['remote'])
    common.require(len(data) == plan['programBytes'] and cutover.sha(data) == plan['programSHA256'], 'FORWARD_PROGRAM_CHANGED')
    cutover.verify_artifacts()
    return plan


def execute():
    import paramiko
    plan = load()
    common.require(sys.stdin.isatty() and not (OUT/'connection-start.json').exists(), 'FORWARD_CONSUMED_OR_NO_TTY')
    password = getpass.getpass('Forward completion: root SSH password once (not echoed or saved): ')
    common.require(bool(password), 'EMPTY_SSH_PASSWORD')
    load()
    common.write_new(OUT/'connection-start.json', {'at':datetime.now(UTC).isoformat(),'connection':1,'automaticRetry':False})
    transport = sock = timer = None
    result = {'status':'NOT_VERIFIED','sourceMigrated':True,'sourcePromoted':True,'automaticRollback':False}
    try:
        sock = socket.create_connection((common.HOST,22),timeout=10)
        transport = paramiko.Transport(sock)
        transport.get_security_options().key_types = ('ssh-ed25519',)
        transport.start_client(timeout=12)
        common.pinned_key(transport.get_remote_server_key())
        transport.auth_timeout=20
        transport.auth_password('root',password,fallback=False)
        password=None
        common.require(transport.is_authenticated(),'FORWARD_AUTHENTICATION_FAILED')
        timer=threading.Timer(900,transport.close)
        timer.daemon=True
        timer.start()
        # Reuse only the bounded SHA-stdin/result protocol, not the old operation.
        original_program=cutover.program
        try:
            cutover.program=lambda remote, action: program(remote)
            result=cutover.phase(transport,plan,'initialize')
        finally:
            cutover.program=original_program
    except Exception as error:  # noqa: BLE001 - sanitize SSH/config errors.
        result['reason']=str(error) if type(error) is RuntimeError and re.fullmatch(r'[A-Z0-9_]+',str(error)) else type(error).__name__
    finally:
        password=None
        if transport: transport.close()
        if sock: sock.close()
        if timer: timer.cancel()
        result.update(connectionClosed=True,at=datetime.now(UTC).isoformat(),planSHA256=common.digest(OUT/'plan.json'))
        common.write_new(OUT/'result.json',result)
    print(json.dumps({'status':result['status'],'connectionClosed':True}))
    return 0 if result['status']=='CLOUD_API_AND_WEB_DEPLOYED' else 2


def main():
    global OUT
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['prepare','execute'])
    parser.add_argument('--out',default=str(OUT))
    args=parser.parse_args()
    OUT=common.evidence_path(args.out)
    return prepare() if args.action=='prepare' else execute()


if __name__=='__main__':
    raise SystemExit(main())
