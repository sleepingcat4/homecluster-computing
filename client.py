"""Owner API client. Keys are read from the environment, never command-line arguments."""
import argparse,json,os,time
from pathlib import Path
import requests
class Client:
 def __init__(self,url=None,key=None):
  self.url=(url or os.environ.get('HOMECLUSTER_URL','https://compute.sleeping-ai.com/')).rstrip('/');self.session=requests.Session();self.session.headers['Authorization']='Bearer '+(key or os.environ['HOMECLUSTER_API_KEY']);self.session.headers['Content-Type']='application/json'
 def submit(self,operation,records,replicas=2,classification='public'):
  r=self.session.post(self.url+'/api/v1/admin/jobs',data=json.dumps({'operation':operation,'records':records,'replicas':replicas,'data_classification':classification},ensure_ascii=False).encode('utf-8'),timeout=30);r.raise_for_status();return r.json()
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
 p=argparse.ArgumentParser();p.add_argument('action',choices=['submit','result','wait']);p.add_argument('--operation',choices=['text.normalize.v1','text.sha256.v1','json.validate.v1']);p.add_argument('--file',type=Path);p.add_argument('--id');p.add_argument('--replicas',type=int,choices=[1,2],default=2);p.add_argument('--classification',choices=['public','authorised_for_volunteers'],default='public');a=p.parse_args();client=Client()
 if a.action=='submit':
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
