import json, re, html, time, io, os, urllib.request, urllib.parse
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parent
CONTENT = ROOT / 'content'
OUTPUT = ROOT / 'public' / 'images'
OUTPUT.mkdir(parents=True, exist_ok=True)
HEADERS = {'User-Agent': 'TrendKhabar24/5.0 (https://github.com/kama9853/trend-khabar24)', 'Accept': '*/*'}
MAX = 32 * 1024 * 1024
try:
    from PIL import Image, ImageOps
except ImportError:
    Image = ImageOps = None

def clean(s):
    return html.unescape(re.sub(r'<[^>]+>', '', str(s or ''))).strip()

def request(url, limit=MAX):
    with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=15) as r:
        data = r.read(limit + 1)
    if len(data) > limit:
        raise ValueError('Response too large')
    return data

def api(url, params):
    data = json.loads(request(url + '?' + urllib.parse.urlencode(params), 8*1024*1024))
    if 'error' in data: raise ValueError(str(data['error']))
    return data

def license_ok(name, url, author):
    if name == 'Public domain':
        return True
    return bool(re.fullmatch(r'CC0|CC BY(?:-SA)? [234]\.0', name) and url.startswith('https://creativecommons.org/') and (author or name == 'CC0'))

def commons(q, filename=None):
    params = {'action':'query','prop':'imageinfo','iiprop':'url|size|mime|extmetadata','iiurlwidth':1200,'format':'json','formatversion':2}
    if filename: params['titles'] = 'File:' + filename.removeprefix('File:')
    else: params.update(generator='search',gsrsearch=q+' filetype:bitmap',gsrnamespace=6,gsrlimit=20)
    data = api('https://commons.wikimedia.org/w/api.php', params)
    for p in sorted(data.get('query',{}).get('pages',[]),key=lambda p:p.get('index',999)):
        for i in p.get('imageinfo',[])[:1]:
            m=i.get('extmetadata',{}); g=lambda k:clean(m.get(k,{}).get('value',''))
            name, url, author=g('LicenseShortName'),g('LicenseUrl'),g('Artist')
            if not license_ok(name,url,author) or g('Restrictions') or 'non-commercial' in g('Permission').lower(): continue
            if i.get('width',0)<600 or i.get('height',0)<300 or i.get('mime') not in ('image/jpeg','image/png','image/webp'): continue
            yield dict(title=p.get('title',''),url=i.get('thumburl') or i.get('url'),source=i.get('descriptionurl',''),license=name,license_url=url,author=author)

def openverse(q):
    data=api('https://api.openverse.org/v1/images/',{'q':q,'license':'cc0,pdm,by,by-sa','page_size':12,'mature':'false'})
    for i in data.get('results',[]):
        # Restrict downloads to Wikimedia's known image host; other providers need separate validation.
        u=i.get('url') or ''
        if urllib.parse.urlsplit(u).hostname!='upload.wikimedia.org': continue
        # Recheck original Commons metadata rather than trusting aggregated licensing.
        filename=urllib.parse.unquote(urllib.parse.urlsplit(u).path.rsplit('/',1)[-1])
        if filename: yield from commons(q, filename)

def words(s):
    return {w.casefold() for w in re.findall(r'[^\W_]+',s) if len(w)>=3 and not w.isdigit() and w.casefold() not in {'the','and','news','latest','match','city','united','photo','image','reference','today','with','from','breaking','trending','photograph','file','jpg','png','webp'}}

def relevant(q,title):
    a,b=words(q),words(title)
    return bool(a and len(a & b)>=min(2,len(a)))

def queries(a):
    out=[]
    for k in ('image_query','topic','title'):
        t=str(a.get(k) or '').strip()[:160]
        if t: out.append(t)
    for source in a.get('sources',[])[:4]:
        if isinstance(source,dict):
            t=str(source.get('title','')).split(' - ',1)[-1][:160]
            if t: out.append(t)
    # Search exact names separately for sports and other multi-entity topics.
    for t in list(out):
        parts=re.split(r'\s+(?:vs\.?|versus|बनाम)\s+',t,flags=re.I)
        if len(parts)>1: out.extend(x.strip() for x in parts if x.strip())
    return list(dict.fromkeys(out))[:8]

def entity_images(q,lang):
    # Only exact entity labels; never assume a fuzzy match is the right person.
    for language in dict.fromkeys([lang,'en']):
        data=api('https://www.wikidata.org/w/api.php',{'action':'wbsearchentities','search':q,'language':language,'uselang':language,'limit':5,'format':'json'})
        for hit in data.get('search',[]):
            label=str(hit.get('label',''))
            if label.casefold().strip()!=q.casefold().strip(): continue
            eid=hit.get('id','')
            if not re.fullmatch(r'Q[0-9]+',eid): continue
            d=api('https://www.wikidata.org/w/api.php',{'action':'wbgetentities','ids':eid,'props':'claims','format':'json'})
            for claim in d.get('entities',{}).get(eid,{}).get('claims',{}).get('P18',[])[:2]:
                filename=claim.get('mainsnak',{}).get('datavalue',{}).get('value')
                if isinstance(filename,str):
                    for r in commons(q,filename):
                        r['entity_match']=True
                        yield r

