"""Optional real-browser/native-agent integration test with synthetic local inputs."""
import hashlib,json,os,signal,socket,sqlite3,subprocess,tempfile,time
from pathlib import Path
import requests
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1];KEY='extended-test-owner-key-not-used-in-production'
def main():
 with tempfile.TemporaryDirectory() as d:
  temp=Path(d);sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1];sock.close();url=f'http://127.0.0.1:{port}';env={**os.environ,'ADMIN_API_KEY':KEY,'STATE_DB':str(temp/'state.sqlite3')};python=str(ROOT/'.venv/bin/python');api=subprocess.Popen([python,'-m','uvicorn','api:app','--host','127.0.0.1','--port',str(port),'--no-access-log'],cwd=ROOT,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL);agent=None
  def request(method,path,**kwargs):
   r=requests.request(method,url+'/api/v1/'+path,headers={'Authorization':'Bearer '+KEY,**kwargs.pop('headers',{})},timeout=20,**kwargs);r.raise_for_status();return r
  def wait(ident):
   for _ in range(120):
    result=request('GET','admin/jobs/'+ident).json()
    if result['state']=='completed':return result
    time.sleep(.2)
   raise AssertionError('Job did not complete')
  try:
   for _ in range(50):
    try:
     if requests.get(url+'/health',timeout=1).ok:break
    except requests.RequestException:pass
    time.sleep(.2)
   data=b'owner supplied synthetic transfer\n'*200;ident=request('POST','admin/files',json={'name':'test.jsonl','size':len(data),'sha256':hashlib.sha256(data).hexdigest(),'data_classification':'public'}).json()['id'];request('PUT','admin/files/'+ident+'/chunks',headers={'X-Offset':'0','Content-Type':'application/octet-stream'},data=data);request('POST','admin/files/'+ident+'/finish',json={})
   job=request('POST','admin/transfers',json={'file_id':ident,'offset':0,'length':len(data),'replicas':1}).json()['id']
   agent=subprocess.Popen([python,'worker_agent.py','--url',url,'--minutes','1','--share-metrics','--allow-transfers'],cwd=ROOT,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,text=True);agent.stdin.write('AGREE\n');agent.stdin.flush();agent.stdin.close();wait(job);assert request('GET','admin/jobs/'+job+'/artifact').content==data
   for _ in range(60):
    with sqlite3.connect(temp/'state.sqlite3') as db:r=db.execute('select payload from telemetry limit 1').fetchone()
    if r:break
    time.sleep(.2)
   assert r;metrics=json.loads(r[0]);assert metrics['process_rss_bytes']>0 and metrics['process_cpu_percent']>=0
   agent.send_signal(signal.SIGINT);agent.wait(timeout=15);agent=None
   with sync_playwright() as pw:
    browser=pw.chromium.launch(channel='chrome',headless=True);page=browser.new_page(viewport={'width':390,'height':844},is_mobile=True,has_touch=True);page.goto(url+'/')
    for _ in range(100):
     if 'VOLUNTARY' in (page.locator('#notice').text_content() or ''):break
     time.sleep(.1)
    page.locator('#accept').check();page.locator('#authorised').check();page.locator('#transfers').check();page.locator('#start').click()
    job=request('POST','admin/transfers',json={'file_id':ident,'offset':0,'length':len(data),'replicas':1}).json()['id'];wait(job);assert request('GET','admin/jobs/'+job+'/artifact').content==data
    source=temp/'source.jsonl';source.write_text(''.join(json.dumps({'n':n})+'\n' for n in range(260)));out=temp/'result.jsonl'
    p=subprocess.run([python,'client.py','process-jsonl','--file',str(source),'--output',str(out),'--replicas','1','--window','2'],cwd=ROOT,env={**os.environ,'HOMECLUSTER_URL':url,'HOMECLUSTER_API_KEY':KEY},capture_output=True,text=True,timeout=60)
    assert p.returncode==0,p.stderr;rows=[json.loads(line) for line in out.read_text().splitlines()];assert len(rows)==260 and all(r=={'valid':True,'kind':'object'} for r in rows)
    page.locator('#leave').click();browser.close()
   print('Extended smoke passed: real native process metrics, native+mobile verified transfers, 260 JSONL rows, ordered owner export')
  finally:
   if agent and agent.poll() is None:agent.send_signal(signal.SIGINT);agent.wait(timeout=15)
   api.terminate();api.wait(timeout=10)
if __name__=='__main__':main()
