"""Offline evidence ranking after hard scope checks: BM25 and sparse trigrams."""
import math,re
from collections import Counter

REFUSAL='В базе нет руководства по этому бренду/узлу'
BRANDS={'альянс':'Alliance','примус':'Primus','ипсо':'IPSO','юнимак':'UniMac','unimac':'UniMac','хюбш':'Huebsch','huebsch':'Huebsch','спид квин':'Speed Queen','kromlüks':'Kromlüks','kromluks':'Kromlüks','хайер':'Haier','вязьма':'Вязьма','имеса':'IMESA','imesa':'IMESA','лджи':'LG','lg':'LG',
        **{v.casefold():v for v in ('Miele','Electrolux','Girbau','Primus','IPSO','Fagor','Unox','Rational','Bosch','Samsung','Whirlpool','Alliance','Speed Queen','Zanussi','Asko','Beko','Haier','Hobart','Winterhalter')}}
TYPES=('parts','datasheet','manual','catalog','repair_report')
IGNORE=set('the a an how what where which find show manual document documentation model error code parts catalogue catalog datasheet technical installation repair как какой почему зачем где какая что сколько было были для это на по при или нужно есть мне покажи расскажи найди базе документации каталоге руководство монтаж ремонт запчасти деталировка ттх характеристики артикул код ошибки модель'.split())

def norm(s):
    s=re.sub('[‐‑–—−]','-',s.casefold().replace('ё','е'))
    s=re.sub(r'\bвязьм[ауыое]\b','вязьма',s)
    s=re.sub(r'\b(?:лм|lm)\s*-?\s*(\d+)',r'lm\1',s)
    # Normalise only known Cyrillic factory series, retaining suffixes and controller codes.
    s=re.sub(r'(?<![\w-])(во|вс|вг|вк|лк|ло|лц|лс|лб|кп|кр|л|в)\s*-?\s*(\d{1,5}[а-я]{0,2})(?![\w-])',r'\1-\2',s)
    s=re.sub(r'\bу(?=\d+\b)','y',s) if 'схем' in s else s
    return re.sub(r'\s+',' ',s).strip()

def words(s):return re.findall(r'[а-яa-z0-9]+(?:[.-][а-яa-z0-9]+)*',norm(s))
def brands(s):
    t=norm(s)
    return {b for k,b in BRANDS.items() if re.search(r'(?<!\w)'+re.escape(k)+r'(?!\w)',t)}

def kind(s,default='repair_report'):
    if re.search(r'\b(?:installation|install|wiring|manual|instruction)\b|анкер|анкир|фундамент|крепле|закреп|монтир|монтаж|установк|установить|подключ|заземл|схем|руководств|мануал|инструкци',norm(s)):return 'manual'
    if re.search(r'деталиров|запчаст|запасн\w* част|parts',norm(s)):return 'parts'
    if re.search(r'ттх|datasheet|характеристик',norm(s)):return 'datasheet'
    if re.search(r'\b(?:catalogue|catalog)\b|каталог',norm(s)):return 'catalog'
    if 'документаци' in norm(s):return 'manual'
    return default

def metadata(brand,model,doc_type):
    if not isinstance(brand,str) or not re.fullmatch(r"[\w .&'’()-]{2,80}",brand.strip()) or not isinstance(model,str) or not re.fullmatch(r'[\w.-]{2,60}',model) or doc_type not in TYPES:
        raise ValueError('missing or unsafe document scope')
    return dict(brand=brand,model=model,doc_type=doc_type)

def vector(tokens):
    return Counter(t[i:i+3] for word in tokens for t in [' '+word+' '] for i in range(len(t)-2))

# A named component is a mandatory constraint in service literature. Inflection
# variants are explicit, not applied to numbers, equipment variants or part codes.
COMPONENTS=tuple(re.compile(r'^(?:'+stem+r')[а-яa-z]*$') for stem in (
    'патруб(?:ок|к)|hose','подшипник|bearing','мульд','манометр|gauge','термостат|thermostat','контактор|contactor',
    'прессостат|pressure switch','флан(?:ец|ц)|flange','насос|pump','клапан|valve','барабан|drum','манжет|seal','тэн|heater',
    'калибров|calibrat','монтаж|монтир(?!овк)|install','очист|очищ|чистк|clean','рем(?:ень|н)|belt','шкив|pulley','предохранител|fuse','клемм|terminal','преобразовател|inverter','(?:мотор-?)?редуктор|gearbox'))
def topics(tokens):
    return {i for i,pattern in enumerate(COMPONENTS) if any(pattern.match(t) for t in tokens)}

def rank(rows,query,doc_type,brand=None,model=None):
    if doc_type not in TYPES:return []
    scope=brands(query)
    if brand:scope.add(brand)
    if len(scope)>1 or (kind(query,doc_type)!=doc_type):return []
    tokens=words(query)
    exact={t for t in tokens if any(c.isdigit() for c in t)}
    if model:exact.add(norm(model))
    if not scope and not exact:return []
    required=topics(tokens) if doc_type in ('manual','parts') else set()
    candidates=[]
    for r in rows:
        if r['doc_type']!=doc_type or (scope and r['brand'] not in scope):continue
        if model and norm(model)!=norm(r['model']):continue
        if not scope and norm(r['model']) not in exact:continue
        if brands(r['text'])-{r['brand']}:continue
        body=words(r['text'])
        if not exact.issubset(set(body)|{norm(r['model'])}):continue
        if required and not required<=topics(body):continue
        candidates.append((r,body))
    if not candidates or len({r['brand'] for r,_ in candidates})!=1:return []
    models={norm(r['model']) for r,_ in candidates}
    selected=models & exact
    if len(selected)>1 or (doc_type=='manual' and not selected):return []
    if selected:candidates=[(r,b) for r,b in candidates if norm(r['model']) in selected]
    terms=set(tokens)-IGNORE-set(BRANDS)-models
    if 'монтаж' in tokens and doc_type=='manual':terms.add('монтаж')
    q=vector(terms)
    n=len(candidates)
    avg=max(1,sum(len(b) for _,b in candidates)/n)
    df=Counter(w for _,b in candidates for w in set(b)&terms)
    hits=[]
    for row,body in candidates:
        freq=Counter(body)
        v=vector(body)
        cosine=sum(q[k]*v[k] for k in q)/max(1,math.sqrt(sum(i*i for i in q.values())*sum(i*i for i in v.values())))
        bm=sum(math.log(1+(n-df[w]+.5)/(df[w]+.5))*freq[w]*2.2/(freq[w]+1.2*(.25+.75*len(body)/avg)) for w in terms)
        if terms and not bm and cosine<.16 and not required:continue
        if not terms and not selected and not scope:continue
        if doc_type=='manual' and 'перед' in tokens and any(w.startswith(('монтаж','установк')) for w in tokens):
            if re.search(r'перед\s+(?:монтажом|установкой)\b',norm(row['text'])):bm+=4
        hits.append(dict(row,score=bm+cosine))
    hits.sort(key=lambda x:-x['score'])
    return sorted(hits,key=lambda x:-x["score"])[:5]
