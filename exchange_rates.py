"""Site-only exchange aggregation from raw evidence; never trust precomputed means."""
import re,unicodedata
from collections import defaultdict
from datetime import datetime,timedelta,timezone
from statistics import median,mean
from urllib.parse import urlparse
NAMES={'danang':['김옌','김가','손하','공항'],'nhatrang':['김청','김빈','나트랑공항'],'phuquoc':['금은방','킹콩마트 옆','푸꾸옥공항','GOOD&GOOD','킹콩마트 앞']}
NOMINAL={'USD':100,'KRW':50000}
def number(x):
 s=str(x).replace(',','').strip();return int(s)if s.isdigit()else None
def location(row,city):
 method=str(row.get('환전 방식','')).strip();shop=str(row.get('환전소(직접 확인)','')).strip()
 text=''.join(c for c in unicodedata.normalize('NFKD',shop).lower()if not unicodedata.combining(c));text=re.sub(r'\s+','',text)
 aliases={'김옌':['김옌','킴옌','kimyen'],'김가':['김가','킴가','킴기아','kimgia','kimga'],'손하':['손하','소안하','sonha','soanha'],'김청':['김청','킴청','kimchung'],'김빈':['김빈','킴빈','kimvinh']}
 found=[name for name in NAMES[city]if any(a in text for a in aliases.get(name,[re.sub(r'\s+','',name).lower()]))]
 if '공항'in text or method in ['공항','나트랑공항','푸꾸옥공항']:return next(n for n in NAMES[city]if '공항'in n)
 if len(found)==1:return found[0]
 return method if method in NAMES[city]else method if method in ['트래블카드','계좌이체환전','금은방']else'미분류'
def aggregate(rows,city,today=None):
 end=today or datetime.now(timezone(timedelta(hours=9))).date();start=(end-timedelta(days=6)).isoformat();end=end.isoformat();groups=defaultdict(list);excluded=[]
 def reject(row,reason):excluded.append({'id':row.get('식별ID',''),'source':row.get('출처 링크',''),'currency':row.get('화폐'),'value':row.get('받은 동(VND)'),'reason':reason})
 for row in rows:
  if not start<=str(row.get('글 작성일',''))<=end or row.get('분류')not in ['실거래 후보','환율 언급']:continue
  cur=row.get('화폐');value=number(row.get('받은 동(VND)'));basis=number(row.get('기준 금액'));date=str(row.get('환전일(직접 확인)','')).strip();url=urlparse(row.get('출처 링크',''))
  if cur not in NOMINAL or basis!=NOMINAL.get(cur)or not value or url.scheme!='https'or not url.hostname:reject(row,'invalid_basis_or_source');continue
  if re.fullmatch(r'20\d{2}-\d{2}-\d{2}',date)and not start<=date<=end:reject(row,'outside_exchange_window');continue
  quote=str(row.get('근거 문장',''))
  if '?'in quote or '？'in quote:reject(row,'question_not_exchange');continue
  if re.search(r'(?:달러|USD|\$).{0,12}\+.{0,12}(?:만원|원)|(?:만원|원).{0,12}\+.{0,12}(?:달러|USD|\$)',quote,re.I):reject(row,'mixed_currency_total');continue
  comment=re.match(r'댓글 기록 ([a-f0-9]{16})',str(row.get('확인 사유','')))
  source=url._replace(query='',fragment='').geturl();groups[cur,source,comment[1]if comment else''].append((row,value,location(row,city)))
 samples=[]
 for (cur,source,comment),group in groups.items():
  values={v for _,v,_ in group}
  if len(values)!=1:
   for row,_,_ in group:reject(row,'conflicting_source')
   continue
  labels={label for _,_,label in group if label!='미분류'}
  label=next(iter(labels))if len(labels)==1 else'미분류';samples.append((cur,group[0][1],label,group[0][0]))
 centers={}
 for cur in NOMINAL:
  values=[v for c,v,_,_ in samples if c==cur]
  if len(values)>=3 or(len(values)==2 and max(values)<=min(values)*1.2):centers[cur]=median(values)
 accepted=[]
 for cur,value,label,row in samples:
  center=centers.get(cur)
  # Require a local peer group; quarantine deviations >20%, high and low alike.
  if center is None or abs(value-center)>center*.20:reject(row,'insufficient_peers'if center is None else'outside_median_20pct');continue
  accepted.append((cur,value,label))
 rates=[];headlines={}
 for cur,nominal in NOMINAL.items():
  for cat in [*NAMES[city],'트래블카드','계좌이체환전','미분류']:
   vals=[v for c,v,k in accepted if c==cur and k==cat]
   rates.append({'category':cat,'currency':cur,'nominal':nominal,'posts':len(vals),'mean_vnd':mean(vals)if vals else None,'from':start,'to':end})
  shops=[v for c,v,k in accepted if c==cur and k in NAMES[city]and '공항'not in k]
  vals=shops or[v for c,v,k in accepted if c==cur and k not in ['트래블카드','계좌이체환전']and '공항'not in k]
  if vals:headlines[cur]={'category':'금은방'if shops else'환전 참고','currency':cur,'nominal':nominal,'posts':len(vals),'mean_vnd':mean(vals),'from':start,'to':end}
 locations=[dict(r,location=r['category'])for r in rates if r['category']in NAMES[city]and r['posts']]
 return {'rates':rates,'exchange_locations':locations,'exchange_average':headlines,'exchange_names':NAMES[city],'exchange_validation':{'version':1,'window':[start,end],'accepted':len(accepted),'excluded':len(excluded)}},excluded,centers
def apply(snapshot,rows,latest,city,today=None):
 data,audit,centers=aggregate(rows,city,today);end=data['exchange_validation']['window'][1]
 for name in NAMES[city]:
  for cur,nominal in NOMINAL.items():
   if any(r['location']==name and r['currency']==cur for r in data['exchange_locations']):continue
   candidates=[r for r in latest if r.get('환전장소')==name and r.get('기준금액')==('100달러'if cur=='USD'else'5만원')and re.fullmatch(r'20\d{2}-\d{2}-\d{2}',str(r.get('확인일','')))and r['확인일']<=end and number(r.get('최근 확인 VND'))and str(r.get('출처 링크','')).startswith('https://')]
   if not candidates or cur not in centers:continue
   r=max(candidates,key=lambda r:r['확인일']);value=number(r['최근 확인 VND'])
   if abs(value-centers[cur])>centers[cur]*.2:continue
   data['exchange_locations'].append(dict(location=name,currency=cur,nominal=nominal,posts=1,mean_vnd=value,basis='latest_known',source_date=r['확인일'],source_url=r['출처 링크'],**{'from':r['확인일'],'to':r['확인일']}))
 snapshot.update(data);return audit
