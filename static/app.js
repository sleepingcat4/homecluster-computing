'use strict';
const $=id=>document.getElementById(id);
let token=null,expires=0,active=false,engine=null,timer=null,notice=null,returned=0,runId=0,batteryInfo=null,rejectWork=null,busy=false,draining=false,transferAbort=null,taskMs=0;
let grant=new URLSearchParams(location.hash.slice(1)).get('join');history.replaceState(null,'',location.pathname+location.search);
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
function message(text){$('message').textContent=text;}
function display(){
 const ready=notice&&$('accept').checked&&$('authorised').checked;
 $('start').disabled=active||!ready;$('pause').disabled=!active;$('leave').disabled=!token||draining;$('link').disabled=!token;
 for(const id of ['minutes','duty','data-mb','transfers','metrics'])$(id).disabled=!!token;
 $('status').textContent=draining?'Finishing & leaving':active?'Contributing':token?'Paused':'Not contributing';$('status').classList.toggle('active',active);
}
async function api(path,body,auth=true){
 const headers={'Content-Type':'application/json'};if(auth&&token)headers.Authorization='Bearer '+token;
 const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),20000);let r,data={};
 try{r=await fetch('api/v1/'+path,{method:body===undefined?'GET':'POST',headers,body:body===undefined?undefined:JSON.stringify(body),cache:'no-store',signal:controller.signal});try{data=await r.json();}catch{}}finally{clearTimeout(timeout);}
 if(!r.ok){const e=new Error(typeof data.detail==='string'?data.detail:'Request could not be completed.');e.status=r.status;throw e;}return data;
}
function terminate(){if(engine){engine.terminate();engine=null;}if(transferAbort){transferAbort.abort();transferAbort=null;}clearTimeout(timer);}
async function pause(reason='Paused. Press Start to resume.'){
 active=false;busy=false;runId++;if(rejectWork){const reject=rejectWork;rejectWork=null;reject(Error('Paused'));}terminate();display();message(reason);
 if(token)try{await api('device/abandon',{});}catch{}refresh();
}
async function leave(){draining=false;busy=false;await pause('You have left the cluster.');if(token)try{await api('device/leave',{});}catch{}token=null;expires=0;$('accept').checked=false;$('telegram-link').hidden=true;display();refresh();}
async function safeLeave(){if(!token)return;if(!busy){await leave();return;}draining=true;display();message('Finishing the current small job, then disconnecting. Pause stops immediately and requeues unfinished work.');try{await api('device/drain',{});}catch{await leave();}}
async function compute(job){
 return new Promise((resolve,reject)=>{
  rejectWork=reject;engine=new Worker('static/compute.js');timer=setTimeout(()=>{rejectWork=null;terminate();reject(Error('Task exceeded the five-second limit.'));},5000);
  engine.onmessage=({data})=>{rejectWork=null;terminate();data.error?reject(Error(data.error)):resolve(data);};engine.onerror=()=>{rejectWork=null;terminate();reject(Error('Worker could not process this task.'));};engine.postMessage(job);
 });
}
async function transfer(job){
 if(!$('transfers').checked||!/^[a-f0-9]{32}$/.test(job.id)||job.records.length!==1)throw Error('Transfer not authorised');
 const spec=JSON.parse(job.records[0]);if(!Number.isInteger(spec.length)||spec.length<1||spec.length>262144)throw Error('Transfer bounds');
 transferAbort=new AbortController();const timeout=setTimeout(()=>transferAbort?.abort(),20000),headers={Authorization:'Bearer '+token,'X-Lease-Token':job.lease_token},begin=performance.now();
 try{
  const path='api/v1/device/transfers/'+job.id;
  const r=await fetch(path,{headers,signal:transferAbort.signal,redirect:'error'});if(!r.ok)throw Error('Assigned download unavailable');
  const bytes=await r.arrayBuffer();if(bytes.byteLength!==spec.length)throw Error('Transfer length mismatch');
  const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),v=>v.toString(16).padStart(2,'0')).join('');if(hash!==spec.expected.sha256)throw Error('Transfer integrity mismatch');
  const reply=await fetch(path,{method:'POST',headers:{...headers,'Content-Type':'application/octet-stream'},body:bytes,signal:transferAbort.signal,redirect:'error'});if(!reply.ok)throw Error('Assigned upload unavailable');
  const result=await reply.json();if(result.sha256!==hash||result.bytes!==bytes.byteLength)throw Error('Upload receipt mismatch');return{results:[result],elapsed_ms:performance.now()-begin};
 }finally{clearTimeout(timeout);transferAbort=null;}
}
async function refreshNotice(){const fresh=await api('notice',undefined,false);notice=fresh;$('notice').textContent=fresh.text;$('accept').checked=false;display();}
async function loop(id){
 while(active&&runId===id){
  if(document.hidden){await pause('Paused because this page is hidden.');break;}
  if(Date.now()/1000>=expires){await leave();message('Session finished. Choose a new session to contribute again.');break;}
  try{
   const reply=await api('device/lease',{});if(!active||id!==runId)break;
   if(!reply.job){if(draining){await leave();break;}if(reply.reason==='data_budget'){await pause('Payload budget reached. Leave and choose a new session to change limits.');break;}message('Ready for work. No compatible jobs are currently waiting.');await sleep(4000);continue;}
   busy=true;message('Processing a small '+reply.job.operation+' task'+(reply.job.label?' · '+reply.job.label:'')+'…');
   const result=reply.job.operation==='transfer.roundtrip.v1'?await transfer(reply.job):await compute(reply.job);if(!active||id!==runId)break;
   const ack=await api('device/result',{job_id:reply.job.id,lease_token:reply.job.lease_token,...result});busy=false;taskMs+=result.elapsed_ms;returned++;$('done').textContent=returned.toLocaleString();
   $('usage').textContent='Reported task wall time: '+(taskMs/1000).toFixed(3)+'s. Device CPU usage is not exposed by this browser.';
   message(ack.state==='completed'?'Result checked and completed.':'Result returned; waiting for a matching second contribution.');
   if(draining){await leave();message('Finished and disconnected safely. Your returned result is preserved.');break;}
   const duty=Number($('duty').value)/100;await sleep(Math.max(1000,result.elapsed_ms*(1/duty-1)));
  }catch(e){
   if(!active||id!==runId)break;busy=false;
   if(draining){await leave();message('Disconnected. Any unfinished assignment will be retried safely.');break;}
   if(!e.status||e.status>=500||e.status===429||e.status===409){message('Connection interrupted. Retrying within your current session…');try{await api('device/abandon',{});if(active&&id===runId&&!document.hidden)await api('device/resume',{});}catch{}await sleep(3000);continue;}
   await pause(e.message);if(e.status===401){token=null;await refreshNotice().catch(()=>{});display();}break;
  }
 }
}
$('start').onclick=async()=>{
 if(active||!notice)return;if(batteryInfo&&!batteryInfo.charging&&batteryInfo.level<.2){message('Battery below 20%. Connect power before contributing.');return;}
 try{
  if(!token||Date.now()/1000>=expires){const session=await api('join',{consent_version:notice.version,accept_notice:$('accept').checked,authorised_device:$('authorised').checked,minutes:Number($('minutes').value),duty:Number($('duty').value),grant,client_kind:'browser',share_metrics:$('metrics').checked,allow_transfer:$('transfers').checked,data_mb:Number($('data-mb').value)},false);token=session.token;expires=session.expires_at;grant=null;}
  await api('device/resume',{});active=true;runId++;display();refresh();message('Connected. Waiting for an approved job.');loop(runId);
 }catch(e){message(e.message);}
};
$('pause').onclick=()=>draining?leave():pause();$('leave').onclick=safeLeave;
$('link').onclick=async()=>{try{const data=await api('device/link',{});$('telegram-link').href='https://t.me/computecluster_bot?start=link_'+data.code;$('telegram-link').hidden=false;message('Open the Telegram link and confirm. It expires in five minutes.');}catch(e){message(e.message);}};
for(const id of ['accept','authorised'])$(id).onchange=display;
document.addEventListener('visibilitychange',()=>{if(document.hidden&&active){if(draining)leave();else pause('Paused while the page is hidden. Press Start when you return.');}});
window.addEventListener('pagehide',()=>{active=false;terminate();if(token)fetch('api/v1/device/leave',{method:'POST',headers:{Authorization:'Bearer '+token,'Content-Type':'application/json'},body:'{}',keepalive:true}).catch(()=>{});});
setInterval(async()=>{
 if(!token)return;const previous=token;const metrics={};if($('metrics').checked&&performance.memory&&Number.isFinite(performance.memory.usedJSHeapSize))metrics.browser_heap_bytes=performance.memory.usedJSHeapSize;
 try{await api('device/heartbeat',metrics);}catch(e){if(token!==previous)return;if(e.status===401){await pause(e.message);token=null;await refreshNotice().catch(()=>{});display();}}
},15000);
async function refresh(){try{const s=await api('stats',undefined,false);$('online').textContent=s.online_devices.toLocaleString();$('ready').textContent=(s.available_devices||0).toLocaleString();$('queued').textContent=(s.jobs.queued||0).toLocaleString();}catch{}}
(async()=>{
 try{notice=await api('notice',undefined,false);$('notice').textContent=notice.text;display();await refresh();setInterval(refresh,15000);}catch{message('The service is temporarily unavailable. Please try again later.');}
 if(navigator.getBattery)try{batteryInfo=await navigator.getBattery();const check=()=>{if(active&&!batteryInfo.charging&&batteryInfo.level<.2){if(draining)leave();else pause('Paused: battery below 20%.');}};batteryInfo.addEventListener('levelchange',check);batteryInfo.addEventListener('chargingchange',check);}catch{}
})();
