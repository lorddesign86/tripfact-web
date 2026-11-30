"""Food enrichment by city/business ID, preserving existing photo publication decisions."""
import json
from pathlib import Path
from food_details import build_food_info
from photo_gallery import canonical
ROOT=Path(__file__).resolve().parent
PHOTO_FIELDS=('image','imageOriginal','imageThumb','imageSource','gallery','menuImages')
def apply(snapshot,tables,city):
 names={'danang':'다낭','nhatrang':'나트랑','phuquoc':'푸꾸옥'}
 rows={(tab,str(r.get('업체ID','')).strip()):r for tab in ('맛집','카페')for r in tables.get(tab,[])if str(r.get('도시','')).strip()in ('',names[city])}
 try:baseline=json.loads((ROOT/'city-data'/(city+'.json')).read_text(encoding='utf8'))
 except (OSError,ValueError):baseline={'places':[]}
 old={(p['category'],p['sourceId']):p for p in baseline.get('places',[])+baseline.get('hiddenPlaces',[])}
 review=ROOT/'assets/dining-photos/review.json'
 try:pending=json.loads(review.read_text(encoding='utf8'))
 except (OSError,ValueError):pending=[]
 blocked={(r['city'],r['businessId'],canonical(r['url']))for r in pending if not r.get('published')}
 for p in snapshot.get('places',[]):
  identity=(p.get('category'),p.get('sourceId'));row=rows.get(identity)
  if row:p.update(build_food_info(row))
  if p.get('category')not in ('맛집','카페'):continue
  before=old.get(identity,{})
  allowed={canonical(before.get('imageOriginal')or before.get('image',''))}|{canonical(x.get('url',''))for x in before.get('gallery',[])}
  def held(url):return (city,p['sourceId'],canonical(url))in blocked and canonical(url)not in allowed
  if held(p.get('imageOriginal')or p.get('image','')):
   for key in PHOTO_FIELDS:p[key]=before.get(key,[]if key in ('gallery','menuImages')else'')
  p['gallery']=[x for x in p.get('gallery',[])if not held(x.get('url',''))]
 return snapshot
