"""Private contributor reports and bounded transfers of owner-provided files."""
import hashlib,hmac,json,os,re,secrets,time
from pathlib import Path
from fastapi import HTTPException,Request,Header
from fastapi.responses import FileResponse,Response
from pydantic import BaseModel,ConfigDict,Field
from typing import Literal
from notice import VERSION
MIB=1024**2
CHUNK=256*1024
def digest(value):return hashlib.sha256(value).hexdigest()
def token_hash(value):return digest(value.encode())
class Strict(BaseModel):model_config=ConfigDict(extra='forbid')
class Heartbeat(Strict):
 process_cpu_percent:float|None=Field(default=None,ge=0,le=25600)
 process_rss_bytes:int|None=Field(default=None,ge=0,le=2**50)
 browser_heap_bytes:int|None=Field(default=None,ge=0,le=2**50)
class FileCreate(Strict):
 name:str=Field(min_length=1,max_length=100);size:int=Field(ge=1,le=64*MIB);sha256:str=Field(pattern='^[a-f0-9]{64}$');data_classification:Literal['public','authorised_for_volunteers']
class TransferCreate(Strict):
 file_id:str=Field(pattern='^[a-f0-9]{32}$');offset:int=Field(ge=0);length:int=Field(ge=1,le=CHUNK);replicas:Literal[1,2]=2
