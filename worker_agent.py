"""Explicit, foreground native worker with optional own-process telemetry."""
import argparse,hashlib,json,re,threading,time
import requests
from operations import compute,OPS
from notice import NOTICE,VERSION

def main():
 p=argparse.ArgumentParser();p.add_argument('--url',default='https://compute.sleeping-ai.com/');p.add_argument('--minutes',type=int,choices=[1,5,15,30,60],default=15);p.add_argument('--duty',type=int,choices=[10,25,50],default=25);p.add_argument('--data-mb',type=int,choices=[5,20,50],default=5);p.add_argument('--share-metrics',action='store_true');p.add_argument('--allow-transfers',action='store_true');p.add_argument('--link-telegram',action='store_true');a=p.parse_args()
 print(NOTICE+f'\n\nSession: {a.minutes} minutes; duty target {a.duty}%; payload budget {a.data_mb} MiB.\nTransfers: {a.allow_transfers}; optional process metrics: {a.share_metrics}.')
 if input('If authorised to use this device, type AGREE to start: ').strip()!='AGREE':print('No work started.');return
 base=a.url.rstrip('/')+'/api/v1/';s=requests.Session();s.headers['Content-Type']='application/json'
 def post(path,data):
  r=s.post(base+path,data=json.dumps(data,ensure_ascii=False).encode(),timeout=20,allow_redirects=False);r.raise_for_status()
  if r.status_code!=200:raise RuntimeError('Coordinator redirect refused')
  return r.json()
 session=post('join',{'consent_version':VERSION,'accept_notice':True,'authorised_device':True,'minutes':a.minutes,'duty':a.duty,'client_kind':'native','share_metrics':a.share_metrics,'allow_transfer':a.allow_transfers,'data_mb':a.data_mb});s.headers['Authorization']='Bearer '+session['token'];end=time.monotonic()+a.minutes*60;stop=threading.Event()
 def telemetry():
  client=requests.Session();client.headers.update({'Authorization':'Bearer '+session['token'],'Content-Type':'application/json'});process=None
  if a.share_metrics:
   import psutil
   process=psutil.Process();process.cpu_percent(None)
  while not stop.wait(5):
   try:
    body={'process_cpu_percent':process.cpu_percent(None),'process_rss_bytes':process.memory_info().rss} if process else {}
    r=client.post(base+'device/heartbeat',json=body,timeout=10,allow_redirects=False)
    if r.status_code==401:stop.set()
   except requests.RequestException:pass
  client.close()
 thread=threading.Thread(target=telemetry,daemon=True);thread.start()
 try:
  if a.link_telegram:
   link=post('device/link',{});print('Confirm this one-use device link within five minutes:\nhttps://t.me/computecluster_bot?start=link_'+link['code'])
  while time.monotonic()<end and not stop.is_set():
   r=s.post(base+'device/lease',json={},timeout=20,stream=True,allow_redirects=False);r.raise_for_status();parts=[];size=0
   for block in r.iter_content(64*1024):
    size+=len(block)
    if size>1024*1024:raise ValueError('Assignment exceeds local download limit')
    parts.append(block)
   reply=json.loads(b''.join(parts));job=reply['job']
   if reply.get('reason')=='data_budget':print('Payload budget reached.');break
   if not job:stop.wait(min(4,max(0,end-time.monotonic())));continue
   if job.get('operation') not in OPS or not isinstance(job.get('records'),list) or len(job['records'])>128 or any(not isinstance(x,str) or len(x)>8192 for x in job['records']) or sum(len(x.encode('utf-8')) for x in job['records'])>256*1024:raise ValueError('Assignment outside approved bounds')
   begin=time.monotonic()
   if job['operation']=='transfer.roundtrip.v1':
    if not a.allow_transfers or not re.fullmatch('[a-f0-9]{32}',job['id']):raise ValueError('Transfer not opted in')
    spec=json.loads(job['records'][0]);length=spec['length']
    if type(length) is not int or not 1<=length<=256*1024:raise ValueError('Transfer bounds')
    path=base+'device/transfers/'+job['id'];headers={'X-Lease-Token':job['lease_token']};chunks=[];count=0
    with s.get(path,headers=headers,stream=True,timeout=20,allow_redirects=False) as download:
     if download.status_code!=200:raise RuntimeError('Assigned download unavailable')
     for block in download.iter_content(64*1024):
      count+=len(block)
      if count>length:raise ValueError('Transfer length exceeded')
      chunks.append(block)
    data=b''.join(chunks)
    if len(data)!=length or hashlib.sha256(data).hexdigest()!=spec['expected']['sha256']:raise ValueError('Transfer integrity mismatch')
    upload=s.post(path,headers={**headers,'Content-Type':'application/octet-stream'},data=data,timeout=20,allow_redirects=False);upload.raise_for_status()
    if upload.status_code!=200 or upload.json()!=spec['expected']:raise ValueError('Upload receipt mismatch')
    results=[upload.json()]
   else:results=[compute(job['operation'],text) for text in job['records']]
   elapsed=(time.monotonic()-begin)*1000;reply=post('device/result',{'job_id':job['id'],'lease_token':job['lease_token'],'results':results,'elapsed_ms':elapsed});print('Returned job:',job.get('label') or job['id'],'·',reply['state']);stop.wait(min(max(1,elapsed/1000*(100/a.duty-1)),max(0,end-time.monotonic())))
 except KeyboardInterrupt:print('\nStopping.')
 finally:
  stop.set();thread.join(timeout=2)
  try:post('device/leave',{})
  except requests.RequestException:pass
  s.close()
if __name__=='__main__':main()
