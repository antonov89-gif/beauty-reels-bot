#!/usr/bin/env bash
# =============================================================================
# check-api.sh — проверка защиты API OpenCode.
#
# Использование:
#   check-api.sh BASE_URL local      # без пароля: все эндпоинты -> 401;
#                                    # если OPENCODE_SERVER_PASSWORD задан — ещё и с паролем: JSON 200
#   check-api.sh BASE_URL external   # без пароля -> 401 на всех эндпоинтах,
#                                    # с паролем -> 200 и JSON на /global/health
#
# Пароль берётся из OPENCODE_SERVER_PASSWORD и не передаётся в аргументах.
# --deep разрешён только для loopback; он создаёт и сохраняет отдельную
# тестовую сессию без вызова LLM и проверяет API, SSE и web route.
# Переменные CHECK_ATTEMPTS (по умолчанию 1) и CHECK_DELAY (сек, по умолчанию 5)
# задают повторы — нужны, пока публичный порт «прогревается».
# Код возврата: 0 — все проверки пройдены, иначе 1.
# =============================================================================
set -euo pipefail

BASE="${1:?usage: check-api.sh BASE_URL local|external}"
MODE="${2:?usage: check-api.sh BASE_URL local|external [--deep]}"
DEEP="${3:-}"
[ -z "$DEEP" ] || [ "$DEEP" = '--deep' ] || { echo 'invalid check option' >&2; exit 2; }
BASE="${BASE%/}"
if [ "$DEEP" = '--deep' ]; then
  [ "$MODE" = local ] && [[ "$BASE" =~ ^http://127\.0\.0\.1:[0-9]+$ ]] || { echo 'deep check requires loopback HTTP' >&2; exit 2; }
fi
ATTEMPTS="${CHECK_ATTEMPTS:-1}"
DELAY="${CHECK_DELAY:-5}"
ENDPOINTS="/global/health /session /event /file /doc /config /project /path /find /agent /skill"

case "$MODE" in local|external) ;; *) echo "режим: local|external" >&2; exit 2 ;; esac

TMP="$(mktemp)"
trap 'rm -f "$TMP"' EXIT

check_noauth() {
  local ep code bad=0
  for ep in $ENDPOINTS; do
    code="$(curl -s -o "$TMP" -w '%{http_code}' -m 15 "$BASE$ep")" || code=000
    echo "без пароля  $ep -> HTTP $code"
    [ "$code" = "401" ] || bad=1
  done
  return $bad
}

check_auth() {
  local code
  if [ -z "${OPENCODE_SERVER_PASSWORD:-}" ]; then
    echo "с паролем: переменная OPENCODE_SERVER_PASSWORD пуста"
    return 1
  fi
  OPENCODE_CHECK_BASE="$BASE" python3 - <<'PY'
import base64,http.client,json,os,sys
from urllib.parse import urlsplit
try:
 u=urlsplit(os.environ['OPENCODE_CHECK_BASE']);cls={'http':http.client.HTTPConnection,'https':http.client.HTTPSConnection}[u.scheme]
 if not u.hostname or u.username or u.password or u.query or u.fragment:raise ValueError('invalid_base')
 c=cls(u.hostname,u.port,timeout=15);auth=base64.b64encode(('opencode:'+os.environ['OPENCODE_SERVER_PASSWORD']).encode()).decode()
 c.request('GET',u.path.rstrip('/')+'/global/health',headers={'Authorization':'Basic '+auth});r=c.getresponse();obj=json.loads(r.read(8192));c.close()
 print('authenticated_health_http='+str(r.status));sys.exit(0 if r.status==200 and isinstance(obj,dict) and obj.get('healthy') is True else 1)
except Exception:print('authenticated_health_http=unavailable');sys.exit(1)
PY
}

run_once() {
  local rc=0
  check_noauth || rc=1
  # С паролем проверяем в режиме external всегда, в режиме local — если пароль задан
  if [ "$MODE" = "external" ] || [ -n "${OPENCODE_SERVER_PASSWORD:-}" ]; then
    check_auth || rc=1
  fi
  return $rc
}

