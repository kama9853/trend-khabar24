import json, re, html, time, io, unicodedata, urllib.request, urllib.parse, urllib.error
from pathlib import Path
from PIL import Image, ImageOps, ImageStat

ROOT = Path(__file__).resolve().parent
CONTENT = ROOT / 'content'
OUTPUT = ROOT / 'public' / 'images'
VERSION = 10
HEADERS = {'User-Agent': 'TrendKhabar24/10.0 (https://github.com/kama9853/trend-khabar24)'}
COMMONS = 'https://commons.wikimedia.org/w/api.php'
CACHE = {}
BAD = re.compile(r'blank|signature|autograph|placeholder|white square|coat of arms|\bchart\b|\bgraph\b|\bdiagram\b|\bmap\b|watermark', re.I)
STOP = set('the and with from news latest today breaking trending photo image reference file jpg jpeg png webp new update official'.split())
GENERIC = set('team game sports football cricket movie film concert album poster logo stage city weather police accident event world cup school building factory fire market technology tournament league'.split())

def clean(s):
    return html.unescape(re.sub(r'<[^>]+>', '', str(s or ''))).strip()

def norm(s):
    return unicodedata.normalize('NFKC', clean(s)).replace('_', ' ').casefold()

def words(s):
    return {w for w in re.findall(r'[^\W_]+', norm(s)) if len(w)>=2 and not w.isdigit() and w not in STOP}

def request(url, limit=32*1024*1024):
    if urllib.parse.urlsplit(url).scheme != 'https': raise ValueError('HTTPS required')
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=20) as r:
                data = r.read(limit+1)
            if len(data)>limit: raise ValueError('Response too large')
            return data
        except urllib.error.HTTPError as e:
            if e.code not in (429,500,502,503,504) or attempt==2: raise
            time.sleep(max(5*(attempt+1), int(e.headers.get('Retry-After','0')) if e.headers.get('Retry-After','').isdigit() else 0))
        except (urllib.error.URLError, TimeoutError):
            if attempt==2: raise
            time.sleep(3*(attempt+1))

def api(url, params):
    address = url+'?'+urllib.parse.urlencode(params)
    if address not in CACHE:
        data=json.loads(request(address,8*1024*1024))
        if 'error' in data: raise ValueError(str(data['error']))
        CACHE[address]=data
    return CACHE[address]

def license_ok(name,url,author):
    return name=='Public domain' or (url.startswith('https://creativecommons.org/') and (name=='CC0' or bool(author and re.fullmatch(r'CC BY(?:-SA)? [234]\.0',name))))

def commons(q, filename=None):
    p=dict(action='query',prop='imageinfo',iiprop='url|size|mime|extmetadata',iiurlwidth=1200,format='json',formatversion=2)
    if filename: p['titles']='File:'+filename.removeprefix('File:')
    else: p.update(generator='search',gsrsearch=q+' filetype:bitmap',gsrnamespace=6,gsrlimit=20)
    for page in api(COMMONS,p).get('query',{}).get('pages',[]):
        for i in page.get('imageinfo',[])[:1]:
            m=i.get('extmetadata',{}); g=lambda k:clean(m.get(k,{}).get('value',''))
            name,url,author=g('LicenseShortName'),g('LicenseUrl'),g('Artist')
            if not license_ok(name,url,author) or g('Restrictions') or 'non-commercial' in g('Permission').lower(): continue
            if i.get('width',0)<600 or i.get('height',0)<300 or i.get('mime') not in ('image/jpeg','image/png','image/webp'): continue
            yield dict(title=page.get('title',''),description=g('ImageDescription')[:2000],url=i.get('thumburl') or i.get('url'),source=i.get('descriptionurl',''),license=name,license_url=url,author=author)

def openverse(q):
    for i in api('https://api.openverse.org/v1/images/',dict(q=q,license='cc0,pdm,by,by-sa',page_size=20,mature='false')).get('results',[]):
        u=urllib.parse.urlsplit(i.get('url') or '')
        if u.hostname!='upload.wikimedia.org': continue
        parts=u.path.split('/')
        filename=parts[-2] if 'thumb' in parts else parts[-1]
        if filename: yield from commons(q,urllib.parse.unquote(filename))

def wikipedia(q,lang):
    if not re.fullmatch('[a-z]{2,3}',lang): lang='en'
    for page in api(f'https://{lang}.wikipedia.org/w/api.php',dict(action='query',titles=q,redirects=1,prop='pageimages|langlinks',piprop='name',pilicense='free',lllang='en',format='json',formatversion=2)).get('query',{}).get('pages',[]):
        if page.get('missing') or norm(page.get('title'))!=norm(q): continue
        if page.get('pageimage'): yield from commons(q,page['pageimage'])
        for link in page.get('langlinks',[]):
            english=link.get('title') or link.get('*')
            if english and lang!='en': yield from commons(english)

def wikidata(q,lang):
    for language in dict.fromkeys([lang,'en']):
        hits=api('https://www.wikidata.org/w/api.php',dict(action='wbsearchentities',search=q,language=language,limit=5,format='json')).get('search',[])
        hits=[h for h in hits if norm(h.get('label'))==norm(q)]
        if len(hits)!=1: continue
        eid=hits[0].get('id','')
        if not re.fullmatch('Q[0-9]+',eid): continue
        entity=api('https://www.wikidata.org/w/api.php',dict(action='wbgetentities',ids=eid,props='claims',format='json')).get('entities',{}).get(eid,{})
        for claim in entity.get('claims',{}).get('P18',[]):
            f=claim.get('mainsnak',{}).get('datavalue',{}).get('value')
            if isinstance(f,str): yield from commons(q,f)

