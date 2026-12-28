#!/usr/bin/env python3
"""Root-owned launcher; runtime and children run as the unprivileged service user."""
import os,signal,subprocess,time
from pathlib import Path
BASE=Path('/srv/homecluster');stop=False;children=[]
def halt(*_):
 global stop
 stop=True
for sig in (signal.SIGTERM,signal.SIGINT):signal.signal(sig,halt)
def end():
 for child in children:
  if child.poll() is None:child.terminate()
 deadline=time.monotonic()+10
 for child in children:
  try:child.wait(timeout=max(.1,deadline-time.monotonic()))
  except subprocess.TimeoutExpired:child.kill();child.wait()
def start(release):
 global children
 python=str(release/'.venv/bin/python');env={**os.environ,'APP_REVISION':release.name};api_env={k:v for k,v in env.items() if k!='BOT_TOKEN'};bot_env={k:v for k,v in env.items() if k!='ADMIN_API_KEY'}
 children=[subprocess.Popen([python,'-m','uvicorn','api:app','--host','127.0.0.1','--port','18881','--workers','1','--no-access-log'],cwd=release,env=api_env),subprocess.Popen([python,'-u','bot.py'],cwd=release,env=bot_env)]
current=None
try:
 while not stop:
  release=(BASE/'current').resolve()
  if release!=current or any(p.poll() is not None for p in children):
   end()
   if stop:break
   if not (release/'.venv/bin/python').exists():time.sleep(5);continue
   if current==release:time.sleep(5)
   start(release);current=release
  time.sleep(2)
finally:end()
