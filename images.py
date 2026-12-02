import json
import re
import html
import time
import io
import urllib.request
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONTENT = ROOT / 'content'
OUTPUT = ROOT / 'public' / 'images'
OUTPUT.mkdir(parents=True, exist_ok=True)
API = 'https://commons.wikimedia.org/w/api.php'
HEADERS = {'User-Agent': 'TrendKhabar24/3.0 (https://github.com/kama9853/trend-khabar24)', 'Accept': '*/*'}
MAX_SIZE = 32 * 1024 * 1024
LICENSES = {'CC0', 'CC BY 4.0', 'CC BY 3.0', 'CC BY 2.0', 'CC BY-SA 4.0', 'CC BY-SA 3.0', 'CC BY-SA 2.0', 'Public domain'}
try:
    from PIL import Image, ImageOps
except ImportError:
    Image = ImageOps = None


def clean(value):
    return html.unescape(re.sub(r'<[^>]+>', '', str(value))).strip()


def valid_image_url(url):
    if not isinstance(url, str):
        return False
    p = urllib.parse.urlsplit(url)
    return p.scheme == 'https' and p.hostname == 'upload.wikimedia.org' and not p.username and not p.password


def request(url, limit=MAX_SIZE):
    for attempt in range(2):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=20) as response:
                data = response.read(limit + 1)
                if len(data) > limit:
                    raise ValueError('Response too large')
                return data
        except ValueError:
            raise
        except Exception:
            if attempt:
                raise
            time.sleep(2)


def search_images(topic):
    params = {'action': 'query', 'generator': 'search', 'gsrsearch': topic + ' filetype:bitmap', 'gsrnamespace': 6, 'gsrlimit': 15, 'prop': 'imageinfo', 'iiprop': 'url|size|mime|extmetadata', 'iiurlwidth': 1200, 'format': 'json', 'formatversion': 2}
    data = json.loads(request(API + '?' + urllib.parse.urlencode(params), 16 * 1024 * 1024))
    if 'error' in data:
        raise ValueError(str(data['error']))
    results = []
    for page in sorted(data.get('query', {}).get('pages', []), key=lambda p: p.get('index', 999)):
        infos = page.get('imageinfo', [])
        if not infos:
            continue
        info = infos[0]
        meta = info.get('extmetadata', {})
        get = lambda key: clean(meta.get(key, {}).get('value', ''))
        license_name, author, license_url = get('LicenseShortName'), get('Artist'), get('LicenseUrl')
        if license_name not in LICENSES or info.get('width', 0) < 600 or info.get('height', 0) < 300:
            continue
        if info.get('mime') not in ('image/jpeg', 'image/png', 'image/webp'):
            continue
        if license_name.startswith('CC BY') and (not author or not license_url):
            continue
        if get('Restrictions') or get('Permission') and 'non-commercial' in get('Permission').lower():
            continue
        urls = [info.get('thumburl')]
        if info.get('size', MAX_SIZE + 1) <= MAX_SIZE:
            urls.append(info.get('url'))
        urls = list(dict.fromkeys(u for u in urls if valid_image_url(u)))
        if urls:
            results.append({'urls': urls, 'source': info.get('descriptionurl', ''), 'license': license_name, 'license_url': license_url, 'author': author, 'title': page.get('title', '')})
    return results


