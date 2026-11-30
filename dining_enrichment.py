"""Food enrichment by city/business ID, preserving existing photo publication decisions."""
import json
from pathlib import Path
from food_details import build_food_info
from photo_gallery import canonical
from regional_photo_assets import candidates
ROOT=Path(__file__).resolve().parent
PHOTO_FIELDS=('image','imageOriginal','imageThumb','imageSource','gallery','menuImages')
def apply(snapshot,tables,city):
 names={'danang':'다낭','nhatrang':'나트랑','phuquoc':'푸꾸옥'}
 rows={(tab,str(r.get('업체ID','')).strip()):r for tab in ('맛집','카페')for r in tables.get(tab,[])if str(r.get('도시','')).strip()in ('',names[city])and str(r.get('사이트 노출 대상','')).strip()not in ('숨김','제외','비공개')and(city!='danang'or str(r.get('베스트100 후보'if tab=='맛집'else'베스트50 후보','')).strip()=='선정')}
 try:baseline=json.loads((ROOT/'city-data'/(city+'.json')).read_text(encoding='utf8'))
 except (OSError,ValueError):baseline={'places':[]}
 old={(p['category'],p['sourceId']):p for p in baseline.get('places',[])+baseline.get('hiddenPlaces',[])}
 review=ROOT/'assets/dining-photos/review.json'
 try:pending=json.loads(review.read_text(encoding='utf8'))
 except (OSError,ValueError):pending=[]
 blocked={(r['city'],r['businessId'],canonical(r['url']))for r in pending if not r.get('published')}
 for p in snapshot.get('places',[]):
  identity=(p.get('category'),p.get('sourceId'));row=rows.get(identity)
  if row:
   p.update(build_food_info(row))
   p['foodPhotoCandidates']=candidates(row)
   if p.get('foodHours'):p['hours']=p['foodHours']
  if p.get('category')not in ('맛집','카페'):continue
  before=old.get(identity,{})
  allowed={canonical(before.get('imageOriginal')or before.get('image',''))}|{canonical(x.get('url',''))for x in before.get('gallery',[])}
  def held(url):return (city,p['sourceId'],canonical(url))in blocked and canonical(url)not in allowed
  if before.get('image') or held(p.get('imageOriginal')or p.get('image','')):
   for key in PHOTO_FIELDS:p[key]=before.get(key,[]if key in ('gallery','menuImages')else'')
  p['gallery']=[x for x in p.get('gallery',[])if not held(x.get('url',''))]
 attach_published_photos(snapshot,rows,city)
 return snapshot

def attach_published_photos(snapshot,rows,city):
 try:manifest=json.loads((ROOT/'assets/dining-photos/manifest.json').read_text(encoding='utf8'))
 except (OSError,ValueError):return
 origin=manifest.get('storageOrigin','').rstrip('/');prefix=origin+'/storage/v1/object/public/'+manifest.get('bucket','tripfact-regional-photos')+'/'
 by_id={};aliases={};hash_aliases={}
 for filename in ['assets/regional-photos/manifest.json','assets/dining-photos/manifest.json']:
  try:items=json.loads((ROOT/filename).read_text(encoding='utf8')).get('photos',[])
  except (OSError,ValueError):continue
  for photo in items:
   for key in ['url','thumbUrl']:aliases[canonical(photo.get(key,''))]=canonical(photo.get('originalUrl',''))
   if photo.get('sha256'):hash_aliases[canonical(photo.get('originalUrl',''))]=photo['sha256']
 for photo in manifest.get('photos',[]):
  if photo.get('city')!=city or photo.get('operatorPublished')is not True or not origin.startswith('https://'):continue
  if not all(str(photo.get(k,'')).startswith(prefix)for k in ['url','thumbUrl']):continue
  by_id.setdefault(photo.get('businessId'),[]).append(photo)
 def identity(url):return aliases.get(canonical(url),canonical(url))
 for p in snapshot.get('places',[]):
  if p.get('category')not in ['맛집','카페']:continue
  row=rows.get((p['category'],p.get('sourceId')))
  declared=[canonical(u)for u in candidates(row)]if row else[canonical(u)for u in p.get('foodPhotoCandidates',[])]
  photos=[r for r in by_id.get(p['sourceId'],[])if canonical(r['originalUrl'])in declared]
  photos.sort(key=lambda r:declared.index(canonical(r['originalUrl'])))
  seen={identity(p.get('imageOriginal')or p.get('image',''))};hashes={hash_aliases[k]for k in seen if k in hash_aliases};gallery=[]
  for entry in p.get('gallery',[]):
   key=identity(entry.get('url',''));sha=hash_aliases.get(key)
   if key in seen or(sha and sha in hashes):continue
   gallery.append(entry);seen.add(key)
   if sha:hashes.add(sha)
  p['gallery']=gallery
  for photo in photos:
   key=canonical(photo['originalUrl']);sha=photo.get('sha256')
   if key in seen or(sha and sha in hashes):continue
   seen.add(key)
   if sha:hashes.add(sha)
   entry={k:photo.get(k,'')for k in ['url','width','height','sourceUrl','credit']}
   if photo.get('kind')=='menu':
    if not any(identity(x.get('url',''))==key for x in p.get('menuImages',[])):p.setdefault('menuImages',[]).append(entry)
   elif not p.get('image'):p.update(image=photo['url'],imageOriginal=photo['url'],imageThumb=photo['thumbUrl'],imageSource=photo.get('sourceUrl',''))
   else:p.setdefault('gallery',[]).append(entry)

