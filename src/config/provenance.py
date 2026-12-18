"""Safe, deterministic criteria identities shared by discovery and Career OS."""
import hashlib
import json
from datetime import datetime
import re
from pathlib import Path

from pydantic import BaseModel

KNOWN_EXTRAS={'preferences':{'salary_currency','salary_period','unknown_salary_discovery_allowed'},
              'application':{'fit_score_usage'}}
ENGINE_FILES=['src/cli.py','src/config/models.py','src/config/provenance.py',
              'src/pipeline/models.py','src/pipeline/normalize.py','src/pipeline/career.py',
              'src/pipeline/filters.py','src/pipeline/commute.py','src/pipeline/deduplicate.py']


def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False,default=str).encode()


def identity_payload(value):
    payload={key:value[key] for key in ['configuration','unsupported_fields']}
    if value.get('unsupported_fingerprints'):payload['unsupported_fingerprints']=value['unsupported_fingerprints']
    return payload


def criteria_content(configuration):
    unsupported=[];fingerprints={}
    def declared(model,path=''):
        if not isinstance(model,BaseModel):return model
        result={key:declared(getattr(model,key),f'{path}.{key}'.strip('.')) for key in type(model).model_fields}
        for key,value in (model.model_extra or {}).items():
            if key in KNOWN_EXTRAS.get(path,set()):result[key]=value
            elif path!='storage':
                name=f'{path}.{key}'.strip('.')
                unsupported.append(name);fingerprints[name]=hashlib.sha256(canonical(value)).hexdigest()
        return result
    data=declared(configuration)
    # Destination IDs/credentials are not selection criteria.
    data['storage']={}
    data=json.loads(canonical(data))
    value={'configuration':data,'unsupported_fields':sorted(unsupported)}
    if fingerprints:value['unsupported_fingerprints']=fingerprints
    return {**value,'sha256':hashlib.sha256(canonical(identity_payload(value))).hexdigest()}


def valid_identity(value):
    try:
        if not isinstance(value,dict) or not isinstance(value.get('configuration'),dict):return False
        if not isinstance(value.get('unsupported_fields'),list) or not all(isinstance(k,str) for k in value['unsupported_fields']):return False
        return hashlib.sha256(canonical(identity_payload(value))).hexdigest()==value['sha256']
    except (KeyError,ValueError,TypeError):return False


def valid_loaded_snapshot(value):
    if not valid_identity(value):return False
    try:
        return (type(value['format_version']) is int and value['format_version']==1
                and value['source'] in {'career-os','file','notion','cache'}
                and datetime.fromisoformat(value['loaded_at']).tzinfo is not None
                and bool(re.fullmatch(r'[a-f0-9]{64}',value['engine_fingerprint'])))
    except (KeyError,ValueError,TypeError):return False


def engine_fingerprint(root=None):
    root=Path(root or Path(__file__).resolve().parents[2])
    files={name:hashlib.sha256((root/name).read_bytes()).hexdigest() for name in ENGINE_FILES}
    return hashlib.sha256(canonical(files)).hexdigest()


def loaded_criteria(configuration,source,loaded_at,*,engine_identity=None):
    return {**criteria_content(configuration),'format_version':1,'source':source,
            'loaded_at':loaded_at,'engine_fingerprint':engine_identity or engine_fingerprint()}


def summary(value):
    return {'sha256':value['sha256'],'config_version':value['configuration']['config_version'],
            'source':value.get('source'),'loaded_at':value.get('loaded_at'),
            'engine_fingerprint':value.get('engine_fingerprint'),
            'complete':not value['unsupported_fields']}
