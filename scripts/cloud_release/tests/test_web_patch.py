"""Pure static-only patch boundary tests; no SSH or providers."""

import inspect
import json

from scripts.cloud_release import cutover, web_patch


def test_prior_success_binds_current_api_without_reusing_old_transport():
    result=json.loads((web_patch.PRIOR/'result.json').read_bytes())
    assert result['status']=='CLOUD_API_AND_WEB_DEPLOYED'
    assert result['api']['apiContainerID']=='71d24a2bd1af68c96678ab931060419e85d1d23a9a93de5b311dae6835bc6757'
    assert result['connectionClosed'] is True


def test_public_operator_compiles_and_does_not_include_migration_or_api_switch():
    data=web_patch.program({'remote':{},'action':'initialize'})
    assert len(data)<512*1024 and len(cutover.bootstrap(data))<32700
    assert set(web_patch.MODULES)=={'GUARD','WEB','SHARED','PATCH'}
    remote=cutover.module(web_patch.SOURCE,'web_patch_contract')
    source=inspect.getsource(remote.main)
    assert 'web.publish(' in source and 'guard.host_guard(' in source
    assert 'prepare_and_migrate(' not in source and 'switch.apply(' not in source
    assert 'provision_admin(' not in source and 'compose' not in source
    assert 'web._index(' in source and 'web.stage(' in source


def test_fresh_evidence_and_same_fixed_target_are_declared():
    assert web_patch.OUT.name=='web-registration-01'
    assert web_patch.OUT.is_relative_to(web_patch.ROOT/'docs/handoff/cloud-release-evidence')
    source=inspect.getsource(web_patch.execute)
    assert 'connection-start.json' in source and 'common.pinned_key(' in source
    assert "sftp.file(target,'wx')" in source and 'auth_password' in source
