"""Binary regression: PTY list does not acquire cold locations. No inference."""
import base64, concurrent.futures, http.client, json, os, pathlib, shutil, signal, socket, subprocess, sys, tempfile, time, urllib.parse
sys.path.insert(0,str(pathlib.Path(__file__).parent))
import opencode_real_binary_activity as helper

def main(binary):
 with tempfile.TemporaryDirectory(prefix="pty-lazy-") as folder:
  root=pathlib.Path(folder);home=root/"home";home.mkdir()
  env={"HOME":str(home),"PATH":os.environ["PATH"],"CI":"1","OPENCODE_SERVER_PASSWORD":helper.PASSWORD,"OPENCODE_DISABLE_AUTOUPDATE":"1","OPENCODE_DISABLE_MODELS_FETCH":"1","OPENCODE_DISABLE_DEFAULT_PLUGINS":"1","OPENCODE_DISABLE_EXTERNAL_SKILLS":"1"}
  for category,sub in (("CONFIG",".config"),("DATA",".local/share"),("STATE",".local/state"),("CACHE",".cache")):env["XDG_"+category+"_HOME"]=str(home/sub)
  port=helper.free_port()
  with (root/"server.log").open("wb") as log:
   server=subprocess.Popen([str(binary),"serve","--hostname","127.0.0.1","--port",str(port)],cwd=home,env=env,stdout=log,stderr=log,start_new_session=True)
   try:
    assert helper.wait_health(port)
    missing=home/"absent"
    for _ in range(3):
     assert helper.request(port,"/pty",str(missing))==(200,[])
    assert not missing.exists()
    print("PASS cold missing location returns true empty PTY state without creating directory",flush=True)
    c=http.client.HTTPConnection("127.0.0.1",port);c.request("GET","/pty?directory="+urllib.parse.quote(str(missing)));r=c.getresponse();assert r.status==401;r.read();c.close()
    print("PASS PTY authorization remains enforced",flush=True)
    projects=[home/"a",home/"b"]
    for p in projects:p.mkdir()
    for p in projects:assert helper.request(port,"/pty",str(p))==(200,[])
    def create(p):return helper.create_terminal(port,str(p))
    with concurrent.futures.ThreadPoolExecutor() as pool:terms=list(pool.map(create,projects))
    ids=[t["id"] for t in terms];assert len(set(ids))==2
    for p,t in zip(projects,terms):
     code,rows=helper.request(port,"/pty",str(p));assert code==200 and [r["id"] for r in rows]==[t["id"]]
    print("PASS concurrent locations keep independent PTY state",flush=True)
    auth="Basic "+base64.b64encode(("opencode:"+helper.PASSWORD).encode()).decode()
    # Abort several listing clients; subsequent requests must use healthy cached state.
    for p in (projects[0],missing):
     for _ in range(6):
      s=socket.create_connection(("127.0.0.1",port))
      s.sendall(("GET /pty?directory="+urllib.parse.quote(str(p))+" HTTP/1.1\r\nHost: localhost\r\nAuthorization: "+auth+"\r\n\r\n").encode());s.close()
    shutil.rmtree(projects[0])
    for _ in range(3):
     code,rows=helper.request(port,"/pty",str(projects[0]));assert code==200 and [r["id"] for r in rows]==[ids[0]]
    print("PASS cancelled list requests and deleted directory preserve running terminal",flush=True)
    # Two actual WebSocket handshakes to the same retained PTY after directory deletion.
    for _ in range(2):
     s=socket.create_connection(("127.0.0.1",port),timeout=15)
     route="/pty/"+ids[0]+"/connect?directory="+urllib.parse.quote(str(projects[0]))
     req="GET "+route+" HTTP/1.1\r\nHost: localhost:"+str(port)+"\r\nOrigin: http://localhost:"+str(port)+"\r\nAuthorization: "+auth+"\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Version: 13\r\nSec-WebSocket-Key: "+base64.b64encode(os.urandom(16)).decode()+"\r\n\r\n"
     s.sendall(req.encode());reply=s.recv(4096);s.close();assert b"101" in reply.split(b"\r\n",1)[0],reply[:120]
    assert helper.request(port,"/pty",str(projects[0]))[0]==200
    print("PASS WebSocket reconnect preserves terminal after directory deletion",flush=True)
    for route in ("/command","/mcp"):
     assert helper.request(port,route,str(projects[1]))[0]==200
    c=http.client.HTTPConnection("127.0.0.1",port,timeout=15)
    c.request("GET","/event?directory="+urllib.parse.quote(str(projects[1])),headers={"Authorization":auth})
    r=c.getresponse();assert r.status==200 and "text/event-stream" in r.getheader("Content-Type","");c.close()
    print("PASS command, MCP and SSE endpoints remain available",flush=True)
   finally:
    os.killpg(server.pid,signal.SIGTERM);server.wait(timeout=30)
 print("SUMMARY: PTY lazy list OK",flush=True)
if __name__=="__main__":main(pathlib.Path(sys.argv[1]).resolve(strict=True))