def save(data,slug):
    if Image is not None:
        with Image.open(io.BytesIO(data)) as im:
            if im.width*im.height>40_000_000: raise ValueError('Pixel limit')
            im=ImageOps.exif_transpose(im).convert('RGB')
            im.thumbnail((1200,675),Image.Resampling.LANCZOS)
            filename=slug+'.jpg'; im.save(OUTPUT/filename,'JPEG',quality=85,optimize=True)
    else:
        ext='.jpg' if data.startswith(b'\xff\xd8\xff') else '.png' if data.startswith(b'\x89PNG\r\n\x1a\n') else '.webp' if data[:4]==b'RIFF' and data[8:12]==b'WEBP' else None
        if not ext: raise ValueError('Invalid image')
        filename=slug+ext; (OUTPUT/filename).write_bytes(data)
    return filename

def fallback(a):
    slug=a['slug']; category=html.escape(str(a.get('category','News')))
    filename=slug+'.svg'
    (OUTPUT/filename).write_text(f'<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="675"><rect width="1200" height="675" fill="#101c32"/><g fill="white" text-anchor="middle" font-family="sans-serif"><text x="600" y="300" font-size="55">{category}</text><text x="600" y="420" font-size="48">TREND KHABAR 24</text></g></svg>',encoding='utf-8')
    return dict(path='images/'+filename,alt='Trend Khabar 24 - '+str(a.get('category','')),source='',author='Trend Khabar 24',license='',license_url='',fallback=True)

def create(a):
    slug=a['slug']; attempts=0; seen=set()
    for q in queries(a):
        for provider in (commons,openverse,entity_images):
            try:
                for r in (provider(q, a.get('language','en')) if provider is entity_images else provider(q)):
                    u=r['url'] or ''; p=urllib.parse.urlsplit(u)
                    if p.scheme!='https' or p.hostname!='upload.wikimedia.org' or p.username or p.password or u in seen or not (r.get('entity_match') or relevant(q,r['title'])): continue
                    seen.add(u); attempts+=1
                    try:
                        f=save(request(u),slug)
                        print('FOUND',slug,provider.__name__,r['title'])
                        return dict(path='images/'+f,alt='Reference image: '+r['title'].removeprefix('File:'),source=r['source'],author=r['author'],license=r['license'],license_url=r['license_url'],fallback=False,modified=Image is not None)
                    except Exception as e: print('Download warning:',e)
                    if attempts>=8: return fallback(a)
            except Exception as e: print('Search warning:',provider.__name__,e)
            time.sleep(0.5)
    print('NO MATCH',slug,'queries:',queries(a),'downloads attempted:',attempts)
    return fallback(a)

def main():
    counts=dict(real=0,fallback=0,skipped=0,errors=0)
    now=time.time(); budget=100; processed=0
    def priority(p):
        try:
            a=json.loads(p.read_text(encoding='utf-8')); return (float(a.get('image_retry_at',0)),p.name)
        except Exception: return (0,p.name)
    for p in sorted(CONTENT.glob('*.json'),key=priority):
        try:
            a=json.loads(p.read_text(encoding='utf-8'))
            if not a.get('published'): continue
            if not re.fullmatch(r'[a-zA-Z0-9_-]+',a['slug']): raise ValueError('Invalid slug')
            old=a.get('image') or {}; path=old.get('path','') if isinstance(old,dict) else ''
            exists=bool(re.fullmatch(r'images/[a-zA-Z0-9_-]+\.(jpg|jpeg|png|webp|svg)',path) and (ROOT/'public'/path).is_file())
            if exists and not old.get('fallback') and not path.endswith('.svg'): counts['skipped']+=1; continue
            if exists and now-float(a.get('image_retry_at',0))<86400: counts['skipped']+=1; continue
            if processed>=budget: continue
            processed+=1; a['image']=create(a); a['image_retry_at']=now
            tmp=p.with_suffix('.json.tmp'); tmp.write_text(json.dumps(a,ensure_ascii=False,indent=2),encoding='utf-8'); tmp.replace(p)
            counts['fallback' if a['image']['fallback'] else 'real']+=1
        except Exception as e: counts['errors']+=1; print('Image error:',p.name,e)
    print('IMAGE GENERATION REPORT',counts)

if __name__=='__main__': main()
