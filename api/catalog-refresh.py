"""Authenticated refresh only. Ordinary city navigation never invokes this endpoint."""
import json,hmac,os
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs,urlparse
from catalog_cache import rpc,publish
from article_service import database_url,request_json

def prepare_city(city):
 import importlib.util
 from pathlib import Path
 spec=importlib.util.spec_from_file_location('catalog_refresh_renderer',Path(__file__).with_name('catalog.py'))
 module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
 html,source,status=module.render_catalog_uncached(city,live=True)
 return html,source,status,(module.START,module.END)

class handler(BaseHTTPRequestHandler):
 def do_GET(self):self.reply(405,{'error':'post_required'})
 def do_POST(self):
  city=parse_qs(urlparse(self.path).query).get('city',[''])[0]
  if city not in ['danang','nhatrang','phuquoc']:self.reply(400,{'error':'invalid_city'});return
  auth=self.headers.get('Authorization','')
  if not auth.startswith('Bearer ')or len(auth)>10000:self.reply(401,{'error':'unauthorized'});return
  token=auth[7:];authorized=False
  try:
   secret=os.environ.get('CRON_SECRET','').strip()
   if secret and hmac.compare_digest(token,secret):authorized=True
   elif len(token)==64:authorized=rpc('tripfact_catalog_cache_authorized',{'p_token':token})is True
   else:
    key=os.environ['NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY'].strip()
    authorized=request_json(database_url()+'/rest/v1/rpc/tripfact_is_admin',{}, {'apikey':key,'Authorization':auth},timeout=5)is True
  except Exception:authorized=False
  if not authorized:self.reply(403,{'error':'forbidden'});return
  claimed=False
  try:
   claimed=rpc('tripfact_catalog_cache_claim',{'p_city':city})is True
   if not claimed:self.reply(202,{'city':city,'state':'already_refreshing'});return
   html,source,status,markers=prepare_city(city)
   if source!='sheets'or status!='connected':raise RuntimeError('Fresh sheet data unavailable')
   snapshot=json.loads(html.split(markers[0],1)[1].split(markers[1],1)[0])
   publish(city,html,snapshot['imported_at'])
   self.reply(200,{'city':city,'state':'prepared','source_updated_at':snapshot['imported_at']})
  except Exception as error:
   print('Catalog refresh failed: '+city+' '+type(error).__name__,flush=True)
   self.reply(503,{'city':city,'error':'refresh_failed_previous_page_retained'})
  finally:
   if claimed:
    try:rpc('tripfact_catalog_cache_release',{'p_city':city})
    except Exception:pass
 def reply(self,status,data):
  body=json.dumps(data).encode();self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(body)
