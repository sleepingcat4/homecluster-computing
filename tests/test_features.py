import hashlib,json,time,unittest
from unittest.mock import patch
from types import SimpleNamespace
import test_cluster as helpers
KEY=helpers.KEY
from notice import VERSION,LEGACY_VERSION
from operations import compute
class Features(unittest.TestCase):
 setUp=helpers.Tests.setUp;tearDown=helpers.Tests.tearDown;join=helpers.Tests.join;submit=helpers.Tests.submit;result=helpers.Tests.result
 def owner(self):return {'Authorization':'Bearer '+KEY}
 def file(self,data=b'owner supplied test file'):
  r=self.client.post('/api/v1/admin/files',headers=self.owner(),json={'name':'demo.jsonl','size':len(data),'sha256':hashlib.sha256(data).hexdigest(),'data_classification':'public'});self.assertEqual(r.status_code,200);ident=r.json()['id'];r=self.client.put('/api/v1/admin/files/'+ident+'/chunks',headers={**self.owner(),'X-Offset':'0','Content-Type':'application/octet-stream'},content=data);self.assertEqual(r.status_code,200);self.assertEqual(self.client.post('/api/v1/admin/files/'+ident+'/finish',headers=self.owner()).status_code,200);return ident,data
 def test_transfer_requires_optin_lease_and_verified_upload(self):
  ident,data=self.file();r=self.client.post('/api/v1/admin/transfers',headers=self.owner(),json={'file_id':ident,'offset':0,'length':len(data),'replicas':1});self.assertEqual(r.status_code,200);jobid=r.json()['id'];no=self.join();self.assertIsNone(self.client.post('/api/v1/device/lease',headers=no,json={}).json()['job'])
  yes=self.join(allow_transfer=True);job=self.client.post('/api/v1/device/lease',headers=yes,json={}).json()['job'];self.assertEqual(job['id'],jobid);url='/api/v1/device/transfers/'+jobid;h={**yes,'X-Lease-Token':job['lease_token']}
  self.assertEqual(self.client.get(url,headers=no).status_code,403);self.assertEqual(self.client.get(url,headers=h).content,data);expected=[compute(job['operation'],job['records'][0])]
  self.assertEqual(self.result(yes,job,expected).status_code,409);self.assertEqual(self.client.post(url,headers=h,content=b'wrong').status_code,422);self.assertEqual(self.client.post(url,headers=h,content=data).status_code,200);self.assertEqual(self.result(yes,job,expected).json()['state'],'completed');self.assertEqual(self.client.get('/api/v1/admin/jobs/'+jobid+'/artifact',headers=self.owner()).content,data)
 def test_transfer_range_and_direct_submit_rejected(self):
  ident,data=self.file();r=self.client.post('/api/v1/admin/transfers',headers=self.owner(),json={'file_id':ident,'offset':len(data),'length':1});self.assertEqual(r.status_code,400)
  r=self.client.post('/api/v1/admin/jobs',headers=self.owner(),json={'operation':'transfer.roundtrip.v1','records':['{}'],'data_classification':'public'});self.assertEqual(r.status_code,400)
 def test_private_reports_and_telemetry_consent(self):
  a=self.join(share_metrics=True,client_kind='native');b=self.join();code=self.client.post('/api/v1/device/link',headers=a,json={}).json()['code'];self.store.attach(123,code)
  self.client.post('/api/v1/device/heartbeat',headers=a,json={'process_cpu_percent':12.5,'process_rss_bytes':32000000});self.client.post('/api/v1/device/heartbeat',headers=b,json={'process_cpu_percent':99})
  report=self.store.mine(123);self.assertEqual(len(report['devices']),1);self.assertEqual(report['devices'][0]['metrics']['process_cpu_percent'],12.5);self.assertEqual(self.store.mine(456)['devices'],[])
  with self.assertRaises(Exception):self.store.attach(456,code)
 def test_browser_does_not_store_fake_cpu_metrics(self):
  h=self.join(share_metrics=True);code=self.client.post('/api/v1/device/link',headers=h,json={}).json()['code'];self.store.attach(1,code);self.client.post('/api/v1/device/heartbeat',headers=h,json={'process_cpu_percent':90,'process_rss_bytes':123,'browser_heap_bytes':456});metrics=self.store.mine(1)['devices'][0]['metrics'];self.assertEqual(metrics,{'browser_heap_bytes':456})
 def test_idempotent_submission_and_legacy_safe_scope(self):
  a=self.submit(idempotency_key='same-batch-123');b=self.submit(idempotency_key='same-batch-123');self.assertEqual(a,b);h=self.join()
  with self.store.db() as db:db.execute('update devices set version=?',(LEGACY_VERSION,))
  self.assertEqual(self.client.post('/api/v1/device/lease',headers=h,json={}).status_code,200)
 def test_payload_budget_releases_readiness(self):
  self.submit();h=self.join()
  with self.store.db() as db:db.execute('update devices set byte_limit=1')
  r=self.client.post('/api/v1/device/lease',headers=h,json={});self.assertEqual(r.json()['reason'],'data_budget');self.assertEqual(self.store.stats()['available_devices'],0)

class LegacyConsent(unittest.TestCase):
 setUp=helpers.Tests.setUp;tearDown=helpers.Tests.tearDown;join=helpers.Tests.join
 def test_legacy_scope_cannot_gain_transfers_or_metrics(self):
  h=self.join(share_metrics=True,allow_transfer=True)
  with self.store.db() as db:db.execute('update devices set version=?',(LEGACY_VERSION,))
  self.client.post('/api/v1/device/heartbeat',headers=h,json={'browser_heap_bytes':123})
  with self.store.db() as db:self.assertEqual(db.execute('select count(*) from telemetry').fetchone()[0],0)
