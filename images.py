import os, json, re, io, time, base64, hashlib, html
from pathlib import Path
from urllib.parse import urlsplit
import requests
from PIL import Image, ImageOps, ImageStat, ImageDraw, ImageEnhance, ImageFilter
ROOT=Path(__file__).resolve().parent
OUT=ROOT/'public'/'images'
VERSION=23
ENGINE=23
KEYS=[os.getenv('GEMINI_API_KEY'+('_'+str(i) if i>1 else ''),'').strip() for i in range(1,5)]
KEYS=[k for k in KEYS if k]
S=requests.Session(); S.headers['User-Agent']='TrendKhabar24/14 (news image attribution; github.com/kama9853/trend-khabar24)'
VISION=os.getenv('GEMINI_VISION_MODEL','gemini-2.5-flash')
GEN=os.getenv('GEMINI_IMAGE_MODEL','gemini-2.5-flash-image')
class Deferred(Exception): pass

MODELS={}

def gemini(model,parts,image=False):
    if not KEYS: raise Deferred('No Gemini key')
    key=KEYS[(1 if image else 0)%len(KEYS)]
    if key not in MODELS:
        r=S.get('https://generativelanguage.googleapis.com/v1beta/models',headers={'x-goog-api-key':key},params={'pageSize':1000},timeout=30)
        if not r.ok: raise Deferred('Model discovery HTTP '+str(r.status_code))
        MODELS[key]=[m['name'].removeprefix('models/') for m in r.json().get('models',[]) if 'generateContent' in m.get('supportedGenerationMethods',[])]
    available=MODELS[key]
    if image:
        choices=list(dict.fromkeys(m for m in [model]+[x for x in available if x.startswith('gemini-') and 'image' in x and 'flash' in x] if m in available))
        for chosen in choices:
            r=S.post('https://generativelanguage.googleapis.com/v1beta/models/'+chosen+':generateContent',headers={'x-goog-api-key':key},json={'contents':[{'parts':parts}],'generationConfig':{'responseModalities':['TEXT','IMAGE']}},timeout=90)
            if r.status_code in (404,429,500,502,503,504): continue
            if not r.ok: raise Deferred('Image generation HTTP '+str(r.status_code))
            for part in r.json().get('candidates',[{}])[0].get('content',{}).get('parts',[]):
                d=part.get('inlineData') or part.get('inline_data')
                if d: return base64.b64decode(d['data'])
        raise Deferred('No image generation model available')
    candidates=[m for m in available if m.startswith('gemini-') and 'flash' in m and 'image' not in m and not any(x in m for x in ('tts','audio','live','embedding','robotics','preview'))]
    preferred=[model,'gemini-3.1-flash-lite','gemini-3-flash','gemini-2.5-flash','gemini-2.5-flash-lite']
    choices=list(dict.fromkeys(m for m in preferred+sorted(candidates,reverse=True) if m in candidates))
    for chosen in choices:
        r=S.post('https://generativelanguage.googleapis.com/v1beta/models/'+chosen+':generateContent',headers={'x-goog-api-key':key},json={'contents':[{'parts':parts}],'generationConfig':{'responseMimeType':'application/json','temperature':0}},timeout=90)
        if r.status_code==404: continue
        if r.status_code in (429,500,502,503,504): continue
        if not r.ok: raise Deferred('Gemini '+chosen+' HTTP '+str(r.status_code))
        print('MODEL',chosen,flush=True)
        p=r.json().get('candidates',[{}])[0].get('content',{}).get('parts',[])
        return json.loads(''.join(x.get('text','') for x in p if not x.get('thought')))
    raise Deferred('No supported Gemini vision model found')

def api(url,params):
    r=S.get(url,params=params,timeout=25); r.raise_for_status(); return r.json()
def clean(s): return html.unescape(re.sub('<[^>]+>','',str(s or ''))).strip()
def commons(q):
    data=api('https://commons.wikimedia.org/w/api.php',dict(action='query',generator='search',gsrsearch=q+' filetype:bitmap',gsrnamespace=6,gsrlimit=12,prop='imageinfo',iiprop='url|extmetadata',iiurlwidth=1200,format='json',formatversion=2))
    for p in data.get('query',{}).get('pages',[]):
        for i in p.get('imageinfo',[])[:1]:
            m=i.get('extmetadata',{}); g=lambda k:clean(m.get(k,{}).get('value'))
            lic=g('LicenseShortName'); url=g('LicenseUrl'); author=g('Artist')
            if g('Restrictions') or not (lic=='Public domain' or (url.startswith('https://creativecommons.org/') and (lic=='CC0' or (author and re.fullmatch(r'CC BY(?:-SA)? [234]\.0',lic))))): continue
            yield dict(url=i.get('thumburl') or i.get('url'),source=i.get('descriptionurl'),author=author,license=lic,license_url=url,title=p.get('title',''),description=g('ImageDescription')[:1200])
