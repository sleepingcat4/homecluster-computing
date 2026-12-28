import contextlib,hashlib,hmac,json,os,re,secrets,shutil,sqlite3,threading,time
from pathlib import Path
from typing import Any,Literal
from fastapi import FastAPI,HTTPException,Request,Header
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel,ConfigDict,Field,model_validator
from operations import OPS,compute,valid_shape
from notice import NOTICE,VERSION,LEGACY_VERSION
from features import FeatureStore,Heartbeat,install_routes

class Strict(BaseModel):model_config=ConfigDict(extra='forbid')
class Join(Strict):
 consent_version:str;accept_notice:bool;authorised_device:bool;minutes:Literal[1,5,15,30,60]=15;duty:Literal[10,25,50]=25;grant:str|None=None;client_kind:Literal['browser','native']='browser';share_metrics:bool=False;allow_transfer:bool=False;data_mb:Literal[5,20,50]=5
class Submit(Strict):
 operation:Literal['text.normalize.v1','text.sha256.v1','json.validate.v1','transfer.roundtrip.v1'];label:str=Field(default='',max_length=80);idempotency_key:str|None=Field(default=None,min_length=8,max_length=64);records:list[str]=Field(min_length=1,max_length=128);replicas:Literal[1,2]=2;data_classification:Literal['public','authorised_for_volunteers']
 @model_validator(mode='after')
 def sizes(self):
  try:amount=sum(len(s.encode('utf-8')) for s in self.records)
  except UnicodeError:raise ValueError('Valid UTF-8 text required')
  if any(len(s)>8192 for s in self.records) or amount>256*1024:raise ValueError('Use chunks of at most 128 records, 8192 characters each and 256 KiB combined')
  return self
class Result(Strict):job_id:str;lease_token:str;results:list[Any]=Field(max_length=128);elapsed_ms:float=Field(ge=0,le=120000)
def hashed(value):return hashlib.sha256(value.encode()).hexdigest()
def canonical(value):return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'))

