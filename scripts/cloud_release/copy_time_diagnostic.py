"""Use unchanged one-shot readonly transport for fixed owned-copy time deltas."""

import argparse
import hashlib
import json
import re
from pathlib import Path

from scripts.cloud_release import index_diagnostic as wrapper
from scripts.cloud_release import preflight as transport

ROOT = transport.ROOT
REMOTE = ROOT / 'deploy/cloud-release/remote_copy_time_diag.py'
SCOPE = ROOT / 'deploy/cloud-release/COPY_TIME_DIAGNOSTIC_SCOPE.md'
ORIGIN = ROOT / 'docs/handoff/cloud-release-evidence/admin-copy-01/plan.json'


def source(nonce):
    transport.require(re.fullmatch(r'[a-f0-9]{32}',nonce),'INVALID_NONCE')
    data=json.loads(ORIGIN.read_text())['remote']
    proof=data['proof']
    transport.require(re.fullmatch(r'lf_cr_restore_[a-f0-9]{16}',data['pg']['pgPlan']['restore_database'])
                      and all(re.fullmatch(r'[0-9T:+.\-]+',proof[k]) for k in ('issuedAt','expiresAt','sentAt','initializedAt')),
                      'FIXED_TIME_INPUT_INVALID')
    params={'copy':data['pg']['pgPlan']['restore_database'],'proof':proof,'dbCID':data['pg']['hostGuard']['containerIDs']['db']}
    body='PREFLIGHT_NONCE='+repr(nonce)+'\nPARAMS='+repr(params)+'\n'+REMOTE.read_text(encoding='utf-8')
    compile(body,'copy-time-diagnostic','exec')
    return body


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['prepare','execute'])
    args=parser.parse_args()
    wrapper.REMOTE,wrapper.SCOPE,wrapper.ORIGIN,wrapper.source=REMOTE,SCOPE,ORIGIN,source
    wrapper.install_scope()
    out=ROOT/'docs/handoff/cloud-release-evidence/copy-time-diag-01'
    if args.action=='prepare':
        wrapper.prepare(out)
        transport.write_new(out/'additional-wrapper.json',{'sha256':transport.digest(Path(__file__))})
        return 0
    transport.require(json.loads((out/'additional-wrapper.json').read_text())['sha256']==transport.digest(Path(__file__)),
                      'COPY_TIME_WRAPPER_CHANGED')
    plan=json.loads((out/'plan.json').read_text())
    transport.require(plan['originPlanSHA256']==transport.digest(ORIGIN)
                      and plan['wrapperSHA256']==transport.digest(Path(wrapper.__file__)), 'FROZEN_DIAGNOSTIC_CHANGED')
    transport.require(hashlib.sha256(source(plan['nonce']).encode()).hexdigest()==plan['remoteSourceSHA256'], 'COPY_TIME_SOURCE_CHANGED')
    return transport.execute(out)


if __name__=='__main__':
    raise SystemExit(main())