def openverse(q):
    for i in api('https://api.openverse.org/v1/images/',dict(q=q,license='cc0,pdm,by,by-sa',page_size=15,mature='false')).get('results',[]):
        lic=i.get('license',''); url=i.get('license_url') or ''; author=i.get('creator') or ''
        if lic not in ('cc0','pdm','by','by-sa') or not url.startswith('https://creativecommons.org/') or (lic in ('by','by-sa') and not author): continue
        yield dict(url=i.get('url'),source=i.get('foreign_landing_url'),author=author,license=lic.upper()+' '+str(i.get('license_version') or ''),license_url=url,title=i.get('title',''),description='')
def download(url):
    if not isinstance(url,str) or not url.startswith('https://'): raise ValueError('Invalid URL')
    with S.get(url,stream=True,timeout=25) as r:
        r.raise_for_status(); b=bytearray()
        for c in r.iter_content(65536):
            b.extend(c)
            if len(b)>20*1024*1024: raise ValueError('Too large')
    return bytes(b)
def picture(data):
    with Image.open(io.BytesIO(data)) as im:
        if im.width*im.height>40000000: raise ValueError('Too large')
        im=ImageOps.exif_transpose(im).convert('RGB')
        if im.width<600 or im.height<350 or max(ImageStat.Stat(im).stddev)<5: raise ValueError('Blank or small')
        im.thumbnail((1600,1200)); return im


def authorized_watermark_crop(im, box, *, authorized=False):
    """Optional manual crop for owned or explicitly authorized images only."""
    if authorized is not True:
        raise PermissionError('Explicit editing authorization required')
    if len(box)!=4 or not all(type(x) is int for x in box):
        raise ValueError('Expected integer crop rectangle')
    l,t,r,b=box
    if not (0<=l<r<=im.width and 0<=t<b<=im.height and r-l>=600 and b-t>=350):
        raise ValueError('Invalid crop rectangle')
    return im.crop(box)

