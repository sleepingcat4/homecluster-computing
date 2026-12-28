"""Private Telegram text; estimates are labelled and absent metrics stay absent."""
def mib(n):return f'{n/1024**2:.2f} MiB'
def render_devices(report,usage=False):
 if not report['devices']:return 'Your devices\n\nNo linked sessions yet. Open a worker from /start, or use Link Telegram on an existing worker page.'
 lines=['Your resource usage' if usage else 'Your devices']
 for d in report['devices']:
  status='online' if d['online'] else 'offline / ended';status+=' · ready' if d['online'] and d['ready'] else ''
  lines.extend(['',f"{d['id']} · {d['kind']} · {status}",f"Returned jobs: {d['counts'].get('submitted',0)} · active: {d['counts'].get('leased',0)}",f"Payload: {mib(d['bytes_down'])} down / {mib(d['bytes_up'])} up · {mib(d['byte_limit'])} budget",f"Reported task wall time: {d['task_wall_ms']/1000:.3f}s · duty target {d['duty']}%"])
  if usage:
   m=d['metrics'];fresh=d['metrics_age'] is not None and d['metrics_age']<120
   if d['kind']=='browser':
    lines.extend(['Worker CPU: not exposed by browser',f"JS heap estimate: {mib(m['browser_heap_bytes'])}" if fresh and m.get('browser_heap_bytes') is not None else 'RAM: unavailable or optional heap report not shared'])
   elif not fresh:lines.append('CPU / RAM: no recent optional process report')
   elif d['kind']=='native':lines.extend([f"Worker CPU: {m['process_cpu_percent']:.1f}% (one-core scale)" if m.get('process_cpu_percent') is not None else 'Worker CPU: unavailable',f"Worker RAM (RSS): {mib(m['process_rss_bytes'])}" if m.get('process_rss_bytes') is not None else 'Worker RAM: unavailable'])
 lines.append('\nReports are self-reported; task duration is not CPU time. /jobs shows your assignments.')
 return '\n'.join(lines)[:3900]
def render_jobs(report):
 if not report['jobs']:return 'Your jobs\n\nNo assignments on your linked devices yet. Keep a worker page open and started.'
 lines=['Your assigned jobs']
 for j in report['jobs'][:10]:
  lines.extend(['',j['label'] or j['operation'],f"{j['id'][:10]} · {j['status']}",f"{j['operation']} · {j['record_count']} records · {mib(j['input_bytes'])}"])
 lines.append('\nOnly your linked sessions are shown. Dataset contents are omitted. /usage for resource reports.')
 return '\n'.join(lines)[:3900]
