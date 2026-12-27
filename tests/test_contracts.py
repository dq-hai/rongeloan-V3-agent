"""Offline checks over artifacts. No server or credentials required."""
from pathlib import Path
import json,re,hashlib

ROOT=Path(__file__).resolve().parents[1]

def test_migrations_in_order():
    names=(ROOT/'backend/rongedai-app/src/main/resources/db/migration').glob('V*.sql')
    versions=sorted(int(p.name.split('__')[0][1:]) for p in names)
    assert versions==list(range(1,len(versions)+1))

def test_environment_boundaries():
    prod=(ROOT/'backend/rongedai-app/src/main/resources/application-prod.yml').read_text('utf8')
    assert 'springdoc.api-docs.enabled: false' in prod
    assert 'RONG_ALLOWED_ORIGINS:' in prod and '*' not in prod
    defaults=json.loads((ROOT/'v3/data/online.json').read_text('utf8'))
    assert 'staff' not in defaults and 'owners' not in defaults and not defaults['settings']['approvalEnabled']

def test_data_provenance():
    fields=(ROOT/'docs/FEATURE_MATRIX.md').read_text('utf8')
    assert set(re.findall(r'(?m)^\|(\d\d) ',fields))=={f'{n:02}' for n in range(1,19)}
    for k in ('online','workspace','catalog'):
        assert json.loads((ROOT/f'v3/data/{k}.json').read_text('utf8'))

def test_java_does_not_import_model_weights():
    for f in (ROOT/'backend').rglob('*.java'):
        assert '.gguf' not in f.read_text('utf8')
