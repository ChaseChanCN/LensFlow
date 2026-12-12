"""Pure checks of the recovery continuation; no SSH, Docker or database I/O."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.cloud_release import cutover, forward_cutover

remote = cutover.module(forward_cutover.REMOTE, 'forward_contract_tests')


def prior():
    return cutover.json_file(forward_cutover.PRIOR/'plan.json')['remote']


def test_generated_readonly_proof_query_binds_existing_source_identity_and_audits():
    plan = prior()
    query = remote.proof_sql(plan)
    assert query.startswith('BEGIN READ ONLY;SET LOCAL statement_timeout=')
    assert query.endswith(';COMMIT;')
    assert plan['phoneSHA256s'][0] in query
    assert plan['migration']['proof']['proofSHA256'] in query
    assert 'operator.platform_admin_granted' in query
    assert all(word not in query.upper() for word in ('INSERT ', 'UPDATE ', 'DELETE ', 'ALTER ', 'DROP ', 'CREATE '))


@pytest.mark.parametrize('change', ['uid', 'phone', 'proof'])
def test_invalid_proof_binding_rejected_before_database_access(change):
    plan = prior()
    if change == 'uid':
        plan['administratorID'] = True
    elif change == 'phone':
        plan['phoneSHA256s'][0] = "untrusted' OR true"
    else:
        plan['migration']['proof']['proofSHA256'] = 'invalid'
    with pytest.raises(RuntimeError, match='FORWARD_PROOF_BINDING_INVALID'):
        remote.proof_sql(plan)


def test_forward_program_compiles_and_does_not_call_migration_or_grant():
    data = forward_cutover.program(prior())
    assert len(data) < 512*1024
    assert len(cutover.bootstrap(data)) < 32700
    source = forward_cutover.REMOTE.read_text(encoding='utf-8')
    assert 'prepare_and_migrate(' not in source and 'provision_admin(' not in source
    assert 'command.upgrade(' not in source and 'web.stage(' not in source
    assert 'switch.apply(' in source and 'web.publish(' in source


def test_actual_source_transition_receipt_is_complete_and_not_deployed():
    result = json.loads((forward_cutover.PRIOR/'result.json').read_bytes())
    assert result['sourceMigrated'] is result['sourcePromoted'] is True
    assert result['apiDeployed'] is result['webPublished'] is False
    assert result['migration']['freshRestoreVerified'] is True
    assert result['migration']['foreignKeysChecked'] == 30


def test_site_route_digest_receives_path_object_not_an_unverified_string():
    calls = []
    def digest(path):
        assert isinstance(path, Path)
        calls.append(path)
        return 'a'*64
    remote.verify_site_route({'siteConfigSHA256':'a'*64}, SimpleNamespace(digest=digest))
    assert calls == [Path('/www/server/panel/vhost/nginx/lensflow.icu.conf')]
