"""Freeze and publish a bounded static-only registration compatibility patch."""

import argparse
import copy
import getpass
import json
import re
import secrets
import socket
import sys
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path

from scripts.cloud_release import cutover, package_web
from scripts.cloud_release import preflight as common

ROOT=common.ROOT
OUT=ROOT/'docs/handoff/cloud-release-evidence/web-registration-01'
SCOPE=ROOT/'deploy/cloud-release/WEB_REGISTRATION_PATCH_SCOPE.md'
SOURCE=ROOT/'deploy/cloud-release/web_patch_remote.py'
PRIOR=ROOT/'docs/handoff/cloud-release-evidence/forward-02'
MODULES={'GUARD':cutover.SOURCES['GUARD'],'WEB':cutover.SOURCES['WEB'],
         'SHARED':cutover.SOURCES['MAIN'],'PATCH':SOURCE}


def bindings(artifact):
    paths=[*MODULES.values(),SCOPE,Path(__file__),Path(common.__file__),Path(package_web.__file__),
           PRIOR/'plan.json',PRIOR/'result.json',artifact/'release.json']
    return {path.relative_to(ROOT).as_posix():common.digest(path) for path in paths}


def verify_artifact(artifact):
    report=cutover.json_file(artifact/'release.json')
    common.require(package_web.source_snapshot(ROOT/'frontend')==report['sourceFiles'],'WEB_PATCH_SOURCE_CHANGED')
    archive=artifact/'lensflow-cloud-web.tar'
    common.require(common.digest(archive)==report['archiveSHA256'] and archive.stat().st_size==report['archiveBytes'],
                   'WEB_PATCH_ARCHIVE_CHANGED')
    package_web.verify_archive(archive,report['outputs'])
    return report


def program(plan):
    body='import sys,types\n'
    for name,path in MODULES.items():
        source=path.read_text(encoding='utf-8')
        compile(source,name,'exec')
        body+=name+'=types.ModuleType('+repr('lf_static_'+name)+');sys.modules['+name+'.__name__]='+name+'\n'
        body+='exec('+repr(source)+','+name+'.__dict__)\n'
    body+='PATCH.main('+repr(plan['remote'])+','+repr(plan['action'])+',GUARD,WEB,SHARED)\n'
    data=body.encode()
    common.require(len(data)<512*1024,'WEB_PATCH_PROGRAM_TOO_LARGE')
    compile(body,'sealed-web-patch','exec')
    return data


def prepare(artifact):
    common.require(not OUT.exists(),'WEB_PATCH_NEW_EVIDENCE_REQUIRED')
    artifact=Path(artifact).resolve()
    common.require(artifact.is_relative_to(ROOT/'artifacts/cloud-release/web'),'WEB_PATCH_ARTIFACT_BOUNDARY')
    web=verify_artifact(artifact)
    prior,result=[cutover.json_file(PRIOR/name) for name in ('plan.json','result.json')]
    common.require(result['status']=='CLOUD_API_AND_WEB_DEPLOYED' and result['connectionClosed'] is True,
                   'WEB_PATCH_PRIOR_DEPLOYMENT_REQUIRED')
    old=prior['remote']
    host=copy.deepcopy(old['hostGuard'])
    host['containerIDs']['api']=result['api']['apiContainerID']
    host['imageIDs']['api']=result['imageID']
    nonce=secrets.token_hex(8)
    now=datetime.now(UTC)
    remote={'releaseDirectory':'cloud-'+web['sourceSHA256'][:12]+'-'+nonce[:8], 'nonce':nonce,
        'expiresAt':(now+timedelta(hours=1)).isoformat(),'hostGuard':host,'siteConfigSHA256':old['siteConfigSHA256'],
        'imageID':result['imageID'],'webSourceSHA256':web['sourceSHA256'],
        'webSmokeAssets':cutover.primary_assets(web['outputs'],(ROOT/'frontend/dist/index.html').read_bytes()),
        'web':{'release_directory':'cloud-'+web['sourceSHA256'][:12]+'-'+nonce[:8],'nonce':nonce,
            'archive_sha256':web['archiveSHA256'],'archive_bytes':web['archiveBytes'],
            'old_index_sha256':result['web']['new_index_sha256'],'old_index_bytes':790,
            'entries':web['outputs'],'root_replace_paths':[]}}
    plan={'operation':'STATIC_WEB_REGISTRATION_RESPONSE_COMPATIBILITY','ssh':prior['ssh'],
          'issuedAt':now.isoformat(),'expiresAt':remote['expiresAt'],'maxSSHConnections':1,'maxAuthentications':1,
          'automaticRetry':False,'artifact':artifact.relative_to(ROOT).as_posix(),'bindings':bindings(artifact),'remote':remote}
    plan['programs']={action:{'bytes':len(program({'remote':remote,'action':action})),
        'sha256':cutover.sha(program({'remote':remote,'action':action}))} for action in ('initialize','apply')}
    OUT.mkdir(parents=True)
    common.write_new(OUT/'plan.json',plan)
    common.write_new(OUT/'grant.template.json',{'approved':False,'planSHA256':common.digest(OUT/'plan.json'),
        'scopeSHA256':common.digest(SCOPE),'issuedAt':plan['issuedAt'],'expiresAt':plan['expiresAt'],
        'maxSSHConnections':1,'maxAuthentications':1,'automaticRetry':False,'webPublish':True,
        'apiReplacement':False,'databaseWrites':False,'authConfigurationChanges':False})
    for name in plan['bindings']:
        path=ROOT/name
        target=OUT/'frozen'/name
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(path.read_bytes())
    print(json.dumps({'status':'WEB_PATCH_FROZEN','planSHA256':common.digest(OUT/'plan.json'),
                      'webSourceSHA256':web['sourceSHA256'],'expiresAt':remote['expiresAt']}))


