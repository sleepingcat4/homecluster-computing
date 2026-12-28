"""Optional browser smoke test; requires Playwright and a local Chrome installation."""
import json,os,subprocess,tempfile,time,socket
from pathlib import Path
import requests
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1];KEY='browser-test-owner-key-which-is-not-production'
def main():
 with tempfile.TemporaryDirectory() as d:
  sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1];sock.close();url=f'http://127.0.0.1:{port}/';env={**os.environ,'ADMIN_API_KEY':KEY,'STATE_DB':d+'/state.sqlite3'}
  p=subprocess.Popen([str(ROOT/'.venv/bin/python'),'-m','uvicorn','api:app','--host','127.0.0.1','--port',str(port),'--no-access-log'],cwd=ROOT,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
  try:
   for _ in range(50):
    try:
     if requests.get(url+'health',timeout=1).ok:break
    except requests.RequestException:pass
    time.sleep(.2)
   owner={'Authorization':'Bearer '+KEY};job=requests.post(url+'api/v1/admin/jobs',headers=owner,json={'operation':'text.normalize.v1','records':[' First  record ','Second\nrecord','Ｔｈｉｒｄ'],'replicas':2,'data_classification':'public'},timeout=5).json()['id']
   with sync_playwright() as pw:
    browser=pw.chromium.launch(channel='chrome',headless=True);desktop=browser.new_context(viewport={'width':1280,'height':900});mobile=browser.new_context(viewport={'width':390,'height':844},is_mobile=True,has_touch=True)
    pages=[desktop.new_page(),mobile.new_page()]
    for page in pages:
     page.goto(url);page.locator('#notice').wait_for(state='attached');page.wait_for_function("document.getElementById('notice').textContent.includes('VOLUNTARY')");assert page.locator('#start').is_disabled()
    assert requests.get(url+'api/v1/stats',timeout=5).json()['online_devices']==0
    for page in pages:
     page.locator('#accept').check();page.locator('#authorised').check();page.locator('#start').click()
    for _ in range(100):
     result=requests.get(url+'api/v1/admin/jobs/'+job,headers=owner,timeout=5).json()
     if result['state']=='completed':break
     pages[1].wait_for_timeout(200)
    assert result['state']=='completed',result
    assert result['result']==['First record','Second record','Third'],result
    assert pages[1].evaluate('document.documentElement.scrollWidth <= innerWidth+1')
    pages[1].locator('#pause').click();pages[1].wait_for_function("document.getElementById('status').textContent==='Paused'")
    (ROOT/'.private').mkdir(exist_ok=True);pages[1].screenshot(path=str(ROOT/'.private/mobile-smoke.png'),full_page=True)
    for page in pages:page.locator('#leave').click()
    browser.close();print('Browser smoke passed: consent gate, desktop + mobile workers, replicated job, pause/leave and mobile layout')
  finally:p.terminate();p.wait(timeout=10)
if __name__=='__main__':main()