deep_check() {
  OPENCODE_CHECK_BASE="$BASE" python3 - <<'PY'
import base64,http.client,json,os,re,sys
from urllib.parse import urlsplit,quote
base=urlsplit(os.environ['OPENCODE_CHECK_BASE']);password=os.environ.get('OPENCODE_SERVER_PASSWORD','')
if not password:raise SystemExit('deep_check_missing_auth')
auth='Basic '+base64.b64encode(('opencode:'+password).encode()).decode()
directory=os.environ.get('OPENCODE_CHECK_DIRECTORY') or ('/workspaces/codespaces-blank' if os.path.isdir('/workspaces/codespaces-blank') else os.path.expanduser('~'))
if not directory.startswith('/') or '\x00' in directory:raise SystemExit('invalid_test_directory')
query='?directory='+quote(directory,safe='')
def request(path,method='GET',body=None,stream=False):
 c=http.client.HTTPConnection(base.hostname,base.port,timeout=5)
 try:
  headers={'Authorization':auth}
  if body is not None:headers['Content-Type']='application/json'
  c.request(method,path,body=body,headers=headers);r=c.getresponse()
  data=r.readline(4096) if stream else r.read(1048577)
  if len(data)>1048576:raise ValueError('response_too_large')
  return r.status,r.getheader('Content-Type','').split(';')[0].lower(),r.getheader('Content-Disposition','').split(';')[0].lower(),data
 finally:c.close()
def emit(k,v):print(k+'='+str(v),flush=True)
def require(ok,reason):
 if not ok:raise RuntimeError(reason)
try:
 status,ct,cd,data=request('/session'+query);require(status==200 and ct=='application/json' and isinstance(json.loads(data),list),'session_list_failed');emit('session_list','PASS')
 status,ct,cd,data=request('/session/status'+query);require(status==200 and ct=='application/json','session_status_failed');statuses=json.loads(data);require(isinstance(statuses,dict),'session_status_invalid');emit('session_non_idle',sum(1 for v in statuses.values() if isinstance(v,dict) and v.get('type')!='idle'));emit('session_status_scope','TEST_DIRECTORY_ONLY')
 status,ct,cd,data=request('/event'+query,stream=True);require(status==200 and ct=='text/event-stream','sse_headers_failed');require(bool(data),'sse_empty');emit('sse','PASS')
 body=json.dumps({'title':'Arena connectivity check no model call'}).encode();status,ct,cd,data=request('/session'+query,'POST',body);require(status in (200,201) and ct=='application/json','test_session_create_failed');obj=json.loads(data);sid=obj.get('id','');require(isinstance(sid,str) and re.fullmatch(r'ses_[A-Za-z0-9_-]+',sid),'test_session_id_invalid');emit('test_session_create','PASS')
 status,ct,cd,data=request('/session/'+sid+query);require(status==200 and ct=='application/json' and json.loads(data).get('id')==sid,'test_session_read_failed');emit('test_session_read','PASS');emit('api_session_content_type',ct);emit('api_session_disposition',cd or 'none')
 web='/'+base64.urlsafe_b64encode(directory.encode()).decode().rstrip('=')+'/session/'+sid
 status,ct,cd,data=request(web);emit('web_route_status',status);emit('web_route_content_type',ct or 'none');emit('web_route_disposition',cd or 'none')
 require(status==200 and ct=='text/html' and b'<html' in data.lower(),'web_route_not_html');emit('web_session_route','PASS')
 emit('llm_calls','0');emit('test_session_retained','YES')
except Exception as e:
 emit('deep_check','FAILED');emit('failure_class',type(e).__name__)
 if isinstance(e,RuntimeError) and re.fullmatch(r'[a-z_]+',str(e)):emit('failure_step',str(e))
 sys.exit(1)
PY
}

for i in $(seq 1 "$ATTEMPTS"); do
  echo "--- попытка $i из $ATTEMPTS ($MODE: $BASE)"
  if run_once; then
    if [ "$DEEP" = '--deep' ]; then deep_check || exit 1; fi
    echo "OK: проверка защиты API пройдена ($MODE)"
    exit 0
  fi
  [ "$i" -lt "$ATTEMPTS" ] && sleep "$DELAY"
done

echo "ОШИБКА: проверка защиты API не пройдена ($MODE)" >&2
exit 1