def save(im,a,meta,generated=False):
    if not generated:
        im=ImageOps.contain(im,(1200,675))
        im=ImageEnhance.Contrast(im).enhance(1.03)
        im=im.filter(ImageFilter.UnsharpMask(radius=1,percent=35,threshold=4))
        canvas=Image.new('RGB',(1200,675),'#182433')
        canvas.paste(im,((1200-im.width)//2,(675-im.height)//2)); im=canvas
    if generated:
        d=ImageDraw.Draw(im); d.rectangle((0,im.height-34,im.width,im.height),fill='black'); d.text((12,im.height-25),'AI-GENERATED ILLUSTRATION - NOT A NEWS PHOTO',fill='white')
    b=io.BytesIO(); im.save(b,'JPEG',quality=85)
    storage=store_image(b.getvalue(),a)
    return dict(meta,**storage,alt=('AI-generated illustration: ' if generated else 'Reference photo: ')+str(a['title']),fallback=False,image_version=VERSION,image_engine=ENGINE,generated=generated,modified=True)

def create(a):
    """Use only pictures delivered with the Google Trends news item.

    No Commons/Openverse/stock-photo search is performed. The first choice is
    the trend item's own picture, followed by pictures embedded in that same
    trend RSS item's related news entries.
    """
    ref = a.get('trend_image_reference') or {}
    candidates = []
    if isinstance(ref, dict):
        if ref.get('url'):
            candidates.append({
                'url': ref.get('url'),
                'source': ref.get('source') or '',
                'title': a.get('topic') or a.get('title') or 'Google Trends news image',
                'author': ref.get('source') or '',
                'license': 'Source-feed image; rights not verified',
                'license_url': ''
            })
        related = ref.get('related') or []
        if isinstance(related, list):
            for item in related:
                if not isinstance(item, dict) or not item.get('url'):
                    continue
                candidates.append({
                    'url': item.get('url'),
                    'source': item.get('source') or item.get('article_url') or '',
                    'title': item.get('title') or a.get('title') or 'Related news image',
                    'author': item.get('source') or '',
                    'license': 'Source-feed image; rights not verified',
                    'license_url': ''
                })

    seen = set()
    for meta in candidates:
        url = meta.get('url')
        if not isinstance(url, str) or not url.startswith('https://') or url in seen:
            continue
        seen.add(url)
        try:
            im = picture(download(url))
            # Keep the supplied image intact except for standard resize/format optimization.
            meta['verification'] = 'Image URL supplied with this Google Trends news item; event identity not independently verified'
            meta['feed_image'] = True
            return save(im, a, meta)
        except Exception as e:
            print('FEED IMAGE UNAVAILABLE', type(e).__name__, flush=True)
    return None

# Conservative metadata-only reference search, independent of Gemini.
CONTEXTS = [
 (r'football|soccer|फुटबॉल', 'association football stadium pitch'),
 (r'cricket|क्रिकेट', 'cricket stadium pitch'),
 (r'traffic|यातायात|ट्रैफिक', 'road traffic congestion cars'),
 (r'artificial intelligence|\bai\b|कृत्रिम बुद्धिमत्ता', 'computer workstation office'),
 (r'gold price|सोने की कीमत|gold rate', 'gold bullion bars'),
 (r'silver price|चांदी की कीमत', 'silver bullion bars'),
 (r'weather|मौसम|rainfall|बारिश', 'rain clouds sky'),
 (r'court|अदालत|न्यायालय|death sentence|मृत्युदंड', 'courthouse exterior'),
]
BAD = r'\b(map|signature|logo|flag|diagram|chart|poster|screenshot|coat of arms|icon|drawing|aircraft|airplane)\b'
def tokens(t):
    return re.findall(r'[a-z0-9]+', str(t).lower())
def reference(a):
    text=' '.join(str(a.get(k) or '') for k in ('image_query','topic','title','description'))
    queries=[]
    for pattern,q in CONTEXTS:
        if re.search(pattern,text,re.I): queries.append(q)
    # Generic contextual subjects only: never infer a person's identity or an event from metadata.
    for q in queries[:2]:
        for provider in (commons,openverse):
            try:
                for m in provider(q):
                    title=str(m.get('title') or '')
                    desc=str(m.get('description') or '')
                    if re.search(BAD,title+' '+desc,re.I): continue
                    if not m.get('source') or not m.get('url'): continue
                    if not set(tokens(q)).issubset(set(tokens(title+' '+desc))): continue
                    try:
                        im=picture(download(m['url']))
                    except Exception: continue
                    # Burn in a clear label so it cannot be mistaken for a current event photo.
                    d=ImageDraw.Draw(im); d.rectangle((0,im.height-28,im.width,im.height),fill='black')
                    d.text((8,im.height-20),'CONTEXT PHOTO - NOT THE REPORTED EVENT',fill='white')
                    result=save(im,a,m)
                    result.update(contextual=True,alt='Context photo: '+q,verification='metadata only; not event verified')
                    return result
            except Deferred: raise
            except Exception as e: print('REFERENCE PROVIDER',provider.__name__,type(e).__name__,flush=True)
    return None

def upload_imgbb(data):
    key=os.getenv('IMGBB_API_KEY','').strip()
    if not key: raise Deferred('ImgBB key missing')
    try:
        r=S.post('https://api.imgbb.com/1/upload',data={'key':key,'image':base64.b64encode(data).decode('ascii')},timeout=120)
        if not r.ok: raise Deferred('ImgBB HTTP '+str(r.status_code))
        result=r.json()
        if not result.get('success'): raise Deferred('ImgBB upload failed')
        url=result['data']['url']
        if urlsplit(url).scheme!='https' or urlsplit(url).netloc!='i.ibb.co': raise Deferred('Invalid ImgBB URL')
        picture(download(url))
        return url
    except Deferred: raise
    except Exception as e: raise Deferred('ImgBB verification failed: '+type(e).__name__) from None

# Keep a durable local copy if the external host rejects an upload.
HOST_BLOCKED=False

def store_image(data,a):
    global HOST_BLOCKED
    slug=str(a.get('slug',''))
    if not re.fullmatch(r'[a-zA-Z0-9_-]+',slug): raise ValueError('Invalid slug')
    if not HOST_BLOCKED:
        try: return {'remote_url':upload_imgbb(data)}
        except Deferred as e:
            HOST_BLOCKED=True
            print('::warning::'+str(e)+'; using local image storage',flush=True)
    OUT.mkdir(parents=True,exist_ok=True)
    name=slug+'-'+hashlib.sha256(data).hexdigest()[:12]+'.jpg'
    target=OUT/name
    tmp=target.with_suffix('.tmp')
    tmp.write_bytes(data); tmp.replace(target)
    print('LOCAL IMAGE OK',name,flush=True)
    return {'path':'images/'+name,'upload_pending':True}


def local_path(meta):
    path=str(meta.get('path') or '')
    if not path.startswith('images/'): return None
    f=(ROOT/'public'/path).resolve()
    return f if f.is_relative_to(OUT.resolve()) and f.is_file() else None

def write_article(p,a):
    tmp=p.with_suffix('.tmp')
    tmp.write_text(json.dumps(a,ensure_ascii=False,indent=2),encoding='utf-8')
    tmp.replace(p)

def graphic(a):
    # Original editorial graphic, not a photograph or depiction of an event.
    from PIL import ImageFont
    im=Image.new('RGB',(1200,675),'#13243c'); d=ImageDraw.Draw(im)
    category=str(a.get('category','News')).lower()
    text='NEWS'; icon='news'
    for terms,label,kind in [(('sport','खेल','cricket'),'SPORTS','sport'),(('business','finance','व्यापार','अर्थ'),'BUSINESS','business'),(('tech','तकनीक'),'TECHNOLOGY','tech'),(('entertain','मनोरंजन'),'ENTERTAINMENT','film')]:
        if any(t in category for t in terms): text,icon=label,kind; break
    for y in range(675):
        d.line((0,y,1200,y),fill=(19+y//35,36+y//24,60+y//15))
    c='#79c8ff'; w=12
    if icon=='sport':
        d.ellipse((470,100,730,360),outline=c,width=w); d.arc((510,100,690,360),90,270,fill=c,width=w); d.line((470,230,730,230),fill=c,width=w)
    elif icon=='business':
        for x,h in [(450,80),(530,130),(610,190),(690,250)]: d.rectangle((x,365-h,x+50,365),fill=c)
    elif icon=='tech':
        d.rounded_rectangle((490,110,710,330),20,outline=c,width=w); d.rectangle((550,170,650,270),outline=c,width=w)
        for x in range(510,710,45): d.line((x,80,x,110),fill=c,width=w); d.line((x,330,x,360),fill=c,width=w)
    elif icon=='film':
        d.rounded_rectangle((450,150,750,350),15,outline=c,width=w); d.polygon([(570,190),(570,310),(670,250)],fill=c)
    else:
        d.rounded_rectangle((450,110,750,360),15,outline=c,width=w)
        for y in range(160,330,45): d.line((490,y,710,y),fill=c,width=8)
    def font(size):
        try: return ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',size)
        except OSError: return ImageFont.load_default()
    d.text((600,440),text,font=font(52),anchor='mm',fill='white')
    d.text((600,515),'TREND KHABAR 24',font=font(30),anchor='mm',fill=c)
    d.text((600,610),'EDITORIAL GRAPHIC - NOT A NEWS PHOTO',font=font(24),anchor='mm',fill='white')
    b=io.BytesIO(); im.save(b,'JPEG',quality=85)
    return dict(**store_image(b.getvalue(),a),alt=text+' editorial graphic',fallback=False,image_version=VERSION,generated=True,graphic=True,author='Trend Khabar 24',license='Original editorial graphic')

def cloudflare_image(a):
    account=os.getenv('CLOUDFLARE_ACCOUNT_ID','').strip()
    token=os.getenv('CLOUDFLARE_API_TOKEN','').strip()
    if not re.fullmatch(r'[a-fA-F0-9]{32}',account) or not token:
        raise Deferred('Cloudflare credentials missing or invalid')
    context=' | '.join(str(a.get(k) or '')[:300] for k in ('image_query','topic','title','description','country','geo'))
    prompt=('Create a sophisticated editorial illustration with realistic material textures, restrained natural colors and photographic lighting, visibly illustrative rather than documentary. Avoid cartoon, anime, exaggerated skies and generic stock compositions. '
            'Depict only generic objects and environments relevant to the topic. No identifiable people, '
            'no violence, no actual event reconstruction, no logos, no lettering. '
            'Landscape composition, central subject, professional news magazine art. Topic data: '+context)[:2048]
    r=S.post('https://api.cloudflare.com/client/v4/accounts/'+account+'/ai/run/@cf/black-forest-labs/flux-1-schnell',headers={'Authorization':'Bearer '+token},json={'prompt':prompt,'steps':4},timeout=120)
    if not r.ok: raise Deferred('Cloudflare HTTP '+str(r.status_code))
    if r.headers.get('Content-Type','').startswith('image/'): data=r.content
    else:
        j=r.json()
        if j.get('success') is False: raise Deferred('Cloudflare API rejected request')
        result=j.get('result',j)
        encoded=result.get('image') if isinstance(result,dict) else result
        if not isinstance(encoded,str): raise Deferred('Cloudflare image missing')
        data=base64.b64decode(encoded,validate=True)
    im=picture(data)
    print('CLOUDFLARE IMAGE OK',flush=True)
    return save(im,a,dict(author='Trend Khabar 24 / Cloudflare FLUX',license='AI-generated illustration'),True)

def main():
    files=list((ROOT/'content').glob('*.json'))
    vision_blocked=False
    generation_blocked=False
    cf_blocked=False
    cf_attempts=0
    deadline=time.monotonic()+40*60
    processed=0
    def priority(p):
        try:
            a=json.loads(p.read_text(encoding='utf-8'))
            return (str(a.get('date','')), str(a.get('created_at','')), p.stat().st_mtime)
        except Exception: return ('','',0)
    for p in sorted(files,key=priority,reverse=True):
        if time.monotonic()>=deadline:
            print("TIME BUDGET REACHED; remaining articles next run",flush=True); break
        try:
            a=json.loads(p.read_text(encoding='utf-8')); slug=a.get('slug','')
            if not a.get('published') or a.get('requires_review') or not re.fullmatch(r'[a-zA-Z0-9_-]+',slug): continue
            old=a.get('image') or {}
            if old.get('image_engine') == ENGINE and not old.get('generated') and not old.get('graphic') and not old.get('fallback') and (old.get('remote_url') or local_path(old)): continue
            # Preserve existing approved images until a replacement succeeds.
            if a.get('image_retry_version')==ENGINE and float(a.get('image_retry_after') or 0)>time.time(): continue
            if vision_blocked and cf_blocked and generation_blocked:
                print('::warning::All image providers deferred; remaining queue preserved',flush=True); break
            processed+=1
            new=None
            try:
                # 1) Use only the image attached to this Google Trends news item.
                new=create(a)
            except Deferred as e:
                print('FEED IMAGE DEFERRED',str(e),flush=True)
                if 'ImgBB' in str(e): raise
            # 2) If the feed supplied no usable image, create a clearly labelled AI illustration.
            if not new and not cf_blocked:
                try:
                    new=cloudflare_image(a)
                except Deferred as e:
                    print('CLOUDFLARE IMAGE DEFERRED',str(e),flush=True)
                    cf_blocked=True
            if not new and not generation_blocked:
                try:
                    context=json.dumps({k:a.get(k) for k in ('title','description','category','topic','country')},ensure_ascii=False)
                    prompt=('Create a highly realistic-looking but clearly AI-generated editorial illustration for this news topic. '
                            'Do not depict an identifiable real person, do not invent a specific real-world event, evidence, injury or crime scene. '
                            'Use a plausible generic scene, natural photographic lighting, accurate contextual objects, landscape 16:9 composition. '
                            'No text, logos, watermarks or agency marks. Topic: '+context)
                    data=gemini(GEN,[{'text':prompt}],True)
                    new=save(picture(data),a,dict(author='Trend Khabar 24 / AI',license='AI-generated illustration'),True)
                except Deferred as e:
                    print('AI IMAGE DEFERRED',str(e),flush=True)
                    generation_blocked=True
            if not new:
                a['image_retry_after']=int(time.time())+21600
                a['image_retry_version']=ENGINE
                write_article(p,a)
                print('RETRY LATER',slug,flush=True)
                continue
            if old: a['previous_image']=old
            a['image']=new; a.pop('image_retry_after',None); write_article(p,a)
            print('IMAGE OK',slug,'GRAPHIC' if new.get('graphic') else 'ILLUSTRATION' if new.get('generated') else 'PHOTO',flush=True)
        except Deferred as e:
            print('PENDING',p.name,str(e),flush=True); break
        except Exception as e: print('PENDING',p.name,type(e).__name__,flush=True)
    # Retry hosting only after fresh images have been processed; never delete local copies.
    if not HOST_BLOCKED:
        for p in sorted(files,key=priority,reverse=True):
            if time.monotonic()>=deadline: break
            try:
                a=json.loads(p.read_text(encoding='utf-8')); m=a.get('image') or {}
                f=local_path(m)
                if not m.get('upload_pending') or not f: continue
                m['remote_url']=upload_imgbb(f.read_bytes()); m.pop('upload_pending',None)
                write_article(p,a); print('HOST SYNC OK',p.name,flush=True)
            except Deferred as e:
                print('HOST SYNC DEFERRED',str(e),flush=True); break
            except Exception as e: print('HOST SYNC ERROR',type(e).__name__,flush=True)
    print('Local cleanup disabled; original files retained',flush=True)
if __name__=='__main__': main()
