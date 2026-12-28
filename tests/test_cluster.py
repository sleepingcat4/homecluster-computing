import json,tempfile,time,unittest
from unittest.mock import patch
from types import SimpleNamespace
from pathlib import Path
from fastapi.testclient import TestClient
from cluster import Store,create_app,Join,Submit,Result
from operations import compute
from notice import VERSION
KEY='owner-test-key-with-at-least-32-characters'
class Tests(unittest.TestCase):
 def setUp(self):
  self.disk=patch('cluster.shutil.disk_usage',return_value=SimpleNamespace(free=10*1024**3));self.disk.start()
  self.tmp=tempfile.TemporaryDirectory();self.app=create_app(Path(self.tmp.name)/'state.sqlite3',KEY);self.client=TestClient(self.app);self.store=self.app.state.store
 def tearDown(self):self.tmp.cleanup();self.disk.stop()
 def join(self,**kwargs):
  data={'consent_version':VERSION,'accept_notice':True,'authorised_device':True,'minutes':15,'duty':25,**kwargs};r=self.client.post('/api/v1/join',json=data);self.assertEqual(r.status_code,200);return {'Authorization':'Bearer '+r.json()['token']}
 def submit(self,**kwargs):
  data={'operation':'text.normalize.v1','records':['  first\n record  ','Ａ second record'],'replicas':2,'data_classification':'public',**kwargs};r=self.client.post('/api/v1/admin/jobs',json=data,headers={'Authorization':'Bearer '+KEY});self.assertEqual(r.status_code,200);return r.json()['id']
 def result(self,headers,job,results=None):
  return self.client.post('/api/v1/device/result',headers=headers,json={'job_id':job['id'],'lease_token':job['lease_token'],'results':results if results is not None else [compute(job['operation'],x) for x in job['records']],'elapsed_ms':1})
 def test_no_consent_no_session(self):
  r=self.client.post('/api/v1/join',json={'consent_version':VERSION,'accept_notice':False,'authorised_device':True});self.assertEqual(r.status_code,400);self.assertEqual(self.client.post('/api/v1/device/lease').status_code,401)
 def test_owner_auth_and_no_arbitrary_code(self):
  payload={'operation':'text.normalize.v1','records':['x'],'data_classification':'public'};self.assertEqual(self.client.post('/api/v1/admin/jobs',json=payload).status_code,401)
  self.assertEqual(self.client.post('/api/v1/admin/jobs',headers={'Authorization':'Bearer '+KEY},json={**payload,'code':'dangerous code'}).status_code,422)
 def test_two_sessions_agree_before_completion(self):
  ident=self.submit();a=self.join();b=self.join();ja=self.client.post('/api/v1/device/lease',headers=a,json={}).json()['job'];jb=self.client.post('/api/v1/device/lease',headers=b,json={}).json()['job'];self.assertEqual(ja['id'],ident);self.assertEqual(jb['id'],ident)
  self.assertEqual(self.result(a,ja).json()['state'],'queued');self.assertEqual(self.result(b,jb).json()['state'],'completed');r=self.store.job(ident);self.assertEqual(r['result'],['first record','A second record']);self.assertEqual(r['verification'],'replicated_and_spot_checked');self.assertEqual(self.result(b,jb).status_code,200)
 def test_bad_result_rejected(self):
  self.submit();h=self.join();job=self.client.post('/api/v1/device/lease',headers=h,json={}).json()['job'];self.assertEqual(self.result(h,job,['wrong','wrong']).status_code,422)
 def test_lease_expiry_reassigns(self):
  self.submit(replicas=1);a=self.join();b=self.join();j=self.client.post('/api/v1/device/lease',headers=a,json={}).json()['job']
  with self.store.db() as db:db.execute('update attempts set expires=?',(time.time()-1,))
  nextjob=self.client.post('/api/v1/device/lease',headers=b,json={}).json()['job'];self.assertEqual(nextjob['id'],j['id']);self.assertEqual(self.result(a,j).status_code,409)
 def test_telegram_withdraw_revokes_linked_device(self):
  grant=self.store.grant(12345);h=self.join(grant=grant);self.store.withdraw_chat(12345);self.assertEqual(self.client.post('/api/v1/device/heartbeat',headers=h,json={}).status_code,401)
 def test_leave_cancels_active_assignment(self):
  self.submit();h=self.join();job=self.client.post('/api/v1/device/lease',headers=h,json={}).json()['job'];self.assertEqual(self.client.post('/api/v1/device/leave',headers=h,json={}).status_code,200);self.assertEqual(self.result(h,job).status_code,401)
 def test_job_size_and_grant_replay(self):
  grant=self.store.grant(77);self.join(grant=grant);r=self.client.post('/api/v1/join',json={'consent_version':VERSION,'accept_notice':True,'authorised_device':True,'grant':grant});self.assertEqual(r.status_code,400)
  r=self.client.post('/api/v1/admin/jobs',headers={'Authorization':'Bearer '+KEY},json={'operation':'text.normalize.v1','records':['a'*8193],'data_classification':'public'});self.assertEqual(r.status_code,422)
 def test_storage_reserve_rejects_submission(self):
  with patch('cluster.shutil.disk_usage',return_value=SimpleNamespace(free=1024**3)):
   r=self.client.post('/api/v1/admin/jobs',headers={'Authorization':'Bearer '+KEY},json={'operation':'text.normalize.v1','records':['x'],'data_classification':'public'});self.assertEqual(r.status_code,503)
 def test_json_and_hash(self):
  self.assertEqual(compute('json.validate.v1','NaN'),{'valid':False,'kind':None});self.assertEqual(compute('json.validate.v1','true'),{'valid':True,'kind':'boolean'});self.assertEqual(compute('text.sha256.v1','abc'),'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad')
 def test_security_headers_and_no_device_identity_export(self):
  self.assertIn("worker-src 'self'",self.client.get('/').headers['content-security-policy']);self.assertNotIn('chat_id',json.dumps(self.client.get('/api/v1/stats').json()))
