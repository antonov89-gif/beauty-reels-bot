#!/usr/bin/env python3
"""List bounded explicit zero-priced anonymous candidates without model calls."""
import decimal,json,re,urllib.request
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*args):return None
try:
 opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
 with opener.open('https://ai-gateway.kilo.ai/api/v1/models',timeout=30) as r:data=json.loads(r.read(8000000))
 rows=[]
 for e in data.get('data',[]):
  mid=e.get('id','');price=e.get('pricing')
  if not isinstance(mid,str) or not re.fullmatch(r'[a-z0-9._-]+/[a-z0-9._-]+:free',mid) or 'kimi' in mid or 'moonshot' in mid:continue
  if not isinstance(price,dict) or not {'prompt','completion'}.issubset(price):continue
  try:
   if not all(decimal.Decimal(str(v))==0 for v in price.values()):continue
  except Exception:continue
  rows.append(mid)
 for i,mid in enumerate(sorted(set(rows))[:30]):print('candidate_'+str(i)+'='+mid)
 print('verified_zero_price_count='+str(len(set(rows))))
except Exception as e:print('catalog_error='+type(e).__name__)
