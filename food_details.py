"""Selected food business facts; retain source limitations, never invent prices."""
import re
from urllib.parse import urlparse
from business_overrides import public_url

FIELDS=('메뉴 해시태그','영업시간 강점 해시태그','메뉴판 URL','영업정보 추가 안내','영업시간 출처 URL','영업시간 확인일','메뉴 표시문구','사이트 소개문','선택 포인트 해시태그','메뉴·특징 출처 URL','메뉴·특징 근거 구분','메뉴·특징 확인일','대표메뉴·구글 주요언급','업체특징·선택 포인트','구글 후기 주요언급 수치','특징 수집상태','특징 확인일','구글 특징 근거 URL','에어컨·좌석 구분','에어컨 확인 근거','커피·디저트 강점','뷰·사진 포인트','좌석·가족·작업 적합성','혼잡·방문 전 확인')

def menu_url(value):
 value=str(value or '').strip();parsed=urlparse(value)
 return value if parsed.scheme in ('https','http')and parsed.hostname and not parsed.username and not parsed.password else ''

def parts(value):return [x.strip()for x in re.split(r'\s+·\s+|\n|;',str(value))if x.strip()]

def mention_pairs(value):
 result=[]
 for item in parts(value):
  match=re.fullmatch(r'(.+?)\s*([0-9][0-9,]*)건',item)
  if match:
   pair=(match[1].strip(),int(match[2].replace(',','')))
   if pair not in result:result.append(pair)
 return result

def display_mentions(value,counts):
 known=set(mention_pairs(counts));result=[]
 for item in parts(value):
  match=re.fullmatch(r'(.+?)\s*([0-9][0-9,]*)건',item)
  if match and known:
   item=f"구글 후기에서 {match[1].strip()} {int(match[2].replace(',','')):,}건 언급"
  if item not in result:result.append(item)
 return ' · '.join(result)

def card_lines(values):
 lines=[]
 for value in values:
  for item in parts(value):
   if re.search(r'확인\s*필요|미확인|추가\s*확인|대조\s*필요|대표\s*여부|수집\s*상태|분석\s*부족|업종\s*분류|검토용|https?://',item):continue
   item=re.sub(r'^(?:구글\s*등록\s*업종|음식\s*종류|공식\s*안내|외부\s*안내자료)\s*[:：]\s*','',item)
   item=re.sub(r'구글\s*후기에서\s*','',item)
   item=re.sub(r'\s*[\d,]+\s*건(?:\s*언급)?','',item).strip()
   if item and item not in lines and not any(item in existing or existing in item for existing in lines):lines.append(item)
 return lines[:2]

def ranked_menus(menu,counts):
 # Explicit menu entries plus recognizable dishes in the wider keyword table.
 nonmenu=re.compile(r'staff|service|owner|customer|view|seat|music|atmosphere|revisit|crowd|price|menu|restaurant|coffee shop|taste|friendly|delicious|직원|친절|사장|주인|고객|한국인|전망|좌석|음악|분위기|재방문|가격|서비스|메뉴',re.I)
 dish=re.compile(r'반쎄오|반세오|분짜|반미|모닝글로리|쌀국수|분보|까오러우|화이트로즈|완탕|볶음밥|스프링롤|스프링 롤|춘권|죽|국수|해산물|새우|가리비|굴|랍스터|로브스터|쭈꾸미|문어|조개|피자|파스타|스테이크|초밥|사시미|커피|라떼|카푸치노|아메리카노|에스프레소|케이크|크로와상|크루아상|토스트|샌드위치|빙수|스무디|주스|와플|푸딩|rice|noodle|spring roll|porridge|banh|bánh|pho|phở|bun cha|bún chả|cao lau|cao lầu|mi quang|mì quảng|wonton|pancake|pizza|pasta|steak|sushi|sashimi|shrimp|prawn|lobster|scallop|clam|squid|octopus|curry|madras|tikka|naan|coffee|latte|cappuccino|espresso|cake|croissant|toast|sandwich|smoothie|juice|waffle|pudding',re.I)
 chosen={}
 for label,count in mention_pairs(menu):
  if not nonmenu.search(label):chosen[label]=max(chosen.get(label,0),count)
 for label,count in mention_pairs(counts):
  if label in menu or dish.search(label):
   if not nonmenu.search(label):chosen[label]=max(chosen.get(label,0),count)
 return [{'name':label,'mentions':count}for label,count in sorted(chosen.items(),key=lambda x:-x[1])]

def build_food_info(row):
 detail={key:str(row.get(key,'')).strip()for key in FIELDS if str(row.get(key,'')).strip()}
 menu=detail.get('메뉴 표시문구')or detail.get('대표메뉴·구글 주요언급')or str(row.get('코스·메뉴','')).strip()
 choice=detail.get('사이트 소개문')or detail.get('업체특징·선택 포인트')or str(row.get('시설·서비스','')).strip()
 counts=detail.get('구글 후기 주요언급 수치','')
 display=display_mentions(menu,counts)
 feature=display_mentions(choice,counts)
 cafe_values=[detail.get(k,'')for k in ['커피·디저트 강점','뷰·사진 포인트','에어컨·좌석 구분','좌석·가족·작업 적합성']]
 # Separate menu mentions from verified representative dishes. No verification badge is generated.
 lines=card_lines(card_lines([display])[:1]+card_lines([feature,*cafe_values,str(row.get('음식국가·종류',''))]))
 urls=[]
 for key in ['메뉴·특징 출처 URL','구글 특징 근거 URL','특징 근거 URL']:
  for value in re.findall(r'https://[^\s<>]+',str(row.get(key,''))):
   url=public_url(value)
   if url and url not in urls:urls.append(url)
 def tags(key):
  values=re.findall(r'#([^#\s]+)',detail.get(key,''))
  if not values:values=re.split(r'[,;\n]+',detail.get(key,''))
  return list(dict.fromkeys(t.strip().lstrip('#')for t in values if t.strip()and not re.search(r'확인|검토|미상|수집|분석부족|업종분류',t.replace(' ',''))))
 menu_tags=tags('메뉴 해시태그');feature_tags=tags('선택 포인트 해시태그');hours_tags=tags('영업시간 강점 해시태그')
 return {'foodMenuTags':menu_tags,'foodFeatureTags':feature_tags,'foodHoursTags':hours_tags,'foodHours':str(row.get('영업시간','')).strip(),'foodMenuUrl':menu_url(detail.get('메뉴판 URL','')),'foodHoursNote':' · '.join(card_lines([detail.get('영업정보 추가 안내','')])),'menuSummary':menu,'menuDisplay':display,'services':choice,'choiceDisplay':feature,'foodDetail':detail,'foodCardLines':lines,
         'mentionDisplay':'\n'.join(f'구글 후기에서 {label} {count:,}건 언급'for label,count in mention_pairs(counts)),
         'featureUrls':urls,'menuRanking':[] if detail.get('메뉴 표시문구') else ranked_menus(menu,counts),'foodMenuText':' · '.join(card_lines([menu])),'foodChoiceText':' · '.join(card_lines([choice])),'foodTags':list(dict.fromkeys(menu_tags+feature_tags+hours_tags))}