class Store(FeatureStore):
 def __init__(self,path):
  self.path=Path(path);self.path.parent.mkdir(parents=True,exist_ok=True);self.lock=threading.RLock()
  with self.db() as db:db.executescript('''
  PRAGMA journal_mode=WAL;
  CREATE TABLE IF NOT EXISTS chats(id INTEGER PRIMARY KEY,version TEXT,accepted REAL,withdrawn REAL);
  CREATE TABLE IF NOT EXISTS grants(hash TEXT PRIMARY KEY,chat_id INTEGER,expires REAL);
  CREATE TABLE IF NOT EXISTS devices(id TEXT PRIMARY KEY,token_hash TEXT UNIQUE,chat_id INTEGER,version TEXT,created REAL,expires REAL,last_seen REAL,revoked INTEGER DEFAULT 0,duty INTEGER,strikes INTEGER DEFAULT 0,draining INTEGER DEFAULT 0);
  CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY,operation TEXT,records TEXT,classification TEXT,replicas INTEGER,state TEXT DEFAULT 'queued',created REAL,result TEXT,verification TEXT);
  CREATE TABLE IF NOT EXISTS attempts(job_id TEXT,device_id TEXT,nonce_hash TEXT,expires REAL,status TEXT,digest TEXT,result TEXT,elapsed_ms REAL,PRIMARY KEY(job_id,device_id));
  CREATE INDEX IF NOT EXISTS jobs_state ON jobs(state,created);
  CREATE INDEX IF NOT EXISTS attempts_device ON attempts(device_id,status);
  CREATE TABLE IF NOT EXISTS bot_state(key TEXT PRIMARY KEY,value TEXT);
  ''')
  with self.db() as db:
   db.execute('BEGIN IMMEDIATE')
   if 'draining' not in [r[1] for r in db.execute('pragma table_info(devices)')]:db.execute('alter table devices add column draining INTEGER DEFAULT 0')
   self.features_schema(db)
 @contextlib.contextmanager
 def db(self):
  with self.lock:
   db=sqlite3.connect(self.path,timeout=10);db.row_factory=sqlite3.Row
   try:
    with db:yield db
   finally:db.close()
 def prune(self,db):
  now=time.time();db.execute("update attempts set status='expired' where status='leased' and expires<?",(now,));db.execute('delete from grants where expires<?',(now,));db.execute('delete from devices where expires<?',(now-30*86400,));db.execute('delete from chats where accepted<?',(now-30*86400,));db.execute('delete from attempts where job_id in(select id from jobs where created<?)',(now-30*86400,));db.execute('delete from jobs where created<?',(now-30*86400,))
 def grant(self,chat_id):
  token=secrets.token_urlsafe(32)
  with self.db() as db:
   self.prune(db);db.execute('insert or replace into chats values(?,?,?,NULL)',(chat_id,VERSION,time.time()));db.execute('insert into grants values(?,?,?)',(hashed(token),chat_id,time.time()+600))
  return token
 def withdraw_chat(self,chat_id):
  with self.db() as db:
   db.execute('update chats set withdrawn=? where id=?',(time.time(),chat_id));db.execute('delete from grants where chat_id=?',(chat_id,));db.execute("update attempts set status='abandoned' where status='leased' and device_id in(select id from devices where chat_id=?)",(chat_id,));db.execute('update devices set revoked=1 where chat_id=?',(chat_id,))
 def join(self,data):
  if not data.accept_notice or not data.authorised_device or data.consent_version!=VERSION:raise HTTPException(400,'Current notice and device-owner authorisation must be accepted')
  now=time.time();token=secrets.token_urlsafe(32);ident=secrets.token_hex(16)
  with self.db() as db:
   self.prune(db);chat=None
   if data.grant:
    row=db.execute('select * from grants where hash=? and expires>?',(hashed(data.grant),now)).fetchone()
    if not row:raise HTTPException(400,'Join link expired or already used; open the bot again')
    chat=row['chat_id'];db.execute('delete from grants where hash=?',(hashed(data.grant),))
   if db.execute('select count(*) from devices where expires>? and revoked=0',(now,)).fetchone()[0]>=10000:raise HTTPException(503,'Cluster registration capacity reached')
   db.execute('insert into devices(id,token_hash,chat_id,version,created,expires,last_seen,duty) values(?,?,?,?,?,?,?,?)',(ident,hashed(token),chat,VERSION,now,now+data.minutes*60,now,data.duty))
   db.execute('update devices set client_kind=?,share_metrics=?,allow_transfer=?,byte_limit=? where id=?',(data.client_kind,int(data.share_metrics),int(data.allow_transfer),data.data_mb*1024**2,ident))
  return {'device_id':ident,'token':token,'expires_at':now+data.minutes*60,'consent_version':VERSION,'lease_seconds':120}
 def device(self,db,token,active=True):
  row=db.execute('select * from devices where token_hash=?',(hashed(token or ''),)).fetchone()
  if not row or (active and (row['revoked'] or row['expires']<time.time() or row['version'] not in (VERSION,LEGACY_VERSION))):raise HTTPException(401,'Session expired or withdrawn; start a new consented session')
  return row
 def leave(self,token):
  with self.db() as db:
   d=self.device(db,token,False);db.execute('update devices set revoked=1 where id=?',(d['id'],));db.execute("update attempts set status='abandoned' where device_id=? and status='leased'",(d['id'],))
  return {'withdrawn':True}
 def resume(self,token):
  with self.db() as db:
   d=self.device(db,token);db.execute('update devices set draining=0,last_seen=? where id=?',(time.time(),d['id']))
  return {'ready':True}
 def drain(self,token):
  with self.db() as db:
   d=self.device(db,token);db.execute('update devices set draining=1 where id=?',(d['id'],))
  return {'draining':True}
 def beat(self,token,metrics=None):
  with self.db() as db:
   d=self.device(db,token);db.execute('update devices set last_seen=? where id=?',(time.time(),d['id']))
   if d['share_metrics'] and d['version']==VERSION and metrics:
    values=metrics.model_dump(exclude_none=True)
    if d['client_kind']=='browser':values={k:v for k,v in values.items() if k=='browser_heap_bytes'}
    db.execute('insert or replace into telemetry values(?,?,?)',(d['id'],canonical(values),time.time()))
  return {'active':True,'expires_at':d['expires']}
 def enqueue(self,data,allow_transfer=False):
  if data.operation=='transfer.roundtrip.v1' and not allow_transfer:raise HTTPException(400,'Use the bounded transfer endpoint')
  ident=hashed('job:'+data.idempotency_key)[:32] if data.idempotency_key else secrets.token_hex(16)
  with self.db() as db:
   self.prune(db)
   existing=db.execute('select * from jobs where id=?',(ident,)).fetchone()
   if existing:
    if existing['operation']!=data.operation or existing['records']!=canonical(data.records) or existing['replicas']!=data.replicas or existing['classification']!=data.data_classification:raise HTTPException(409,'Idempotency key reused for different inputs')
    return {'id':ident,'state':existing['state'],'replicas':existing['replicas']}
   if db.execute("select count(*) from jobs where state='queued'").fetchone()[0]>=1000:raise HTTPException(429,'Queue full; submit smaller batches after earlier jobs complete')
   if shutil.disk_usage(self.path.parent).free<2*1024**3:raise HTTPException(503,'Coordinator storage reserve reached')
   db.execute('insert into jobs(id,operation,records,classification,replicas,created) values(?,?,?,?,?,?)',(ident,data.operation,canonical(data.records),data.data_classification,data.replicas,time.time()))
   db.execute('update jobs set label=? where id=?',(' '.join(data.label.split()),ident))
  return {'id':ident,'state':'queued','replicas':data.replicas}
 def lease(self,token):
  now=time.time()
  with self.db() as db:
   self.prune(db);d=self.device(db,token);db.execute('update devices set last_seen=? where id=?',(now,d['id']))
   if d['draining']:return {'job':None}
   if db.execute("select 1 from attempts where device_id=? and status='leased'",(d['id'],)).fetchone():raise HTTPException(409,'One active job per device')
   jobs=db.execute("select * from jobs j where state='queued' and (operation!='transfer.roundtrip.v1' or ?=1) and not exists(select 1 from attempts a where a.job_id=j.id and a.device_id=? and a.status in ('leased','submitted')) and (select count(*) from attempts a where a.job_id=j.id and a.status in ('leased','submitted'))<j.replicas order by created limit 20",(int(d['allow_transfer'] and d['version']==VERSION),d['id'])).fetchall()
   job=None
   for candidate in jobs:
    estimated=len(candidate['records'].encode())+512*1024
    if candidate['operation']=='transfer.roundtrip.v1':estimated+=2*json.loads(json.loads(candidate['records'])[0])['length']
    if d['bytes_down']+d['bytes_up']+estimated<=d['byte_limit']:job=candidate;break
   if jobs and not job:
    db.execute('update devices set draining=2 where id=?',(d['id'],));return {'job':None,'reason':'data_budget'}
   if not job:return {'job':None}
   db.execute('update devices set bytes_down=bytes_down+? where id=?',(len(job['records'].encode()),d['id']))
   nonce=secrets.token_urlsafe(24);db.execute("insert or replace into attempts(job_id,device_id,nonce_hash,expires,status) values(?,?,?,?,'leased')",(job['id'],d['id'],hashed(nonce),now+120))
   return {'job':{'id':job['id'],'operation':job['operation'],'label':job['label'],'records':json.loads(job['records']),'lease_token':nonce,'expires_at':now+120}}
 def abandon(self,token):
  with self.db() as db:
   d=self.device(db,token,False);db.execute('update devices set draining=2 where id=?',(d['id'],));db.execute("update attempts set status='abandoned' where device_id=? and status='leased'",(d['id'],))
  return {'ok':True}
 def complete(self,token,data):
  encoded=canonical(data.results)
  if len(encoded.encode())>512*1024:raise HTTPException(413,'Result too large')
  digest=hashed(encoded)
  with self.db() as db:
   d=self.device(db,token);job=db.execute('select * from jobs where id=?',(data.job_id,)).fetchone();a=db.execute('select * from attempts where job_id=? and device_id=?',(data.job_id,d['id'])).fetchone()
   if not job or not a or not hmac.compare_digest(a['nonce_hash'],hashed(data.lease_token)):raise HTTPException(403,'Invalid lease')
   if a['status']=='submitted' and a['digest']==digest:return {'accepted':True,'state':job['state']}
   if job['state']!='queued' or a['status']!='leased' or a['expires']<time.time():raise HTTPException(409,'Lease no longer active')
   if job['operation']=='transfer.roundtrip.v1':self.transfer_proof(db,data.job_id,d['id'])
   if d['bytes_down']+d['bytes_up']+len(encoded.encode())>d['byte_limit']:raise HTTPException(429,'Session payload budget reached')
   records=json.loads(job['records']);good=len(records)==len(data.results) and all(valid_shape(job['operation'],s,r) for s,r in zip(records,data.results))
   if good:
    samples=secrets.SystemRandom().sample(range(len(records)),min(8,len(records)));good=all(compute(job['operation'],records[i])==data.results[i] for i in samples)
   if not good:
    db.execute("update attempts set status='invalid' where job_id=? and device_id=?",(data.job_id,d['id']));db.execute('update devices set strikes=strikes+1,revoked=case when strikes>=2 then 1 else revoked end where id=?',(d['id'],));db.commit();raise HTTPException(422,'Result validation failed')
   db.execute('update devices set bytes_up=bytes_up+? where id=?',(len(encoded.encode()),d['id']))
   db.execute("update attempts set status='submitted',digest=?,result=?,elapsed_ms=? where job_id=? and device_id=?",(digest,encoded,data.elapsed_ms,data.job_id,d['id']))
   reports=db.execute("select digest,result from attempts where job_id=? and status='submitted'",(data.job_id,)).fetchall()
   if len(reports)>=job['replicas']:
    state='completed' if len({r['digest'] for r in reports})==1 else 'disputed';db.execute('update jobs set state=?,result=?,verification=? where id=?',(state,encoded if state=='completed' else None,'replicated_and_spot_checked' if job['replicas']==2 else 'spot_checked',data.job_id))
   return {'accepted':True,'state':db.execute('select state from jobs where id=?',(data.job_id,)).fetchone()[0]}
 def stats(self):
  with self.db() as db:
   self.prune(db);return {'online_devices':db.execute('select count(*) from devices where revoked=0 and expires>? and last_seen>?',(time.time(),time.time()-45)).fetchone()[0],'available_devices':db.execute('select count(*) from devices where revoked=0 and draining=0 and expires>? and last_seen>?',(time.time(),time.time()-45)).fetchone()[0],'jobs':dict(db.execute('select state,count(*) from jobs group by state')),'operations':list(OPS)}
 def job(self,ident):
  with self.db() as db:
   r=db.execute('select id,operation,label,replicas,state,created,result,verification from jobs where id=?',(ident,)).fetchone()
   if not r:raise HTTPException(404,'Unknown job')
   result=dict(r);result['result']=json.loads(result['result']) if result['result'] else None;return result

