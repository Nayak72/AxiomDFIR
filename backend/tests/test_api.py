import io, os, tempfile
os.environ["AXIOM_STORAGE"]=tempfile.mkdtemp(prefix="axiom-tests-")
from fastapi.testclient import TestClient
from main import app
client=TestClient(app)
def test_demo_and_report():
 r=client.post('/api/demo/load',json={'scenario_id':'contradictory_evidence'}); assert r.status_code==200
 cid=r.json()['id']
 assert client.post(f'/api/demo/{cid}/release-evidence',json={'source_type':'authentication'}).status_code==200
 assert client.get(f'/api/cases/{cid}/investigation').json()['posterior']['account_compromise']>.87
 assert client.post(f'/api/demo/{cid}/release-evidence',json={'source_type':'file_activity'}).status_code==200
 result=client.get(f'/api/cases/{cid}/investigation').json()
 assert abs(result['posterior']['authorized_backup']-5/7)<1e-9
 assert result['status']=='INCONCLUSIVE'
 assert client.get(f'/api/cases/{cid}/report').content.startswith(b'%PDF')
 assert client.post(f'/api/demo/{cid}/reset').status_code==200
 assert len(client.get(f'/api/cases/{cid}/evidence').json())==1

def test_tamper():
 response=client.post('/api/demo/tamper-check',files={'original':('a.csv',b'abc'),'modified':('b.csv',b'abd')})
 assert response.status_code==200 and not response.json()['match']

def test_research():
 r=client.post('/api/research/compare'); assert r.status_code==200 and len(r.json()['results'])==15


def test_integrity_failure_invalidates_reasoning_and_review():
 from main import getev, path
 case=client.post('/api/demo/load',json={'scenario_id':'contradictory_evidence'}).json(); cid=case['id']
 client.post(f'/api/demo/{cid}/release-evidence',json={'source_type':'authentication'})
 client.post(f'/api/cases/{cid}/review',json={'conclusion':'account_compromise','notes':'test'})
 evidence=client.get(f'/api/cases/{cid}/evidence').json()
 auth=next(e for e in evidence if e['source_type']=='authentication')
 target=path(getev(auth['id'])); target.write_bytes(target.read_bytes()+b'changed')
 result=client.post(f'/api/evidence/{auth["id"]}/verify').json()
 assert result['integrity_status']=='HASH_MISMATCH'
 assert 'authentication' not in result['investigation']['observations']
 assert client.get(f'/api/cases/{cid}').json()['review'] is None
 assert any(x['action']=='INTEGRITY_FAILED' for x in client.get(f'/api/evidence/{auth["id"]}/custody').json())

def test_duplicate_evidence_does_not_add_events():
 case=client.post('/api/demo/load',json={'scenario_id':'incomplete_evidence'}).json(); cid=case['id']
 before=client.get(f'/api/cases/{cid}/timeline').json()
 result=client.post(f'/api/demo/{cid}/release-evidence',json={'source_type':'network'}).json()
 assert result['duplicate'] is True
 assert len(client.get(f'/api/cases/{cid}/timeline').json())==len(before)
