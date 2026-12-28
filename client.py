"""Owner API client. Keys are read from the environment, never command-line arguments."""
import argparse,json,os,time
from pathlib import Path
import requests
class Client:
 def __init__(self,url=None,key=None):
  self.url=(url or os.environ.get('HOMECLUSTER_URL','https://compute.sleeping-ai.com/')).rstrip('/');self.session=requests.Session();self.session.headers['Authorization']='Bearer '+(key or os.environ['HOMECLUSTER_API_KEY']);self.session.headers['Content-Type']='application/json'
 def submit(self,operation,records,replicas=2,classification='public',label='',idempotency_key=None):
  r=self.session.post(self.url+'/api/v1/admin/jobs',data=json.dumps({'operation':operation,'records':records,'replicas':replicas,'data_classification':classification,'label':label,'idempotency_key':idempotency_key},ensure_ascii=False).encode('utf-8'),timeout=30);r.raise_for_status();return r.json()
 def upload_file(self,path,classification='public',ident=None):
  import hashlib
  path=Path(path);h=hashlib.sha256()
  with path.open('rb') as f:
   for block in iter(lambda:f.read(256*1024),b''):h.update(block)
  if ident:
   r=self.session.get(self.url+'/api/v1/admin/files/'+ident,timeout=30);r.raise_for_status();meta=r.json()
   if meta['sha256']!=h.hexdigest() or meta['size']!=path.stat().st_size:raise ValueError('Resume file differs from source')
   if meta['status']=='ready':return {'id':ident,'ready':True}
   offset=meta['received']
  else:
   r=self.session.post(self.url+'/api/v1/admin/files',json={'name':path.name,'size':path.stat().st_size,'sha256':h.hexdigest(),'data_classification':classification},timeout=30);r.raise_for_status();ident=r.json()['id'];offset=0
  with path.open('rb') as f:
   f.seek(offset)
   for block in iter(lambda:f.read(256*1024),b''):
    r=self.session.put(self.url+'/api/v1/admin/files/'+ident+'/chunks',headers={'X-Offset':str(offset),'Content-Type':'application/octet-stream'},data=block,timeout=30);r.raise_for_status();offset+=len(block)
  r=self.session.post(self.url+'/api/v1/admin/files/'+ident+'/finish',json={},timeout=60);r.raise_for_status();return r.json()
 def transfer(self,file_id,offset,length,replicas=2):
  r=self.session.post(self.url+'/api/v1/admin/transfers',json={'file_id':file_id,'offset':offset,'length':length,'replicas':replicas},timeout=30);r.raise_for_status();return r.json()
 def download_artifact(self,ident,path):
  path=Path(path)
  with self.session.get(self.url+'/api/v1/admin/jobs/'+ident+'/artifact',stream=True,timeout=30) as r:
   r.raise_for_status()
   with path.open('wb') as out:
    for block in r.iter_content(256*1024):out.write(block)
  return path
 def process_jsonl(self,source,output,operation='json.validate.v1',replicas=2,classification='public',window=4,timeout=3600):
  from jsonl_client import process
  return process(self,source,output,operation,replicas,classification,window,timeout)
 def result(self,ident):
  r=self.session.get(self.url+'/api/v1/admin/jobs/'+ident,timeout=30);r.raise_for_status();return r.json()
 def wait(self,ident,timeout=3600):
  end=time.time()+timeout
  while time.time()<end:
   job=self.result(ident)
   if job['state'] in ('completed','disputed'):return job
   time.sleep(3)
  raise TimeoutError('No completed agreement before timeout; volunteers may be offline')
def main():
 p=argparse.ArgumentParser();p.add_argument('action',choices=['submit','result','wait','process-jsonl','upload-file','transfer','artifact']);p.add_argument('--operation',choices=['text.normalize.v1','text.sha256.v1','json.validate.v1']);p.add_argument('--file',type=Path);p.add_argument('--id');p.add_argument('--replicas',type=int,choices=[1,2],default=2);p.add_argument('--output',type=Path);p.add_argument('--offset',type=int,default=0);p.add_argument('--length',type=int);p.add_argument('--window',type=int,default=4);p.add_argument('--classification',choices=['public','authorised_for_volunteers'],default='public');a=p.parse_args();client=Client()
 if a.action=='process-jsonl':
  if not a.file or not a.output:p.error('--file and --output required')
  result=client.process_jsonl(a.file,a.output,a.operation or 'json.validate.v1',a.replicas,a.classification,a.window)
 elif a.action=='upload-file':
  if not a.file:p.error('--file required')
  result=client.upload_file(a.file,a.classification,a.id)
 elif a.action=='transfer':
  if not a.id or not a.length:p.error('--id FILE_ID and --length required')
  result=client.transfer(a.id,a.offset,a.length,a.replicas)
 elif a.action=='artifact':
  if not a.id or not a.output:p.error('--id JOB_ID and --output required')
  result={'output':str(client.download_artifact(a.id,a.output))}
 elif a.action=='submit':
  if not a.file or not a.operation:p.error('--file and --operation required; file must contain a JSON array of strings')
  data=json.loads(a.file.read_text());result=client.submit(a.operation,data,a.replicas,a.classification)
 elif a.action=='wait':
  if not a.id:p.error('--id is required')
  result=client.wait(a.id)
 else:
  if not a.id:p.error('--id is required')
  result=client.result(a.id)
 print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