def save_image(data, slug):
    if Image is not None:
        with Image.open(io.BytesIO(data)) as original:
            if original.width * original.height > 40_000_000:
                raise ValueError('Image pixel limit exceeded')
            im = ImageOps.exif_transpose(original).convert('RGB')
            im = ImageOps.contain(im, (1200, 675), Image.Resampling.LANCZOS)
            canvas = Image.new('RGB', (1200, 675), '#101c32')
            canvas.paste(im, ((1200-im.width)//2, (675-im.height)//2))
            filename = slug + '.jpg'
            canvas.save(OUTPUT / filename, 'JPEG', quality=85, optimize=True)
            return filename
    if data.startswith(b'\xff\xd8\xff'):
        ext = '.jpg'
    elif data.startswith(b'\x89PNG\r\n\x1a\n'):
        ext = '.png'
    elif data.startswith(b'RIFF') and data[8:12] == b'WEBP':
        ext = '.webp'
    else:
        raise ValueError('Invalid image format')
    filename = slug + ext
    (OUTPUT / filename).write_bytes(data)
    return filename


def fallback(article):
    slug = article['slug']
    category = html.escape(str(article.get('category', 'ताजा खबर')))
    filename = slug + '.svg'
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="675" viewBox="0 0 1200 675"><defs><linearGradient id="bg" x2="1" y2="1"><stop stop-color="#101c32"/><stop offset="1" stop-color="#34557d"/></linearGradient></defs><rect width="1200" height="675" fill="url(#bg)"/><rect x="90" y="90" width="160" height="12" fill="#ef4444"/><g text-anchor="middle" font-family="sans-serif" fill="white"><text x="600" y="300" font-size="65" font-weight="bold">{category}</text><text x="600" y="430" font-size="48" font-weight="bold">TREND KHABAR 24</text><text x="600" y="510" font-size="26">LATEST TRENDING NEWS</text></g></svg>'''
    (OUTPUT / filename).write_text(svg, encoding='utf-8')
    return {'path': 'images/' + filename, 'alt': 'Trend Khabar 24 - ' + str(article.get('category', '')), 'source': '', 'author': 'Trend Khabar 24', 'license': '', 'license_url': '', 'fallback': True}


def create_image(article):
    slug = article['slug']
    if not re.fullmatch(r'[a-zA-Z0-9_-]+', slug):
        raise ValueError('Invalid article slug')
    queries = []
    for key in ('image_query', 'topic', 'title'):
        q = str(article.get(key) or '').strip()
        if q:
            queries.append(q[:200])
            parts = re.split(r'\s+(?:vs\.?|versus|बनाम)\s+', q, flags=re.I)
            if len(parts) > 1:
                queries.extend(p.strip() for p in parts if p.strip())
    seen = set()
    attempts = 0
    for query in list(dict.fromkeys(queries))[:5]:
        try:
            results = search_images(query)
        except Exception as error:
            print('Search warning:', query, error)
            continue
        for result in results[:8]:
            # Require at least one meaningful query term in the file title.
            words = {w.casefold() for w in re.findall(r'[^\W_]+', query) if len(w) >= 3 and w.casefold() not in {'the', 'and', 'news', 'latest', 'match', 'city', 'united'}}
            title = result['title'].casefold()
            if not words or not any(w in title for w in words):
                continue
            for url in result['urls']:
                if url in seen:
                    continue
                seen.add(url)
                attempts += 1
                try:
                    filename = save_image(request(url), slug)
                    print('Real image downloaded:', query)
                    return {'path': 'images/' + filename, 'alt': 'विषय से संबंधित संदर्भ चित्र: ' + result['title'].removeprefix('File:'), 'source': result['source'], 'author': result['author'], 'license': result['license'], 'license_url': result['license_url'], 'fallback': False, 'modified': Image is not None}
                except Exception as error:
                    print('Download warning:', error)
                if attempts >= 12:
                    return fallback(article)
        time.sleep(0.3)
    print('Fallback thumbnail:', article.get('topic', slug))
    return fallback(article)


def main():
    total = real_images = fallback_images = skipped = errors = 0
    if Image is None:
        print('Warning: Pillow unavailable; original image dimensions retained.')
    for path in sorted(CONTENT.glob('*.json')):
        try:
            article = json.loads(path.read_text(encoding='utf-8'))
            if not article.get('published'):
                continue
            image = article.get('image', {})
            if isinstance(image, dict):
                old = image.get('path', '')
                if isinstance(old, str) and re.fullmatch(r'images/[a-zA-Z0-9_-]+\.(jpg|jpeg|png|webp)', old) and not image.get('fallback', False) and (ROOT / 'public' / old).is_file():
                    skipped += 1
                    continue
            new = create_image(article)
            article['image'] = new
            tmp = path.with_suffix('.json.tmp')
            tmp.write_text(json.dumps(article, ensure_ascii=False, indent=2), encoding='utf-8')
            tmp.replace(path)
            total += 1
            if new.get('fallback'):
                fallback_images += 1
            else:
                real_images += 1
            print('Thumbnail ready:', article.get('title', ''))
        except Exception as error:
            errors += 1
            print('Image error:', path.name, error)
    print('=' * 40)
    print('IMAGE GENERATION REPORT')
    for label, value in [('Total processed', total), ('Real images', real_images), ('Fallback images', fallback_images), ('Already available', skipped), ('Errors', errors)]:
        print(f'{label}: {value}')
    print('=' * 40)


if __name__ == '__main__':
    main()
