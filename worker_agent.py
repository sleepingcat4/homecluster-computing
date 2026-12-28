"""Optional foreground desktop worker; no remote-code execution or automatic installation."""
import argparse,time,sys,json
import requests
from operations import compute
from notice import NOTICE,VERSION

def main():
 p=argparse.ArgumentParser();p.add_argument('--url',default='https://compute.sleeping-ai.com/');p.add_argument('--minutes',type=int,choices=[1,5,15,30,60],default=15);p.add_argument('--duty',type=int,choices=[10,25,50],default=25);a=p.parse_args()
 print(NOTICE+'\n\nSession: '+str(a.minutes)+' minutes; approximate duty: '+str(a.duty)+'%.')
 if input('If you own or are authorised to use this device, type AGREE to start: ').strip()!='AGREE':print('No work started.');return
 base=a.url.rstrip('/')+'/api/v1/';s=requests.Session();r=s.post(base+'join',json={'consent_version':VERSION,'accept_notice':True,'authorised_device':True,'minutes':a.minutes,'duty':a.duty},timeout=20);r.raise_for_status();session=r.json();s.headers['Authorization']='Bearer '+session['token'];end=time.monotonic()+a.minutes*60
 try:
  while time.monotonic()<end:
   s.post(base+'device/heartbeat',json={},timeout=20).raise_for_status();r=s.post(base+'device/lease',json={},timeout=20,stream=True);r.raise_for_status();parts=[];size=0
   for block in r.iter_content(64*1024):
    size+=len(block)
    if size>1024*1024:raise ValueError('Assignment exceeds local download limit')
    parts.append(block)
   job=json.loads(b''.join(parts))['job']
   if not job:time.sleep(min(4,max(0,end-time.monotonic())));continue
   if job.get('operation') not in ('text.normalize.v1','text.sha256.v1','json.validate.v1') or not isinstance(job.get('records'),list) or len(job['records'])>128 or any(not isinstance(x,str) or len(x)>8192 for x in job['records']) or sum(len(x.encode('utf-8')) for x in job['records'])>256*1024:raise ValueError('Assignment exceeds approved operation or data bounds')
   begin=time.monotonic();results=[compute(job['operation'],text) for text in job['records']];elapsed=(time.monotonic()-begin)*1000
   r=s.post(base+'device/result',data=json.dumps({'job_id':job['id'],'lease_token':job['lease_token'],'results':results,'elapsed_ms':elapsed},ensure_ascii=False).encode('utf-8'),headers={'Content-Type':'application/json'},timeout=20);r.raise_for_status();print('Returned job:',job['id'],'·',r.json()['state']);time.sleep(min(max(1,elapsed/1000*(100/a.duty-1)),max(0,end-time.monotonic())))
 except KeyboardInterrupt:print('\nStopping.')
 finally:
  try:s.post(base+'device/leave',json={},timeout=10).raise_for_status()
  except requests.RequestException:pass
  s.close()
if __name__=='__main__':main()
