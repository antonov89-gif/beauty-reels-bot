#!/usr/bin/env python3
"""Export only a tightly validated, nonsecret benchmark JSON from the reported commit."""
import base64,json,re,subprocess,sys
R='/workspaces/codespaces-blank';commit='c691ae877ee1426a4f2171147ffc77fd697eb8cb';path='docs/llm_comparison_results.json'
try:
 r=subprocess.run(['git','-C',R,'show',commit+':'+path],capture_output=True,timeout=10,check=True);raw=r.stdout
 if len(raw)>10000:raise ValueError('size')
 rows=json.loads(raw)
 if not isinstance(rows,list) or len(rows)!=4:raise ValueError('rows')
 keys={'model','task','content_len','latency_ms','quality_signals','error'}
 for row in rows:
  if not isinstance(row,dict) or set(row)!=keys:raise ValueError('schema')
  if not isinstance(row['model'],str) or not re.fullmatch(r'(?:nvidia/nemotron-[a-z0-9.-]+:free|kilo-auto:free)',row['model']):raise ValueError('model')
  if row['task']!='code' or row['error'] not in (None,''):raise ValueError('content')
  for name in ('content_len','latency_ms','quality_signals'):
   if type(row[name]) is not int or not 0<=row[name]<1000000:raise ValueError('number')
 print('validated_report_base64='+base64.b64encode(raw).decode())
except Exception as e:
 print('export_error='+str(e) if str(e) in {'size','rows','schema','model','content','number'} else 'export_error=other');sys.exit(1)
