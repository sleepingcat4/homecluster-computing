import json,tempfile,unittest
from pathlib import Path
from operations import compute
from jsonl_client import process
class FakeClient:
 def __init__(self):self.jobs={};self.submissions=0
 def submit(self,operation,records,replicas,classification,**kwargs):
  ident=kwargs['idempotency_key'];self.jobs[ident]={'state':'completed','result':[compute(operation,x) for x in records]};self.submissions+=1;return {'id':ident}
 def wait(self,ident,timeout):return self.jobs[ident]
class Tests(unittest.TestCase):
 def test_order_resume_and_original_retention(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'input.jsonl';raw='\n'.join(json.dumps({'n':n}) for n in range(300))+'\n';p.write_text(raw);out=Path(d)/'out.jsonl';client=FakeClient();r=process(client,p,out,'json.validate.v1',window=3);self.assertEqual(r['completed_lines'],300);self.assertEqual(client.submissions,3);self.assertEqual(len(Path(r['job_manifest']).read_text().splitlines()),3);self.assertEqual(p.read_text(),raw);self.assertEqual(len(out.read_text().splitlines()),300)
   with out.open('ab') as f:f.write(b'uncommitted tail')
   process(client,p,out,'json.validate.v1',window=3);self.assertEqual(len(out.read_text().splitlines()),300);self.assertEqual(client.submissions,3)
 def test_refuses_source_overwrite_and_changed_input(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'source.jsonl';p.write_text('{}\n');client=FakeClient()
   with self.assertRaises(ValueError):process(client,p,p,'json.validate.v1')
   out=Path(d)/'out.jsonl';process(client,p,out,'json.validate.v1');p.write_text('{"changed":true}\n')
   with self.assertRaises(ValueError):process(client,p,out,'json.validate.v1')
