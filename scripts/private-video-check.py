#!/usr/bin/env python3
import base64,http.client,os,socket,time
pw=os.environ['OPENCODE_SERVER_PASSWORD'];port=13876
for _ in range(45):
 try:
  with socket.create_connection(('127.0.0.1',port),timeout=1):break
 except OSError:time.sleep(1)
else:raise SystemExit('forward_not_ready')
def req(auth=False,range_header=None):
 c=http.client.HTTPConnection('127.0.0.1',port,timeout=10);h={}
 if auth:h['Authorization']='Basic '+base64.b64encode(('opencode:'+pw).encode()).decode()
 if range_header:h['Range']=range_header
 c.request('GET','/shorts_test.mp4',headers=h);r=c.getresponse();data=r.read();v=(r.status,r.getheader('Content-Type'),r.getheader('Content-Range'),len(data));c.close();return v
no=req();yes=req(True,'bytes=0-1023')
print('unauthenticated_denied='+str(no[0]==401));print('authenticated_range_works='+str(yes[0]==206 and yes[1]=='video/mp4' and yes[3]==1024 and yes[2].startswith('bytes 0-1023/')))
if no[0]!=401 or yes[0]!=206 or yes[3]!=1024:raise SystemExit(1)