def create_app(path,admin_key):
 if len(admin_key)<32:raise RuntimeError('A strong ADMIN_API_KEY is required')
 app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None);store=Store(path);app.state.store=store;rates={};rate_lock=threading.Lock()
 @app.middleware('http')
 async def boundary(request,call_next):
  if request.method in ('POST','PUT'):
   raw=await request.body()
   if len(raw)>600*1024:from fastapi.responses import JSONResponse;return JSONResponse({'detail':'Request too large'},status_code=413)
  response=await call_next(request);response.headers['X-Content-Type-Options']='nosniff';response.headers['Referrer-Policy']='no-referrer';response.headers['Permissions-Policy']='camera=(), microphone=(), geolocation=()';response.headers['Content-Security-Policy']="default-src 'self'; script-src 'self'; style-src 'self'; worker-src 'self'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'self' https://web.telegram.org https://*.telegram.org; base-uri 'none'; form-action 'none'";response.headers['Cache-Control']='no-store' if '/api/' in request.url.path else 'no-cache';return response
 def owner(auth):
  if not hmac.compare_digest((auth or '').encode(), ('Bearer '+admin_key).encode()):raise HTTPException(401,'Administrator API key required')
 def worker(auth):
  if not auth or not auth.startswith('Bearer '):raise HTTPException(401,'Worker session required')
  return auth[7:]
 @app.get('/health')
 def health():return {'ok':True,'notice_version':VERSION,'revision':os.environ.get('APP_REVISION','development')}
 @app.get('/api/v1/notice')
 def notice():return {'version':VERSION,'text':NOTICE,'operations':OPS}
 @app.get('/api/v1/stats')
 def stats():return store.stats()
 @app.post('/api/v1/join')
 def join(data:Join,request:Request):
  # nginx sets the trusted client header; direct API binds only to loopback.
  ip=request.headers.get('x-real-ip') or (request.client.host if request.client else 'unknown');now=time.time()
  with rate_lock:
   bucket=[n for n in rates.get(ip,[]) if n>now-3600]
   if len(bucket)>=60:raise HTTPException(429,'Registration limit reached; try later')
   rates[ip]=bucket+[now]
   if len(rates)>10000:rates.clear()
  return store.join(data)
 @app.post('/api/v1/device/resume')
 def resume(authorization:str|None=Header(default=None)):return store.resume(worker(authorization))
 @app.post('/api/v1/device/drain')
 def drain(authorization:str|None=Header(default=None)):return store.drain(worker(authorization))
 @app.post('/api/v1/device/heartbeat')
 def beat(data:Heartbeat|None=None,authorization:str|None=Header(default=None)):return store.beat(worker(authorization),data)
 @app.post('/api/v1/device/leave')
 def leave(authorization:str|None=Header(default=None)):return store.leave(worker(authorization))
 @app.post('/api/v1/device/abandon')
 def abandon(authorization:str|None=Header(default=None)):return store.abandon(worker(authorization))
 @app.post('/api/v1/device/lease')
 def lease(authorization:str|None=Header(default=None)):return store.lease(worker(authorization))
 @app.post('/api/v1/device/result')
 def result(data:Result,authorization:str|None=Header(default=None)):return store.complete(worker(authorization),data)
 @app.post('/api/v1/admin/jobs')
 def submit(data:Submit,authorization:str|None=Header(default=None)):owner(authorization);return store.enqueue(data)
 @app.get('/api/v1/admin/jobs')
 def jobs(authorization:str|None=Header(default=None)):
  owner(authorization)
  with store.db() as db:return {'jobs':[dict(r) for r in db.execute('select id,operation,label,state,replicas,created from jobs order by created desc limit 100')]}
 @app.get('/api/v1/admin/jobs/{ident}/attempts')
 def attempts(ident:str,authorization:str|None=Header(default=None)):
  owner(authorization)
  with store.db() as db:
   rows=[dict(r) for r in db.execute('select status,digest,result,elapsed_ms from attempts where job_id=?',(ident,))]
   for r in rows:r['result']=json.loads(r['result']) if r['result'] else None
  return {'attempts':rows}
 @app.get('/api/v1/admin/jobs/{ident}')
 def job(ident:str,authorization:str|None=Header(default=None)):owner(authorization);return store.job(ident)
 @app.delete('/api/v1/admin/jobs/{ident}')
 def delete(ident:str,authorization:str|None=Header(default=None)):
  owner(authorization)
  with store.db() as db:
   for row in db.execute('select path from transfers where job_id=?',(ident,)):
    p=Path(row['path'])
    if p.parent==store.file_root:p.unlink(missing_ok=True)
   db.execute('delete from transfers where job_id=?',(ident,));db.execute('delete from attempts where job_id=?',(ident,));db.execute('delete from jobs where id=?',(ident,))
  return {'deleted':True}
 install_routes(app,store,owner,worker)
 @app.get('/')
 def index():return FileResponse(Path(__file__).parent/'static/index.html')
 app.mount('/static',StaticFiles(directory=Path(__file__).parent/'static'),name='static')
 return app
