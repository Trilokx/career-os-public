from datetime import UTC,datetime
import json

import pytest
from src.config.provenance import criteria_content,loaded_criteria,valid_identity
from src.storage.sqlite import JobStore


def test_criteria_identity_changes_without_version_bump_but_ignores_destination_ids(config_v2):
    first=criteria_content(config_v2)
    config_v2.storage.__pydantic_extra__['master_cv_en_file_id']='private-destination'
    config_v2.storage.__pydantic_extra__['drive_token']='synthetic-secret'
    assert criteria_content(config_v2)['sha256']==first['sha256']
    config_v2.location.commute_max_minutes=31
    changed=criteria_content(config_v2)
    assert changed['configuration']['config_version']==first['configuration']['config_version']
    assert changed['sha256']!=first['sha256'] and valid_identity(changed)
    assert 'synthetic-secret' not in json.dumps(changed)


def test_unknown_extension_values_are_not_disclosed_but_changes_have_distinct_identities(config_v2):
    config_v2.preferences.__pydantic_extra__['future_policy']='private-value-one'
    first=criteria_content(config_v2)
    config_v2.preferences.__pydantic_extra__['future_policy']='private-value-two'
    second=criteria_content(config_v2)
    assert first['unsupported_fields']==['preferences.future_policy']
    assert first['sha256']!=second['sha256']
    assert 'private-value' not in json.dumps(first)+json.dumps(second)
    assert valid_identity(first) and valid_identity(second)


def test_snapshot_is_captured_at_load_and_does_not_follow_mutable_config(config_v2):
    value=loaded_criteria(config_v2,'cache',datetime.now(UTC).isoformat(),engine_identity='a'*64)
    original=value['configuration']['roles']['primary'][:]
    config_v2.roles.primary.append('Later role')
    assert value['configuration']['roles']['primary']==original
    assert value['engine_fingerprint']=='a'*64 and value['source']=='cache'
    assert valid_identity(value)
    value['configuration']['preferences']['salary_hard_floor']=0
    assert not valid_identity(value)


def test_sqlite_records_loaded_criteria_before_work_preserves_them_and_refuses_replacement(config_v2,tmp_path):
    db=JobStore(tmp_path/'jobs.db');now=datetime.now(UTC).isoformat()
    db.begin_run('first','2026-10-02',now)
    value=loaded_criteria(config_v2,'career-os',now)
    db.set_run_config('first',config_v2.config_version,'career-os',criteria_snapshot=value)
    assert json.loads(db.last_run()['stats_json'])['criteria_snapshot']==value
    config_v2.preferences.salary_hard_floor=1
    changed=loaded_criteria(config_v2,'career-os',now)
    with pytest.raises(ValueError,match='cannot be replaced'):
        db.set_run_config('first',config_v2.config_version,'career-os',criteria_snapshot=changed)
    with pytest.raises(ValueError,match='cannot be replaced'):
        db.finish_run('first','SUCCESS',now,{'criteria_snapshot':changed},[],[])
    db.finish_run('first','FAILED',now,{'examined':0},[],['synthetic failure'])
    assert json.loads(db.last_run()['stats_json'])=={'examined':0,'criteria_snapshot':value}
    with pytest.raises(ValueError,match='cannot be backfilled'):
        db.set_run_config('first',config_v2.config_version,'career-os',criteria_snapshot=value)
    db.begin_run('legacy','2026-10-02',now)
    db.finish_run('legacy','SUCCESS',now,{},[],[])
    with pytest.raises(ValueError,match='not backfilled'):
        db.finish_run('legacy','SUCCESS',now,{'criteria_snapshot':value},[],[])
    db.close()


def test_career_os_is_a_valid_criteria_source(config):
    from datetime import UTC, datetime
    from src.config.provenance import loaded_criteria, valid_loaded_snapshot
    assert valid_loaded_snapshot(loaded_criteria(config, 'career-os', datetime.now(UTC).isoformat()))