def load():
    plan,grant=[cutover.json_file(OUT/name) for name in ('plan.json','grant.json')]
    artifact=ROOT/plan['artifact']
    common.require(plan['bindings']==bindings(artifact),'WEB_PATCH_FROZEN_INPUT_CHANGED')
    common.require(grant['approved'] is True and grant['planSHA256']==common.digest(OUT/'plan.json')
        and grant['scopeSHA256']==common.digest(SCOPE) and grant['webPublish'] is True
        and grant['apiReplacement'] is grant['databaseWrites'] is grant['authConfigurationChanges'] is False
        and plan['maxSSHConnections']==grant['maxSSHConnections']==plan['maxAuthentications']==grant['maxAuthentications']==1
        and plan['automaticRetry'] is grant['automaticRetry'] is False,'WEB_PATCH_EXACT_SCOPE_REQUIRED')
    common.require(plan['ssh']=={'host':common.HOST,'port':22,'user':'root','hostKey':common.HOST_KEY},'WEB_PATCH_HOST_CHANGED')
    common.require(plan['issuedAt']==grant['issuedAt'] and plan['expiresAt']==grant['expiresAt']
        and common.utc(plan['issuedAt'])<=datetime.now(UTC)<common.utc(plan['expiresAt'])-timedelta(seconds=630)
        and common.utc(plan['expiresAt'])-common.utc(plan['issuedAt'])<=timedelta(hours=1),'WEB_PATCH_WINDOW_INVALID')
    for action,expected in plan['programs'].items():
        data=program({'remote':plan['remote'],'action':action})
        common.require(expected=={'bytes':len(data),'sha256':cutover.sha(data)},'WEB_PATCH_PROGRAM_CHANGED')
    verify_artifact(artifact)
    return plan


def execute():
    import paramiko
    plan=load()
    common.require(sys.stdin.isatty() and not (OUT/'connection-start.json').exists(),'WEB_PATCH_CONSUMED_OR_NO_TTY')
    password=getpass.getpass('Static-only Web patch: root SSH password once (not echoed or saved): ')
    common.require(bool(password),'EMPTY_SSH_PASSWORD')
    load()
    common.write_new(OUT/'connection-start.json',{'at':datetime.now(UTC).isoformat(),'connection':1,'automaticRetry':False})
    sock=transport=timer=None
    result={'status':'NOT_VERIFIED','apiChanged':False,'databaseChanged':False,'authConfigurationChanged':False}
    try:
        sock=socket.create_connection((common.HOST,22),timeout=10)
        transport=paramiko.Transport(sock)
        transport.get_security_options().key_types=('ssh-ed25519',)
        transport.start_client(timeout=12)
        common.pinned_key(transport.get_remote_server_key())
        transport.auth_timeout=20
        transport.auth_password('root',password,fallback=False)
        password=None
        common.require(transport.is_authenticated(),'WEB_PATCH_AUTHENTICATION_FAILED')
        timer=threading.Timer(600,transport.close)
        timer.daemon=True
        timer.start()
        old_program=cutover.program
        try:
            cutover.program=lambda remote,action:program({'remote':remote,'action':action})
            initialized=cutover.phase(transport,plan,'initialize')
            common.write_new(OUT/'initialize-result.json',initialized)
            common.require(initialized['status']=='CUTOVER_PRIVATE_RELEASE_CREATED','WEB_PATCH_INITIALIZATION_REFUSED')
            sftp=paramiko.SFTPClient.from_transport(transport)
            try:
                sftp.get_channel().settimeout(30)
                target='/opt/lensflow-staging-v3/releases/'+plan['remote']['releaseDirectory']+'/lensflow-cloud-web.tar'
                with sftp.file(target,'wx') as stream:
                    stream.chmod(0o600)
                    with (ROOT/plan['artifact']/'lensflow-cloud-web.tar').open('rb') as local:
                        for block in iter(lambda:local.read(65536),b''):stream.write(block)
                common.require(sftp.stat(target).st_size==plan['remote']['web']['archive_bytes'],'WEB_PATCH_UPLOAD_SIZE')
            finally:sftp.close()
            result=cutover.phase(transport,plan,'apply')
        finally:cutover.program=old_program
    except Exception as error:  # noqa: BLE001 - sanitize third-party credential/config errors.
        result['reason']=str(error) if type(error) is RuntimeError and re.fullmatch(r'[A-Z0-9_]+',str(error)) else type(error).__name__
    finally:
        password=None
        if transport:transport.close()
        if sock:sock.close()
        if timer:timer.cancel()
        result.update(connectionClosed=True,at=datetime.now(UTC).isoformat(),planSHA256=common.digest(OUT/'plan.json'))
        common.write_new(OUT/'result.json',result)
    print(json.dumps({'status':result['status'],'connectionClosed':True}))
    return 0 if result['status']=='WEB_REGISTRATION_PATCH_DEPLOYED' else 2


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['prepare','execute'])
    parser.add_argument('--artifact')
    args=parser.parse_args()
    return prepare(args.artifact) if args.action=='prepare' else execute()


if __name__=='__main__':raise SystemExit(main())
