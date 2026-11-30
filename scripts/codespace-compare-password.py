#!/usr/bin/env python3
import hmac,pathlib,shlex,sys
p=pathlib.Path.home()/'.config/opencode-server.env'
lines=p.read_text().splitlines()
vals=[shlex.split(x.partition('=')[2]) for x in lines if x.startswith('OPENCODE_SERVER_PASSWORD=')]
ok=len(vals)==1 and len(vals[0])==1 and hmac.compare_digest(vals[0][0].encode(),sys.stdin.buffer.read())
print('actions_password_matches_stored='+str(ok))