class FeatureStore:
 def features_schema(self,db):
  columns={r[1] for r in db.execute('pragma table_info(devices)')}
  for name,kind in {'client_kind':"TEXT DEFAULT 'browser'",'share_metrics':'INTEGER DEFAULT 0','allow_transfer':'INTEGER DEFAULT 0','bytes_down':'INTEGER DEFAULT 0','bytes_up':'INTEGER DEFAULT 0','byte_limit':f'INTEGER DEFAULT {5*MIB}'}.items():
   if name not in columns:db.execute(f'alter table devices add column {name} {kind}')
  if 'label' not in {r[1] for r in db.execute('pragma table_info(jobs)')}:db.execute("alter table jobs add column label TEXT DEFAULT ''")
  db.executescript('''CREATE TABLE IF NOT EXISTS telemetry(device_id TEXT PRIMARY KEY,payload TEXT,updated REAL);
  CREATE TABLE IF NOT EXISTS links(hash TEXT PRIMARY KEY,device_id TEXT,expires REAL);
  CREATE TABLE IF NOT EXISTS files(id TEXT PRIMARY KEY,name TEXT,size INTEGER,sha256 TEXT,status TEXT,created REAL,classification TEXT);
  CREATE TABLE IF NOT EXISTS transfers(job_id TEXT,device_id TEXT,path TEXT,sha256 TEXT,bytes INTEGER,PRIMARY KEY(job_id,device_id));''')
 @property
 def file_root(self):
  p=self.path.parent/'files';p.mkdir(mode=0o700,exist_ok=True);return p
 def link_device(self,token):
  value=secrets.token_urlsafe(24)
  with self.db() as db:
   d=self.device(db,token);db.execute('delete from links where expires<?',(time.time(),));db.execute('insert into links values(?,?,?)',(token_hash(value),d['id'],time.time()+300))
  return value
 def attach(self,chat,value):
  with self.db() as db:
   link=db.execute('select * from links where hash=? and expires>?',(token_hash(value),time.time())).fetchone()
   if not link:raise HTTPException(400,'Link expired or already used')
   d=db.execute('select * from devices where id=?',(link['device_id'],)).fetchone()
   if not d or d['revoked'] or d['expires']<time.time() or d['version']!=VERSION or d['chat_id'] not in (None,chat):raise HTTPException(400,'Device cannot be linked; start a fresh session')
   db.execute('update devices set chat_id=? where id=?',(chat,d['id']));db.execute('delete from links where hash=?',(token_hash(value),));db.execute('insert or replace into chats values(?,?,?,NULL)',(chat,VERSION,time.time()))
 def mine(self,chat):
  with self.db() as db:
   self.prune(db);devices=[]
   for d in db.execute('select * from devices where chat_id=? order by created desc limit 8',(chat,)).fetchall():
    m=db.execute('select payload,updated from telemetry where device_id=?',(d['id'],)).fetchone();counts=dict(db.execute('select status,count(*) from attempts where device_id=? group by status',(d['id'],)));elapsed=db.execute('select coalesce(sum(elapsed_ms),0) from attempts where device_id=? and status=?',(d['id'],'submitted')).fetchone()[0]
    devices.append({'id':d['id'][:8],'kind':d['client_kind'],'current_notice':d['version']==VERSION,'online':not d['revoked'] and d['expires']>time.time() and d['last_seen']>time.time()-45,'ready':not d['draining'],'duty':d['duty'],'bytes_down':d['bytes_down'],'bytes_up':d['bytes_up'],'byte_limit':d['byte_limit'],'counts':counts,'task_wall_ms':elapsed,'metrics':json.loads(m['payload']) if m else {},'metrics_age':time.time()-m['updated'] if m else None})
   jobs=[dict(r) for r in db.execute('select j.id,j.operation,j.label,j.records,a.status,a.elapsed_ms from attempts a join jobs j on j.id=a.job_id join devices d on d.id=a.device_id where d.chat_id=? order by a.rowid desc limit 12',(chat,))]
   
   for job in jobs:
    records=json.loads(job.pop('records'));job['record_count']=len(records);job['input_bytes']=len(json.dumps(records,ensure_ascii=False).encode())
   return {'devices':devices,'jobs':jobs}
 def create_file(self,data):
  ident=secrets.token_hex(16)
  with self.db() as db:
   import shutil
   if shutil.disk_usage(self.path.parent).free<data.size+2*1024**3:raise HTTPException(503,'Storage reserve reached')
   if db.execute('select coalesce(sum(size),0) from files').fetchone()[0]+data.size>1024**3:raise HTTPException(429,'File staging quota reached')
   name=re.sub(r'[/\\\x00\r\n]','_',data.name);db.execute('insert into files values(?,?,?,?,?,?,?)',(ident,name,data.size,data.sha256,'uploading',time.time(),data.data_classification));(self.file_root/(ident+'.part')).touch(mode=0o600)
  return {'id':ident,'chunk_bytes':CHUNK}
 def upload_chunk(self,ident,offset,body):
  if not re.fullmatch('[a-f0-9]{32}',ident) or not 0<len(body)<=CHUNK:raise HTTPException(400,'Invalid bounded chunk')
  with self.db() as db:
   f=db.execute('select * from files where id=?',(ident,)).fetchone();p=self.file_root/(ident+'.part')
   if not f or f['status']!='uploading':raise HTTPException(409,'File not accepting chunks')
   if not p.exists() or p.stat().st_size!=offset or offset+len(body)>f['size']:raise HTTPException(409,'Chunk offset mismatch')
   with p.open('ab') as out:out.write(body)
   return {'received':p.stat().st_size}
 def finish_file(self,ident):
  if not re.fullmatch('[a-f0-9]{32}',ident):raise HTTPException(400,'Invalid file ID')
  with self.db() as db:
   f=db.execute('select * from files where id=?',(ident,)).fetchone();p=self.file_root/(ident+'.part')
   if not f:raise HTTPException(404,'File not found')
   if f['status']=='ready':return {'id':ident,'ready':True}
   if not p.exists() or p.stat().st_size!=f['size']:raise HTTPException(409,'Incomplete file')
   h=hashlib.sha256()
   with p.open('rb') as stream:
    for b in iter(lambda:stream.read(CHUNK),b''):h.update(b)
   if h.hexdigest()!=f['sha256']:raise HTTPException(422,'File checksum mismatch')
   p.replace(self.file_root/(ident+'.bin'));db.execute("update files set status='ready' where id=?",(ident,))
  return {'id':ident,'ready':True}
 def enqueue_transfer(self,data):
  from cluster import Submit
  with self.db() as db:
   f=db.execute("select * from files where id=? and status='ready'",(data.file_id,)).fetchone()
   if not f or data.offset+data.length>f['size']:raise HTTPException(400,'Transfer range outside ready file')
   with (self.file_root/(data.file_id+'.bin')).open('rb') as stream:stream.seek(data.offset);chunk=stream.read(data.length)
   spec={'file_id':data.file_id,'offset':data.offset,'length':data.length,'expected':{'bytes':len(chunk),'sha256':digest(chunk)}}
  return self.enqueue(Submit(operation='transfer.roundtrip.v1',records=[json.dumps(spec,separators=(',',':'))],replicas=data.replicas,data_classification=f['classification'],label=f['name'][:50]+' · bounded transfer'),allow_transfer=True)
 def transfer_lease(self,db,token,ident,nonce):
  d=self.device(db,token);a=db.execute("select a.*,j.records,j.state from attempts a join jobs j on j.id=a.job_id where job_id=? and device_id=? and j.operation='transfer.roundtrip.v1'",(ident,d['id'])).fetchone()
  if not d['allow_transfer'] or not a or a['status']!='leased' or a['expires']<time.time() or a['state']!='queued' or not hmac.compare_digest(a['nonce_hash'],token_hash(nonce or '')):raise HTTPException(403,'Transfer lease required')
  return d,json.loads(a['records'])[0]
 def download_transfer(self,token,ident,nonce):
  with self.db() as db:
   d,raw=self.transfer_lease(db,token,ident,nonce);spec=json.loads(raw);cost=spec['length']
   if d['bytes_down']+d['bytes_up']+2*cost>d['byte_limit']:raise HTTPException(429,'Session payload budget reached')
   with (self.file_root/(spec['file_id']+'.bin')).open('rb') as f:f.seek(spec['offset']);body=f.read(cost)
   db.execute('update devices set bytes_down=bytes_down+? where id=?',(len(body),d['id']))
  return body
 def upload_transfer(self,token,ident,nonce,body):
  if not 0<len(body)<=CHUNK:raise HTTPException(413,'Transfer chunk limit')
  with self.db() as db:
   d,raw=self.transfer_lease(db,token,ident,nonce);spec=json.loads(raw)
   if len(body)!=spec['length'] or digest(body)!=spec['expected']['sha256']:raise HTTPException(422,'Transfer integrity check failed')
   if d['bytes_down']+d['bytes_up']+len(body)>d['byte_limit']:raise HTTPException(429,'Session payload budget reached')
   path=self.file_root/(ident+'-'+d['id']+'.result');path.write_bytes(body);path.chmod(0o600);db.execute('insert or replace into transfers values(?,?,?,?,?)',(ident,d['id'],str(path),digest(body),len(body)));db.execute('update devices set bytes_up=bytes_up+? where id=?',(len(body),d['id']))
  return spec['expected']
 def transfer_proof(self,db,job,device):
  if not db.execute('select 1 from transfers where job_id=? and device_id=?',(job,device)).fetchone():raise HTTPException(409,'Verified upload required before result submission')

