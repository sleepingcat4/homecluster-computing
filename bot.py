"""Telegram consent and enrolment. Token stays in the server environment."""
import json,logging,os,time
import requests
from cluster import Store
from notice import NOTICE,VERSION
from contributor import render_devices,render_jobs
from fastapi import HTTPException
LOG=logging.getLogger('homecluster')
class Bot:
 def __init__(self):
  self.token=os.environ['BOT_TOKEN'];self.url=os.environ.get('PUBLIC_URL','https://compute.sleeping-ai.com/');self.store=Store(os.environ.get('STATE_DB','/var/lib/homecluster/state.sqlite3'));self.session=requests.Session()
 def call(self,method,**payload):
  try:
   r=self.session.post(f'https://api.telegram.org/bot{self.token}/{method}',json=payload,timeout=(10,40));r.raise_for_status();body=r.json()
  except requests.RequestException:raise RuntimeError('Telegram transport failed') from None
  if not body.get('ok'):raise RuntimeError('Telegram operation failed')
  return body['result']
 def send(self,chat,text,**extra):return self.call('sendMessage',chat_id=chat,text=text,link_preview_options={'is_disabled':True},**extra)
 def start(self,chat,link=None):
  self.send(chat,'Sleeping AI · HomeCluster\n\n'+NOTICE,reply_markup={'inline_keyboard':[[{'text':'I agree · Continue','callback_data':('link:'+link) if link else 'agree:'+VERSION}],[{'text':'Decline','callback_data':'decline'}]]})
 def open(self,chat):
  grant=self.store.grant(chat);self.send(chat,'Consent recorded.\n\nOpen the worker, choose your limits, then press Start contributing. Keep the page visible. No work runs inside the Telegram chat itself.\n\nThis one-use enrolment link expires in 10 minutes.',reply_markup={'inline_keyboard':[[{'text':'Open my worker','url':self.url+'#join='+grant}],[{'text':'Withdraw linked sessions','callback_data':'withdraw'}]]})
 def handle(self,update):
  if update.get('callback_query'):
   q=update['callback_query'];chat=q.get('message',{}).get('chat',{});ident=chat.get('id')
   if chat.get('type')!='private' or q.get('from',{}).get('id')!=ident:return
   self.call('answerCallbackQuery',callback_query_id=q['id']);data=q.get('data')
   if data=='agree:'+VERSION:self.open(ident)
   elif data and data.startswith('link:'):
    try:self.store.attach(ident,data[5:]);self.send(ident,'Device linked. Use /jobs, /devices and /usage to inspect your own session. /withdraw revokes linked sessions.')
    except HTTPException:self.send(ident,'That device-link code expired, was used, or belongs to another account. Generate a fresh link on your worker.')
   elif data in ('decline','withdraw'):
    self.store.withdraw_chat(ident);self.send(ident,'Your Telegram-linked contribution sessions have been withdrawn. No further work will be assigned to them. Already accepted dataset results may be retained. Use /start if you later choose to contribute again.')
   return
  m=update.get('message',{});chat=m.get('chat',{})
  if chat.get('type')!='private':return
  ident=chat['id'];command=m.get('text','').split(maxsplit=1)[0].split('@')[0] if m.get('text') else ''
  if command in ('/start','/join','/notice'):
   parts=m.get('text','').split(maxsplit=1);link=parts[1][5:] if len(parts)>1 and parts[1].startswith('link_') else None
   if link and (not 20<=len(link)<=64 or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for c in link)):link=None
   self.start(ident,link)
  elif command in ('/jobs','/devices','/usage'):
   report=self.store.mine(ident);self.send(ident,render_jobs(report) if command=='/jobs' else render_devices(report,command=='/usage'))
  elif command in ('/withdraw','/leave'):
   self.store.withdraw_chat(ident);self.send(ident,'All Telegram-linked sessions have been revoked. If you also joined anonymously, use Leave on that worker page. Already accepted results may be retained.')
  elif command=='/status':
   s=self.store.stats();self.send(ident,f"Sleeping AI · HomeCluster\n\n{s['online_devices']:,} devices online\n{s['jobs'].get('queued',0):,} jobs queued · {s['jobs'].get('completed',0):,} completed\n{s['jobs'].get('disputed',0):,} results held for review\n\n/start to read the notice and join\n/withdraw to revoke your linked sessions")
  else:self.send(ident,'Sleeping AI · HomeCluster\n\n/start — notice and consent\n/status — cluster activity\n/jobs — your assigned jobs\n/devices — your linked devices\n/usage — your resource reports\n/notice — contribution notice\n/withdraw — revoke linked sessions\n\nProcessing runs only during an explicitly started worker session.')
 def run(self):
  self.call('getMe');self.call('setMyName',name='Sleeping AI · Compute');self.call('setMyDescription',description='Voluntary, consent-based device contributions for small dataset-processing jobs. Choose your limits and withdraw anytime.');self.call('setMyCommands',commands=[{'command':'start','description':'Read the notice and join'},{'command':'status','description':'Cluster activity'},{'command':'jobs','description':'Your assigned jobs'},{'command':'devices','description':'Your linked devices'},{'command':'usage','description':'Your CPU, RAM and transfer reports'},{'command':'notice','description':'Contribution notice'},{'command':'withdraw','description':'Revoke linked contribution sessions'}])
  with self.store.db() as db:r=db.execute("select value from bot_state where key='offset'").fetchone();offset=int(r[0]) if r else 0
  LOG.info('HomeCluster bot ready')
  while True:
   try:
    for update in self.call('getUpdates',offset=offset,timeout=25,allowed_updates=['message','callback_query']):
     self.handle(update);offset=update['update_id']+1
     with self.store.db() as db:db.execute("insert or replace into bot_state values('offset',?)",(str(offset),))
   except Exception as e:LOG.warning('Bot retry: %s',type(e).__name__);time.sleep(5)
if __name__=='__main__':logging.basicConfig(level=logging.INFO,format='%(levelname)s %(message)s');Bot().run()
