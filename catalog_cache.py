"""Prepared full-page cache: page requests never read Google Sheets."""
import base64,gzip,hashlib,json,os,time
from pathlib import Path
from urllib.parse import urlencode
ROOT=Path(__file__).resolve().parent
MEMORY={}
def version():
 h=hashlib.sha256(b'catalog-cache-v1')
 for name in ['catalog_cache.py','assets/dining-photos/manifest.json','assets/regional-photos/manifest.json','festival-schedules.json','catalog-template.html','api/catalog.py','sheet_data.py','food_details.py','dining_enrichment.py','exchange_rates.py','business_edits.py','photo_gallery.py','regional_photo_assets.py']:
  p=ROOT/name
  if p.exists():h.update(p.read_bytes())
 return h.hexdigest()[:24]
def rpc(name,data,timeout=4):
 from article_service import database_url,request_json
 key=os.environ.get('SUPABASE_SERVICE_ROLE_KEY','').strip()
 if not key:raise RuntimeError('Cache server key unavailable')
 headers={'apikey':key}
 if key.startswith('eyJ'):headers['Authorization']='Bearer '+key
 return request_json(database_url()+'/rest/v1/rpc/'+name,data,headers,timeout=timeout)
def cached(city):
 build=version();entry=MEMORY.get(city)
 if entry and entry['expires']>time.monotonic()and entry['version']==build:return entry['html']
 try:
  row=rpc('tripfact_catalog_cache_get',{'p_city':city,'p_version':build},timeout=1.5)
  if not row:
   MEMORY[city]={'html':None,'version':build,'expires':time.monotonic()+10};return None
  raw=base64.b64decode(row['html_gzip'],validate=True)
  if len(raw)>5000000:return None
  html=gzip.decompress(raw).decode('utf8')
  if len(html)>16000000:return None
  MEMORY[city]={'html':html,'version':build,'expires':time.monotonic()+20}
  return html
 except Exception:
  MEMORY[city]={'html':None,'version':build,'expires':time.monotonic()+10};return None

def publish(city,html,updated_at):
 encoded=base64.b64encode(gzip.compress(html.encode('utf8'),compresslevel=6)).decode('ascii')
 rpc('tripfact_catalog_cache_put',{'p_city':city,'p_version':version(),'p_html_gzip':encoded,'p_source_updated_at':updated_at},timeout=10)
 MEMORY.pop(city,None)