def install_routes(app,store,owner,worker):
 @app.post('/api/v1/device/link')
 def link(authorization:str|None=Header(default=None)):return {'code':store.link_device(worker(authorization)),'expires_in':300}
 @app.get('/api/v1/admin/files')
 def files(authorization:str|None=Header(default=None)):
  owner(authorization)
  with store.db() as db:return {'files':[dict(r) for r in db.execute('select * from files order by created desc limit 100')]}
 @app.get('/api/v1/admin/files/{ident}')
 def file_status(ident:str,authorization:str|None=Header(default=None)):
  owner(authorization)
  if not re.fullmatch('[a-f0-9]{32}',ident):raise HTTPException(400,'Invalid file ID')
  with store.db() as db:
   f=db.execute('select * from files where id=?',(ident,)).fetchone()
   if not f:raise HTTPException(404,'File not found')
   data=dict(f);p=store.file_root/(ident+('.bin' if f['status']=='ready' else '.part'));data['received']=p.stat().st_size if p.exists() else 0;return data
 @app.post('/api/v1/admin/files')
 def create(data:FileCreate,authorization:str|None=Header(default=None)):owner(authorization);return store.create_file(data)
 @app.put('/api/v1/admin/files/{ident}/chunks')
 async def chunk(ident:str,request:Request,x_offset:int=Header(ge=0),authorization:str|None=Header(default=None)):owner(authorization);return store.upload_chunk(ident,x_offset,await request.body())
 @app.post('/api/v1/admin/files/{ident}/finish')
 def finish(ident:str,authorization:str|None=Header(default=None)):owner(authorization);return store.finish_file(ident)
 @app.post('/api/v1/admin/transfers')
 def transfer(data:TransferCreate,authorization:str|None=Header(default=None)):owner(authorization);return store.enqueue_transfer(data)
 @app.get('/api/v1/device/transfers/{ident}')
 def download(ident:str,authorization:str|None=Header(default=None),x_lease_token:str|None=Header(default=None)):return Response(store.download_transfer(worker(authorization),ident,x_lease_token),media_type='application/octet-stream')
 @app.post('/api/v1/device/transfers/{ident}')
 async def upload(ident:str,request:Request,authorization:str|None=Header(default=None),x_lease_token:str|None=Header(default=None)):return store.upload_transfer(worker(authorization),ident,x_lease_token,await request.body())
 @app.get('/api/v1/admin/jobs/{ident}/artifact')
 def artifact(ident:str,authorization:str|None=Header(default=None)):
  owner(authorization)
  with store.db() as db:
   row=db.execute("select t.path from transfers t join jobs j on j.id=t.job_id where t.job_id=? and j.state='completed' limit 1",(ident,)).fetchone()
   if not row:raise HTTPException(404,'Completed artifact unavailable')
  return FileResponse(row['path'],media_type='application/octet-stream',filename=ident+'.bin')
 @app.delete('/api/v1/admin/files/{ident}')
 def delete(ident:str,authorization:str|None=Header(default=None)):
  owner(authorization)
  if not re.fullmatch('[a-f0-9]{32}',ident):raise HTTPException(400,'Invalid file ID')
  with store.db() as db:
   if db.execute("select 1 from jobs where operation='transfer.roundtrip.v1' and state='queued' and records like ?",('%'+ident+'%',)).fetchone():raise HTTPException(409,'A transfer still depends on this file')
   db.execute('delete from files where id=?',(ident,))
   for suffix in ['.part','.bin']:(store.file_root/(ident+suffix)).unlink(missing_ok=True)
  return {'deleted':True}