def queries(a):
    out=[]
    for v in (a.get('image_query'),a.get('topic'),a.get('title')):
        for s in (v if isinstance(v,list) else re.split(r'[,;|\n]',str(v or ''))):
            s=str(s).strip()
            if s and len(s)<=180: out.append(s)
    return list(dict.fromkeys(out))

def score(a,q,r):
    title=r.get('title',''); desc=r.get('description',''); context=norm(' '.join(queries(a))); candidate=norm(title+' '+desc)
    if BAD.search(title): return 0
    if 'jeep' in context and ('jeep' not in candidate or re.search(r'aircraft|airplane|grumman|torpedo bomber',candidate)): return 0
    required=words(q)-GENERIC; tw=words(title); dw=words(desc)
    if len(required)<2: return 0
    if required<=tw: return 100
    if required<=tw|dw and len(required&tw)>=2: return 85
    return 0

def save(data,slug):
    with Image.open(io.BytesIO(data)) as im:
        if im.width*im.height>40000000: raise ValueError('Pixel limit')
        im=ImageOps.exif_transpose(im).convert('RGB')
        if im.width<300 or im.height<200 or max(ImageStat.Stat(im).stddev)<5: raise ValueError('Small or blank image')
        im.thumbnail((1200,800),Image.Resampling.LANCZOS)
        f=slug+'.jpg'; tmp=OUTPUT/(slug+'.tmp'); im.save(tmp,'JPEG',quality=85,optimize=True); tmp.replace(OUTPUT/f)
        return f

def fallback(a):
    category=html.escape(str(a.get('category') or 'News')); f=a['slug']+'.svg'
    (OUTPUT/f).write_text(f'<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="675"><rect width="1200" height="675" fill="#142b48"/><circle cx="1050" cy="120" r="260" fill="#254b70"/><g fill="white" text-anchor="middle" font-family="sans-serif"><text x="600" y="280" font-size="52">{category}</text><text x="600" y="400" font-size="54">TREND KHABAR 24</text><text x="600" y="480" font-size="24">NEWS ILLUSTRATION</text></g></svg>',encoding='utf-8')
    return dict(path='images/'+f,alt='News illustration: '+str(a.get('category','News')),source='',author='Trend Khabar 24',license='',license_url='',fallback=True,image_version=VERSION)

def create(a):
    lang=str(a.get('language') or 'en'); lang=lang if re.fullmatch('[a-z]{2,3}',lang) else 'en'; seen=set()
    for q in queries(a):
        for provider in (lambda:commons(q),lambda:wikipedia(q,lang),lambda:wikidata(q,lang),lambda:openverse(q)):
            try:
                candidates=[]
                for r in provider():
                    u=urllib.parse.urlsplit(r.get('url') or '')
                    s=score(a,q,r)
                    if u.scheme=='https' and u.hostname=='upload.wikimedia.org' and s>=85: candidates.append((s,r))
                for s,r in sorted(candidates,key=lambda x:x[0],reverse=True):
                    if r['url'] in seen: continue
                    seen.add(r['url'])
                    try:
                        f=save(request(r['url']),a['slug']); print('FOUND',a['slug'],r['title'],flush=True)
                        return dict(path='images/'+f,alt='Reference image: '+r['title'].removeprefix('File:'),source=r['source'],author=r['author'],license=r['license'],license_url=r['license_url'],fallback=False,modified=True,search_query=q,file_title=r['title'],image_version=VERSION,relevance_score=s)
                    except Exception as e: print('Download warning:',e,flush=True)
            except Exception as e: print('Search warning:',e,flush=True)
            time.sleep(.5)
    return fallback(a)

def write(p,a):
    tmp=p.with_suffix('.json.tmp'); tmp.write_text(json.dumps(a,ensure_ascii=False,indent=2),encoding='utf-8'); tmp.replace(p)

def main():
    OUTPUT.mkdir(parents=True,exist_ok=True); counts=dict(real=0,fallback=0,existing=0,errors=0); pending=[]
    for p in CONTENT.glob('*.json'):
        try:
            a=json.loads(p.read_text(encoding='utf-8'))
            if not a.get('published'): continue
            if not re.fullmatch(r'[a-zA-Z0-9_-]+',a['slug']): raise ValueError('Invalid slug')
            old=a.get('image') or {}; old=old if isinstance(old,dict) else {}; path=old.get('path','')
            if old.get('image_version')==VERSION and not old.get('fallback') and re.fullmatch(r'images/[a-zA-Z0-9_-]+\.jpg',path) and (ROOT/'public'/path).is_file() and license_ok(old.get('license',''),old.get('license_url',''),old.get('author','')):
                counts['existing']+=1; continue
            pending.append((p,a))
        except Exception as e: counts['errors']+=1; print('Article error:',p.name,e,flush=True)
    pending.sort(key=lambda x: str(x[1].get('created_at') or x[1].get('date') or ''),reverse=True)
    for n,(p,a) in enumerate(pending,1):
        try:
            print('PROCESSING',n,'/',len(pending),a['slug'],flush=True)
            a['image']=create(a); a['image_retry_at']=time.time(); write(p,a); counts['fallback' if a['image']['fallback'] else 'real']+=1
        except Exception as e: counts['errors']+=1; print('Image error:',p.name,e,flush=True)
    print('IMAGE GENERATION REPORT',counts,flush=True)

if __name__=='__main__':
    main()