if __name__=='__main__':unittest.main()

class SafeLeaveTests(unittest.TestCase):
 setUp=Tests.setUp;tearDown=Tests.tearDown;join=Tests.join;submit=Tests.submit;result=Tests.result
 def test_drain_finishes_existing_job_without_new_assignments(self):
  first=self.submit(replicas=1);second=self.submit(replicas=1);headers=self.join();job=self.client.post('/api/v1/device/lease',headers=headers,json={}).json()['job'];self.assertEqual(job['id'],first)
  self.assertEqual(self.client.post('/api/v1/device/drain',headers=headers,json={}).status_code,200)
  self.assertIsNone(self.client.post('/api/v1/device/lease',headers=headers,json={}).json()['job'])
  self.assertEqual(self.result(headers,job).json()['state'],'completed');self.client.post('/api/v1/device/leave',headers=headers,json={});self.assertEqual(self.store.job(first)['state'],'completed');self.assertEqual(self.store.job(second)['state'],'queued')

class PauseAvailabilityTests(unittest.TestCase):
 setUp=Tests.setUp;tearDown=Tests.tearDown;join=Tests.join;submit=Tests.submit;result=Tests.result
 def test_pause_marks_unavailable_and_resume_is_explicit(self):
  self.submit(replicas=1);h=self.join();self.assertEqual(self.store.stats()['available_devices'],1)
  self.client.post('/api/v1/device/abandon',headers=h,json={});self.assertEqual(self.store.stats()['available_devices'],0);self.assertEqual(self.store.stats()['online_devices'],1)
  self.assertIsNone(self.client.post('/api/v1/device/lease',headers=h,json={}).json()['job']);self.client.post('/api/v1/device/resume',headers=h,json={});self.assertEqual(self.store.stats()['available_devices'],1)
