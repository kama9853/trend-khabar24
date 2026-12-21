import os, json, re, io, time, base64, hashlib
from pathlib import Path
from urllib.parse import urlsplit
import requests
from PIL import Image, ImageOps, ImageStat, ImageEnhance, ImageFilter

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'public' / 'images'
VERSION = 25
ENGINE = 25
S = requests.Session()
S.headers['User-Agent'] = 'TrendKhabar24/25 (original feed photo processor; github.com/kama9853/trend-khabar24)'
HOST_BLOCKED = False

class Deferred(Exception):
    pass

def download(url):
    if not isinstance(url, str) or not url.startswith('https://'):
        raise ValueError('Invalid source image URL')
    with S.get(url, stream=True, timeout=30) as r:
        r.raise_for_status()
        data = bytearray()
        for chunk in r.iter_content(65536):
            data.extend(chunk)
            if len(data) > 20 * 1024 * 1024:
                raise ValueError('Image exceeds 20 MB')
    return bytes(data)

def picture(data):
    with Image.open(io.BytesIO(data)) as im:
        if im.width * im.height > 40000000:
            raise ValueError('Image dimensions too large')
        im = ImageOps.exif_transpose(im).convert('RGB')
        if im.width < 250 or im.height < 150 or max(ImageStat.Stat(im).stddev) < 5:
            raise ValueError('Invalid, blank or too-small source image')
        im.thumbnail((1600, 1200))
        return im

def source_candidates(article):
    """Only image URLs carried in this article's Google Trends news feed."""
    ref = article.get('trend_image_reference') or {}
    candidates = []
    if isinstance(ref, dict):
        if ref.get('url'):
            candidates.append((ref.get('url'), ref.get('source') or '', ref.get('title') or 'Google Trends photo'))
        related = ref.get('related') or []
        if isinstance(related, list):
            for item in related:
                if isinstance(item, dict) and item.get('url'):
                    candidates.append((item.get('url'), item.get('source') or '', item.get('title') or 'News item photo'))
    # De-duplicate without searching or opening article pages.
    seen = set()
    clean = []
    for url, source, title in candidates:
        if not isinstance(url, str) or not url.startswith('https://') or url in seen:
            continue
        seen.add(url)
        clean.append((url, source, title))
    return clean

def save_source_photo(im, article, url, source, source_title):
    im = ImageOps.contain(im, (1200, 675))
    im = ImageEnhance.Contrast(im).enhance(1.02)
    im = im.filter(ImageFilter.UnsharpMask(radius=1, percent=25, threshold=4))
    canvas = Image.new('RGB', (1200, 675), '#182433')
    canvas.paste(im, ((1200-im.width)//2, (675-im.height)//2))
    out = io.BytesIO()
    canvas.save(out, 'JPEG', quality=88, optimize=True)
    stored = store_image(out.getvalue(), article)
    return {
        **stored,
        'alt': str(article.get('title') or source_title or 'News source photo'),
        'source': source,
        'source_image_url': url,
        'title': source_title,
        'author': source,
        'license': 'Original news-feed image; reuse rights not verified',
        'verification': 'Image URL supplied in the original Google Trends news feed; event identity not independently verified',
        'feed_image': True,
        'fallback': False,
        'image_version': VERSION,
        'image_engine': ENGINE,
        'generated': False,
        'graphic': False,
        'contextual': False,
        'modified': True,
    }

def create(article):
    """Use only original photo URLs attached to this exact news feed item."""
    for url, source, title in source_candidates(article):
        try:
            im = picture(download(url))
            result = save_source_photo(im, article, url, source, title)
            print('ORIGINAL FEED PHOTO OK', url[:160], flush=True)
            return result
        except Exception as e:
            print('FEED PHOTO UNAVAILABLE', type(e).__name__, url[:120], flush=True)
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

def main():
    files=list((ROOT/'content').glob('*.json'))
    deadline=time.monotonic()+40*60
    def priority(p):
        try:
            a=json.loads(p.read_text(encoding='utf-8'))
            return (str(a.get('date','')), str(a.get('created_at','')), p.stat().st_mtime)
        except Exception: return ('','',0)
    for p in sorted(files,key=priority,reverse=True):
        if time.monotonic()>=deadline:
            print('TIME BUDGET REACHED; remaining articles next run',flush=True); break
        try:
            a=json.loads(p.read_text(encoding='utf-8')); slug=a.get('slug','')
            if not a.get('published') or a.get('requires_review') or not re.fullmatch(r'[a-zA-Z0-9_-]+',slug): continue
            old=a.get('image') or {}
            if old.get('image_engine') == ENGINE and old.get('feed_image') and not old.get('generated') and not old.get('graphic') and (old.get('remote_url') or local_path(old)): continue
            new=create(a)
            if not new:
                if old.get('generated') or old.get('graphic') or old.get('contextual'):
                    a.pop('image',None); write_article(p,a)
                print('NO SOURCE PHOTO; image left blank:',slug,flush=True)
                continue
            if old: a['previous_image']=old
            a['image']=new; a.pop('image_retry_after',None); a.pop('image_retry_version',None)
            write_article(p,a); print('SOURCE PHOTO OK',slug,flush=True)
        except Exception as e:
            print('IMAGE PROCESS ERROR',p.name,type(e).__name__,flush=True)
    if not HOST_BLOCKED:
        for p in sorted(files,key=priority,reverse=True):
            if time.monotonic()>=deadline: break
            try:
                a=json.loads(p.read_text(encoding='utf-8')); m=a.get('image') or {}
                if not m.get('feed_image') or m.get('generated') or m.get('graphic'): continue
                f=local_path(m)
                if not m.get('upload_pending') or not f: continue
                m['remote_url']=upload_imgbb(f.read_bytes()); m.pop('upload_pending',None)
                write_article(p,a); print('HOST SYNC OK',p.name,flush=True)
            except Deferred as e:
                print('HOST SYNC DEFERRED',str(e),flush=True); break
            except Exception as e: print('HOST SYNC ERROR',type(e).__name__,flush=True)
    print('Image processing complete; AI and external photo search disabled.',flush=True)
if __name__=='__main__': main()
