"""Bounded, ordered and resumable processing of an owner's local JSONL file."""
import collections,hashlib,json,os
from pathlib import Path

def save(path,data):
 tmp=path.with_suffix(path.suffix+'.tmp');tmp.write_text(json.dumps(data,indent=2));tmp.chmod(0o600);tmp.replace(path)
def process(client,source,output,operation,replicas=2,classification='public',window=4,timeout=3600):
 source=Path(source).resolve();output=Path(output).resolve()
 if source==output:raise ValueError('Output must differ from the original source')
 if operation not in ('json.validate.v1','text.normalize.v1','text.sha256.v1'):raise ValueError('Unsupported JSONL operation')
 if not 1<=window<=16:raise ValueError('Window must be 1–16')
 checkpoint=Path(str(output)+'.progress.json');signature={'source':str(source),'size':source.stat().st_size,'mtime_ns':source.stat().st_mtime_ns,'operation':operation,'replicas':replicas,'classification':classification}
 state={'signature':signature,'input_offset':0,'next_line':1,'output_bytes':0,'completed_lines':0,'journal_bytes':0,'pending':[]}
 if checkpoint.exists():
  state=json.loads(checkpoint.read_text())
  if state['signature']!=signature:raise ValueError('Source/settings changed; preserve this checkpoint and choose a new output')
 elif output.exists():raise ValueError('Output already exists without a checkpoint; choose another path')
 if state['output_bytes'] and (not output.exists() or output.stat().st_size<state['output_bytes']):raise ValueError('Output is missing committed bytes')
 output.parent.mkdir(parents=True,exist_ok=True)
 manifest=Path(str(output)+'.jobs.jsonl')
 with source.open('rb') as inp,output.open('r+b' if output.exists() else 'w+b') as out,manifest.open('r+b' if manifest.exists() else 'w+b') as journal:
  output.chmod(0o600);manifest.chmod(0o600);journal.truncate(state.get('journal_bytes',0));journal.seek(state.get('journal_bytes',0));out.truncate(state['output_bytes']);out.seek(state['output_bytes']);inp.seek(state['input_offset']);pending=collections.deque(state['pending']);eof=False
  def persist():state['pending']=list(pending);save(checkpoint,state)
  while pending or not eof:
   while not eof and len(pending)<window:
    records=[];size=0;start=state['next_line']
    while len(records)<128:
     position=inp.tell();raw=inp.readline(65537)
     if not raw:eof=True;break
     if len(raw)>65536:raise ValueError('JSONL line exceeds supported length at line '+str(start+len(records)))
     text=raw.rstrip(b'\r\n').decode('utf-8')
     if len(text)>8192:raise ValueError('JSONL line exceeds 8192 characters at line '+str(start+len(records)))
     if records and size+len(text.encode())>256*1024:inp.seek(position);break
     records.append(text);size+=len(text.encode())
    if not records:break
    request=hashlib.sha256(json.dumps([source.name,operation,replicas,classification,start,records],ensure_ascii=False).encode()).hexdigest()
    job=client.submit(operation,records,replicas,classification,label=f'{source.name[:35]} · lines {start}–{start+len(records)-1}',idempotency_key=request)
    pending.append({'id':job['id'],'first_line':start,'count':len(records)});state['input_offset']=inp.tell();state['next_line']=start+len(records);persist()
   if not pending:break
   item=pending[0];job=client.wait(item['id'],timeout=timeout)
   if job['state']!='completed' or not isinstance(job.get('result'),list) or len(job['result'])!=item['count']:raise RuntimeError('Batch did not produce an accepted result: '+item['id'])
   for value in job['result']:out.write((json.dumps(value,ensure_ascii=False,separators=(',',':'))+'\n').encode())
   out.flush();os.fsync(out.fileno());journal.write((json.dumps(item,separators=(',',':'))+'\n').encode());journal.flush();os.fsync(journal.fileno());state['journal_bytes']=journal.tell();pending.popleft();state['completed_lines']+=item['count'];state['output_bytes']=out.tell();persist()
  state['complete']=True;persist()
 return {'output':str(output),'completed_lines':state['completed_lines'],'checkpoint':str(checkpoint),'job_manifest':str(manifest),'complete':True}
