import json,re,sys,time
from pathlib import Path
folder=Path(sys.argv[1]);name=sys.argv[2];code=int(sys.argv[3]);log=(folder/(name+'.log')).read_text(errors='replace')
row={'suite':name,'exit_code':code,'status':'passed' if code==0 else 'failed','finished_ns':time.time_ns()}
for key in ('pass','fail','skip','todo'):
    found=re.findall(r'(\d+) '+key+r'\b',log)
    if found:row[key]=int(found[-1])
found=re.findall(r'Ran (\d+) tests?',log)
if found:row['unittest_tests']=int(found[-1])
summary=folder/'regression-summary.json'
rows=json.loads(summary.read_text()) if summary.exists() else []
rows.append(row);summary.write_text(json.dumps(rows,indent=2));print(json.dumps(row))
