import json
import pathlib
import html
import datetime
import re

from urllib.parse import urlsplit, quote
from xml.sax.saxutils import escape

# =====================================
# CONFIGURATION
# =====================================

P = pathlib.Path(__file__).resolve().parent

C = json.loads(
    (P / "config.json").read_text(
        encoding="utf-8"
    )
)

O = P / "public"
O.mkdir(parents=True, exist_ok=True)

NAME = C.get("name", "Trend Khabar 24")

BASE = str(
    C.get("site_url", "")
).rstrip("/")

if not BASE:
    BASE = "https://kama9853.github.io/trend-khabar24"

E = lambda s: html.escape(str(s), quote=True)

A = []

# =====================================
# LOAD ARTICLES
# =====================================

for file in (P / "content").glob("*.json"):
    try:
        a = json.loads(
            file.read_text(encoding="utf-8")
        )

        slug = str(a.get("slug", ""))

        if (
            a.get("published") is True
            and re.fullmatch(r"[a-zA-Z0-9_-]+", slug)
        ):
            A.append(a)

    except Exception as error:
        print("Skipped:", file.name, str(error))

A.sort(
    key=lambda a: (str(a.get("date", "")), str(a.get("created_at", ""))),
    reverse=True
)

# =====================================
# HELPER FUNCTIONS
# =====================================

def write(path, content):

    target = O / path

    target.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    target.write_text(
        content,
        encoding="utf-8"
    )


def safe_url(url):

    try:
        parsed = urlsplit(str(url))

        return (
            parsed.scheme in ("https", "http")
            and bool(parsed.netloc)
        )

    except ValueError:
        return False


def image_path(a):

    if not isinstance(a, dict):
        return ""

    image = a.get("image", {})

    if not isinstance(image, dict):
        return ""

    if image.get("image_version") not in (13, 14, 15, 16, 17, 18):
        return ""

    remote = str(image.get("remote_url", ""))
    if urlsplit(remote).scheme == "https" and urlsplit(remote).netloc == "i.ibb.co":
        return remote

    path = str(image.get("path", ""))

    if not path.startswith("images/"):
        return ""

    target = (O / path).resolve()

    if not target.is_relative_to(O.resolve()):
        return ""

    if not target.is_file():
        return ""

    if target.suffix.lower() not in (
        ".jpg",
        ".jpeg",
        ".png",
        ".webp",
        ".svg"
    ):
        return ""

    return quote(path, safe="/")


def real_image(a):

    if not isinstance(a, dict):
        return ""

    image = a.get("image", {})

    if not isinstance(image, dict):
        return ""

    if image.get("fallback"):
        return ""

    return image_path(a)


def image_html(a, article=False):

    path = image_path(a)

    if not path:
        return """
<div class="cover">
TREND&nbsp;<b>KHABAR 24</b>
</div>
"""

    image = a.get("image", {})

    alt = E(
        image.get("alt")
        or a.get("title", "")
    )

    loading = "eager" if article else "lazy"

    priority = (
        'fetchpriority="high"'
        if article else ""
    )

    return f"""
<img
class="news-image"
src="{E(path)}"
alt="{alt}"
loading="{loading}"
{priority}
decoding="async">
"""


def image_credit(a):

    if not real_image(a):
        return ""

    image = a.get("image", {})

    author = E(
        image.get("author") or ""
    )

    license_name = E(
        image.get("license") or ""
    )

    source = image.get("source", "")

    license_url = image.get(
        "license_url", ""
    )

    parts = ["Editorial graphic — not a news photo" if image.get("graphic") else "AI-generated illustration — not an actual news photo" if image.get("generated") else "Reference photo — not necessarily the reported event"]
    if image.get("modified"):
        parts.append("Resized or modified")

    if author:
        parts.append(author)

    if license_name:

        if safe_url(license_url):

            parts.append(
                f'<a href="{E(license_url)}" '
                'target="_blank" '
                'rel="noopener noreferrer">'
                f'{license_name}</a>'
            )

        else:
            parts.append(license_name)

    if safe_url(source):

        parts.append(
            f'<a href="{E(source)}" '
            'target="_blank" '
            'rel="noopener noreferrer">'
            'Image source</a>'
        )

    return (
        '<div class="image-credit">'
        + " | ".join(parts)
        + "</div>"
    )


# =====================================
# WEBSITE DESIGN
# =====================================

CSS = """
* {
    box-sizing: border-box;
}

body {
    margin: 0;
    background: #f1f4f8;
    color: #172033;
    font-family: system-ui, sans-serif;
    line-height: 1.7;
}

a {
    color: inherit;
    text-decoration: none;
}

header {
    background: #101c32;
    color: white;
    padding: 24px 16px;
    text-align: center;
}

.logo {
    font-size: clamp(26px, 6vw, 40px);
    font-weight: 900;
    letter-spacing: -1px;
}

.logo b {
    color: #ff5147;
}

header small {
    display: block;
    color: #d5ddeb;
    font-size: 14px;
}

nav {
    background: #192b49;
    padding: 14px;
    display: flex;
    gap: 24px;
    overflow-x: auto;
    white-space: nowrap;
    color: white;
    justify-content: center;
}

nav a:hover {
    color: #ff6659;
}

.breaking {
    background: white;
    display: flex;
    align-items: center;
    border-bottom: 1px solid #ddd;
    overflow: hidden;
}

.breaking strong {
    background: #d71920;
    color: white;
    padding: 12px;
    white-space: nowrap;
}

.breaking span {
    padding: 10px;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
}

main {
    max-width: 1200px;
    margin: auto;
    padding: 24px 16px;
    min-height: 65vh;
}

.section-title {
    border-left: 5px solid #d71920;
    padding-left: 12px;
    font-size: 27px;
    margin-bottom: 24px;
}

.grid {
    display: grid;
    grid-template-columns:
        repeat(auto-fit, minmax(280px, 1fr));
    gap: 20px;
}

.card {
    background: white;
    border-radius: 14px;
    overflow: hidden;
    box-shadow: 0 4px 18px #0000000d;
    border: 1px solid #e4e8ef;
    transition: transform .2s;
}

.card:hover {
    transform: translateY(-3px);
}

.cover {
    width: 100%;
    aspect-ratio: 16 / 9;
    background: linear-gradient(
        135deg, #101c32, #304d78
    );
    color: white;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 25px;
    font-weight: 900;
    text-align: center;
    padding: 20px;
}

.cover b {
    color: #ff6659;
}

.news-image {
    display: block;
    width: 100%;
    aspect-ratio: 16 / 9;
    object-fit: cover;
    background: #101c32;
}

.image-credit {
    padding: 7px 12px;
    color: #64748b;
    font-size: 11px;
    line-height: 1.5;
    overflow-wrap: anywhere;
}

.image-credit a {
    color: #174e90;
    text-decoration: underline;
}

.card-body {
    padding: 20px;
}

.tag {
    display: inline-block;
    background: #fff0ef;
    color: #c71920;
    font-weight: 700;
    font-size: 13px;
    padding: 4px 12px;
    border-radius: 5px;
}

.card h2 {
    font-size: 21px;
    line-height: 1.5;
    margin: 12px 0;
}

.card h2 a:hover {
    color: #d71920;
}

.card p {
    color: #536174;
    font-size: 15px;
}

.date {
    color: #64748b;
    font-size: 13px;
}

.read-more {
    display: inline-block;
    color: #d71920;
    font-weight: 700;
    margin-top: 12px;
}

article {
    max-width: 850px;
    margin: auto;
    background: white;
    padding: 30px;
    border-radius: 14px;
    box-shadow: 0 4px 18px #0000000d;
}

article h1 {
    font-size: clamp(25px, 5vw, 38px);
    line-height: 1.4;
}

article p {
    font-size: 18px;
    line-height: 1.9;
}

article a {
    color: #174e90;
    overflow-wrap: anywhere;
}

article img {
    width: 100%;
    border-radius: 10px;
}

article .news-image {
    margin-top: 18px;
    height: auto;
    aspect-ratio: auto;
    object-fit: contain;
    background: transparent;
}

article .cover {
    margin-top: 18px;
    border-radius: 10px;
}

.notice {
    background: #edf4ff;
    border-left: 4px solid #285ca8;
    padding: 14px;
    margin: 20px 0;
    font-size: 14px;
}

footer {
    background: #101c32;
    color: #d5ddeb;
    padding: 30px 16px;
    text-align: center;
}

footer a {
    display: inline-block;
    margin: 6px 10px;
    color: white;
}

@media(max-width: 600px) {

    nav {
        justify-content: flex-start;
    }

    .grid {
        grid-template-columns: 1fr;
    }

    article {
        padding: 20px;
    }

    main {
        padding: 18px 12px;
    }

    .card h2 {
        font-size: 20px;
    }
}
"""

write("style.css", CSS)

# =====================================
# HTML TEMPLATE AND SEO
# =====================================

def page(
    title,
    body,
    desc="",
    path="/",
    article=None
):

    canonical = BASE + path

    schema = ""
    og_image = ""
    twitter_image = ""

    photo = real_image(article)

    if photo:

        photo_url = photo if photo.startswith("https://") else BASE + "/" + photo

        og_image = (
            f'<meta property="og:image" '
            f'content="{E(photo_url)}">'
        )

        twitter_image = (
            f'<meta name="twitter:image" '
            f'content="{E(photo_url)}">'
        )

    else:
        photo_url = ""

    twitter_card = (
        "summary_large_image"
        if photo_url else "summary"
    )

    if article:

        data = {
            "@context": "https://schema.org",
            "@type": "NewsArticle",
            "headline": title,
            "description": desc,
            "datePublished": article.get("date", ""),
            "mainEntityOfPage": canonical,
            "inLanguage": "hi",
            "articleSection": article.get(
                "category", "खबरें"
            ),
            "author": {
                "@type": "Organization",
                "name": NAME,
                "url": BASE + "/"
            },
            "publisher": {
                "@type": "Organization",
                "name": NAME
            }
        }

        if article.get("updated"):
            data["dateModified"] = article["updated"]

        if photo_url:
            data["image"] = [photo_url]

        raw = json.dumps(
            data,
            ensure_ascii=False
        ).replace("<", "\\u003c")

        schema = (
            '<script type="application/ld+json">'
            + raw
            + '</script>'
        )

    latest = (
        A[0].get("title", "")
        if A else "नई खबरें जल्द उपलब्ध होंगी"
    )

    year = datetime.date.today().year

    og_type = "article" if article else "website"

    return f"""<!DOCTYPE html>
<html lang="hi">

<head>

<meta charset="UTF-8">

<meta name="msvalidate.01" content="86928D744C118B1971CEC89E1C6DBB83">

<meta name="viewport"
content="width=device-width, initial-scale=1">

<title>{E(title)} | {E(NAME)}</title>

<meta name="description"
content="{E(desc)}">

<meta name="robots"
content="index, follow, max-image-preview:large">

<meta name="theme-color"
content="#101c32">

<link rel="canonical"
href="{E(canonical)}">

<link rel="stylesheet"
href="style.css">

<link rel="alternate"
type="application/rss+xml"
title="{E(NAME)}"
href="rss.xml">

<meta property="og:title"
content="{E(title)}">

<meta property="og:description"
content="{E(desc)}">

<meta property="og:url"
content="{E(canonical)}">

<meta property="og:site_name"
content="{E(NAME)}">

<meta property="og:locale"
content="hi_IN">

<meta property="og:type"
content="{og_type}">

{og_image}

<meta name="twitter:card"
content="{twitter_card}">

<meta name="twitter:title"
content="{E(title)}">

<meta name="twitter:description"
content="{E(desc)}">

{twitter_image}

{schema}

</head>

<body>

<header>

<a class="logo" href="./">
TREND <b>KHABAR 24</b>
</a>

<small>भारत की ट्रेंडिंग खबरें</small>

</header>

<nav>

<a href="./">होम</a>

<a href="categories.html">कैटेगरी</a>

<a href="about.html">हमारे बारे में</a>

<a href="editorial.html">संपादकीय नीति</a>

<a href="contact.html">संपर्क</a>

</nav>

<div class="breaking">

<strong>ताजा खबर</strong>

<span>{E(latest)}</span>

</div>

<main>

{body}

</main>

<footer>

<strong>TREND KHABAR 24</strong>

<p>
भारत की ट्रेंडिंग खबरें और उपयोगी जानकारी
</p>

<a href="about.html">हमारे बारे में</a>

<a href="privacy.html">गोपनीयता</a>

<a href="editorial.html">संपादकीय नीति</a>

<a href="contact.html">संपर्क</a>

<a href="terms.html">शर्तें</a>

<a href="rss.xml">RSS</a>

<p>© {year} {E(NAME)}</p>

</footer>

</body>

</html>
"""


# =====================================
# ARTICLE CARDS
# =====================================

CARD_LABELS = {'hi': 'पूरी खबर पढ़ें', 'en': 'Read more', 'de': 'Weiterlesen', 'fr': 'Lire la suite', 'es': 'Leer más', 'pt': 'Leia mais', 'ar': 'اقرأ المزيد', 'ja': '続きを読む', 'bn': 'আরও পড়ুন'}

def display_category(a):
    value=str(a.get('category','खबरें'))
    if a.get('language','hi')=='hi':
        return {'sports':'खेल','news':'खबरें','business':'व्यापार','technology':'तकनीक','entertainment':'मनोरंजन','politics':'राजनीति','health':'स्वास्थ्य','world':'विश्व','education':'शिक्षा','finance':'वित्त','weather':'मौसम'}.get(value.lower(),value)
    return value

def card(a):

    slug = E(a["slug"])

    title = E(a.get("title", ""))

    desc = E(a.get("description", ""))

    category = E(display_category(a))

    date = E(a.get("date", ""))

    return f"""
<div class="card" lang="{E(str(a.get("language", "hi")))}" dir="{"rtl" if a.get("language") == "ar" else "ltr"}">

<a href="{slug}.html">

{image_html(a)}

</a>

{image_credit(a)}

<div class="card-body">

<span class="tag">{category}</span>

<h2>

<a href="{slug}.html">{title}</a>

</h2>

<p>{desc}</p>

<div class="date">{date}</div>

<a class="read-more"
href="{slug}.html">

{E(CARD_LABELS.get(str(a.get("language", "hi")).lower(), "Read more"))} →

</a>

</div>

</div>
"""


# =====================================
# GENERATE ARTICLE PAGES
# =====================================

cards = []

categories = {}

paths = ["/"]

real_count = 0

fallback_count = 0

for a in A:

    slug = str(a["slug"])

    title = a.get("title", "")

    desc = a.get("description", "")

    category = a.get("category", "खबरें")

    date = a.get("date", "")

    path = "/" + slug + ".html"

    paragraphs = "".join(
        "<p>" + E(p) + "</p>"
        for p in a.get("paragraphs", [])
    )

    sources = ""

    for s in a.get("sources", []):

        if not isinstance(s, dict):
            continue

        url = s.get("url", "")

        if safe_url(url):

            sources += (
                '<p><a target="_blank" '
                'rel="noopener noreferrer" '
                f'href="{E(url)}">'
                f'{E(s.get("title", "स्रोत"))}'
                '</a></p>'
            )

    if not sources:

        sources = (
            "<p>स्रोत उपलब्ध नहीं हैं।</p>"
        )

    related = [
        item for item in A
        if item["slug"] != slug
        and item.get("category") == category
    ][:3]

    related_html = ""

    if related:

        related_html = (
            '<h2 class="section-title">'
            'संबंधित खबरें</h2>'
            '<div class="grid">'
            + "".join(card(item) for item in related)
            + "</div>"
        )

    body = f"""
<article>

<span class="tag">{E(display_category(a))}</span>

<h1>{E(title)}</h1>

<div class="date">

प्रकाशित: {E(date)}

</div>

{image_html(a, article=True)}

{image_credit(a)}

<div class="notice">

यह AI-सहायता प्राप्त लेख है।
महत्वपूर्ण जानकारी के लिए मूल स्रोत देखें।

</div>

{paragraphs}

<h2>जानकारी के स्रोत</h2>

{sources}

<p>

<a href="./">← सभी खबरें देखें</a>

</p>

</article>

{related_html}
"""

    write(
        slug + ".html",
        page(
            title,
            body,
            desc,
            path,
            a
        )
    )

    paths.append(path)

    article_card = card(a)

    cards.append(article_card)

    categories.setdefault(
        category, []
    ).append(article_card)

    if real_image(a):

        real_count += 1

        print("Real image:", slug)

    else:

        fallback_count += 1

        print("Fallback image:", slug)


# =====================================
# HOMEPAGE
# =====================================

home = (
    '<h1 class="section-title">'
    'आज की ट्रेंडिंग खबरें</h1>'
    '<div class="grid">'
    + (
        "".join(cards)
        or "<p>अभी कोई प्रकाशित खबर नहीं है।</p>"
    )
    + "</div>"
)

write(
    "index.html",
    page(
        "आज की ट्रेंडिंग खबरें",
        home,
        "भारत की ताजा ट्रेंडिंग खबरें हिंदी में।"
    )
)


# =====================================
# CATEGORY PAGE
# =====================================

category_body = (
    '<h1 class="section-title">'
    'खबरों की कैटेगरी</h1>'
)

for category, items in categories.items():

    category_body += (
        '<h2 class="section-title">'
        + E(category)
        + '</h2><div class="grid">'
        + "".join(items)
        + "</div>"
    )

write(
    "categories.html",
    page(
        "कैटेगरी",
        category_body,
        "कैटेगरी के अनुसार खबरें पढ़ें।",
        "/categories.html"
    )
)

paths.append("/categories.html")


# =====================================
# IMPORTANT WEBSITE PAGES
# =====================================

pages = {

    "about": (
        "हमारे बारे में",
        "Trend Khabar 24 भारत के ट्रेंडिंग "
        "विषयों पर हिंदी में AI-सहायता प्राप्त "
        "जानकारी उपलब्ध कराता है।"
    ),

    "editorial": (
        "संपादकीय नीति",
        "हम विश्वसनीय स्रोतों पर आधारित जानकारी "
        "प्रस्तुत करने का प्रयास करते हैं। "
        "स्वचालित जांच में त्रुटियां संभव हैं। "
        "किसी सुधार के लिए संपर्क करें।"
    ),

    "privacy": (
        "गोपनीयता नीति",
        "इस संस्करण में वेबसाइट स्वयं उपयोगकर्ता "
        "खाते या कुकी नहीं बनाती। होस्टिंग सेवा "
        "अनुरोध लॉग रख सकती है। विज्ञापन या "
        "एनालिटिक्स जोड़ने पर नीति अपडेट की जाएगी।"
    ),

    "terms": (
        "नियम और शर्तें",
        "वेबसाइट की जानकारी सामान्य उपयोग के लिए "
        "है। महत्वपूर्ण निर्णय लेने से पहले "
        "मूल और आधिकारिक स्रोत जांचें।"
    ),

    "contact": (
        "संपर्क",
        C.get("contact")
        or "संपर्क विवरण अभी उपलब्ध नहीं है।"
    )
}

for key, (title, body) in pages.items():

    path = "/" + key + ".html"

    write(
        key + ".html",
        page(
            title,
            f"<article><h1>{E(title)}</h1>"
            f"<p>{E(body)}</p></article>",
            body,
            path
        )
    )

    paths.append(path)


# =====================================
# ROBOTS.TXT
# =====================================

write(
    "robots.txt",
    "User-agent: *\n"
    "Allow: /\n"
    f"Sitemap: {BASE}/sitemap.xml\n"
)


# =====================================
# XML SITEMAP
# =====================================

sitemap = (
    '<?xml version="1.0" encoding="UTF-8"?>'
    '<urlset xmlns="http://www.sitemaps.org/'
    'schemas/sitemap/0.9">'
)

for path in dict.fromkeys(paths):

    sitemap += (
        "<url><loc>"
        + escape(BASE + path)
        + "</loc></url>"
    )

sitemap += "</urlset>"

write("sitemap.xml", sitemap)


# =====================================
# RSS FEED
# =====================================

rss = (
    '<?xml version="1.0" encoding="UTF-8"?>'
    '<rss version="2.0" '
    'xmlns:media="http://search.yahoo.com/mrss/">'
    '<channel>'
    "<title>" + escape(NAME) + "</title>"
    "<link>" + escape(BASE + "/") + "</link>"
    "<description>Hindi Trending News</description>"
    "<language>hi</language>"
)

for a in A[:50]:

    url = (
        BASE
        + "/"
        + str(a["slug"])
        + ".html"
    )

    rss += (
        "<item>"
        "<title>"
        + escape(str(a.get("title", "")))
        + "</title>"
        "<link>"
        + escape(url)
        + "</link>"
        "<guid>"
        + escape(url)
        + "</guid>"
        "<description>"
        + escape(str(a.get("description", "")))
        + "</description>"
    )

    photo = real_image(a)

    if photo:

        photo_url = photo if photo.startswith("https://") else BASE + "/" + photo

        rss += (
            f'<media:thumbnail '
            f'url="{E(photo_url)}"/>'
        )

    rss += "</item>"

rss += "</channel></rss>"

write("rss.xml", rss)


# =====================================
# GITHUB PAGES
# =====================================

write(".nojekyll", "")


# =====================================
# BUILD REPORT
# =====================================

print("=" * 50)

print("WEBSITE BUILD REPORT")

print("Website build successful")

print("Published articles:", len(cards))

print("Real images:", real_count)

print("Fallback images:", fallback_count)

print("Categories:", len(categories))

print("Website URL:", BASE)

print("=" * 50)

# =====================================
# ADVANCED SEO 2.0
# =====================================

from datetime import timezone, timedelta
from email.utils import format_datetime

def seo_date(value):
    try:
        dt = datetime.datetime.fromisoformat(
            str(value).replace("Z", "+00:00")
        )
        if dt.tzinfo is None:
            dt = dt.replace(
                tzinfo=timezone(timedelta(hours=5, minutes=30))
            )
        return dt
    except (ValueError, TypeError):
        return None


# GOOGLE NEWS SITEMAP

now = datetime.datetime.now(timezone.utc)

news_items = []

for a in A:
    dt = seo_date(a.get("date"))

    if not dt:
        continue

    if not timedelta(0) <= now - dt <= timedelta(days=2):
        continue

    url = BASE + "/" + str(a["slug"]) + ".html"

    news_items.append(
        "<url>"
        "<loc>" + escape(url) + "</loc>"
        "<news:news>"
        "<news:publication>"
        "<news:name>" + escape(NAME) + "</news:name>"
        "<news:language>hi</news:language>"
        "</news:publication>"
        "<news:publication_date>"
        + dt.isoformat() +
        "</news:publication_date>"
        "<news:title>"
        + escape(str(a.get("title", ""))) +
        "</news:title>"
        "</news:news>"
        "</url>"
    )

news_xml = (
    '<?xml version="1.0" encoding="UTF-8"?>'
    '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
    'xmlns:news="http://www.google.com/schemas/sitemap-news/0.9">'
    + "".join(news_items[:1000])
    + "</urlset>"
)

write("news-sitemap.xml", news_xml)


# ADVANCED XML SITEMAP

article_dates = {}

for a in A:
    dt = seo_date(a.get("updated")) or seo_date(a.get("date"))

    if dt:
        article_dates["/" + str(a["slug"]) + ".html"] = dt

advanced_sitemap = (
    '<?xml version="1.0" encoding="UTF-8"?>'
    '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
)

for path in dict.fromkeys(paths):

    advanced_sitemap += (
        "<url><loc>"
        + escape(BASE + path)
        + "</loc>"
    )

    if path in article_dates:
        advanced_sitemap += (
            "<lastmod>"
            + article_dates[path].isoformat()
            + "</lastmod>"
        )

    advanced_sitemap += "</url>"

advanced_sitemap += "</urlset>"

write("sitemap.xml", advanced_sitemap)


# ROBOTS UPDATE

write(
    "robots.txt",
    "User-agent: *\n"
    "Allow: /\n"
    f"Sitemap: {BASE}/sitemap.xml\n"
    f"Sitemap: {BASE}/news-sitemap.xml\n"
)


# WEBSITE FAVICON

write(
    "favicon.svg",
    """<svg xmlns="http://www.w3.org/2000/svg"
    viewBox="0 0 100 100">
    <rect width="100" height="100"
    rx="18" fill="#101c32"/>
    <text x="50" y="43" font-size="32"
    font-weight="bold" text-anchor="middle"
    fill="white">TK</text>
    <text x="50" y="80" font-size="35"
    font-weight="bold" text-anchor="middle"
    fill="#ff5147">24</text>
    </svg>"""
)


# ORGANIZATION AND WEBSITE SCHEMA

organization = {
    "@context": "https://schema.org",
    "@type": "Organization",
    "@id": BASE + "/#organization",
    "name": NAME,
    "url": BASE + "/",
    "logo": BASE + "/favicon.svg"
}

website = {
    "@context": "https://schema.org",
    "@type": "WebSite",
    "name": NAME,
    "url": BASE + "/",
    "inLanguage": "hi",
    "publisher": {
        "@id": BASE + "/#organization"
    }
}


def seo_script(data):
    return (
        '<script type="application/ld+json">'
        + json.dumps(
            data,
            ensure_ascii=False
        ).replace("<", "\\u003c")
        + "</script>"
    )


# SOCIAL SHARE AND BREADCRUMBS

for a in A:

    slug = str(a["slug"])
    target = O / (slug + ".html")

    if not target.exists():
        continue

    url = BASE + "/" + slug + ".html"
    title = str(a.get("title", ""))

    whatsapp = (
        "https://wa.me/?text="
        + quote(title + "\n" + url, safe="")
    )

    facebook = (
        "https://www.facebook.com/sharer/sharer.php?u="
        + quote(url, safe="")
    )

    telegram = (
        "https://t.me/share/url?url="
        + quote(url, safe="")
        + "&text="
        + quote(title, safe="")
    )

    share = f"""
    <div class="share-box">
    <strong>खबर शेयर करें</strong>
    <div class="share-buttons">
    <a class="wa" href="{E(whatsapp)}"
    target="_blank" rel="noopener noreferrer">
    WhatsApp</a>

    <a class="fb" href="{E(facebook)}"
    target="_blank" rel="noopener noreferrer">
    Facebook</a>

    <a class="tg" href="{E(telegram)}"
    target="_blank" rel="noopener noreferrer">
    Telegram</a>
    </div>
    </div>
    """

    breadcrumb = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {
                "@type": "ListItem",
                "position": 1,
                "name": "होम",
                "item": BASE + "/"
            },
            {
                "@type": "ListItem",
                "position": 2,
                "name": title,
                "item": url
            }
        ]
    }

    content = target.read_text(encoding="utf-8")

    content = content.replace(
        "</head>",
        seo_script(breadcrumb) + "\n</head>",
        1
    )

    content = content.replace(
        "</article>",
        share + "</article>",
        1
    )

    target.write_text(content, encoding="utf-8")


# GLOBAL SEO

for path in dict.fromkeys(paths):

    target = O / (
        "index.html" if path == "/" else path.lstrip("/")
    )

    if not target.is_file():
        continue

    content = target.read_text(encoding="utf-8")

    extra = (
        '<link rel="icon" type="image/svg+xml" '
        'href="favicon.svg">'
        + seo_script(organization)
    )

    if path == "/":
        extra += seo_script(website)

    content = content.replace(
        "</head>",
        extra + "\n</head>",
        1
    )

    target.write_text(content, encoding="utf-8")


# SOCIAL BUTTON DESIGN

extra_css = """
.share-box {
    margin: 25px 0;
    padding: 18px;
    background: #f1f4f8;
    border-radius: 10px;
}

.share-buttons {
    display: flex;
    flex-wrap: wrap;
    gap: 10px;
    margin-top: 12px;
}

.share-buttons a {
    color: white;
    padding: 10px 16px;
    border-radius: 6px;
    font-size: 14px;
    font-weight: 700;
}

.share-buttons .wa {
    background: #128c7e;
}

.share-buttons .fb {
    background: #1877f2;
}

.share-buttons .tg {
    background: #0088cc;
}
"""

write("style.css", CSS + extra_css)


print("=" * 50)
print("ADVANCED SEO 2.0 COMPLETE")
print("News sitemap:", BASE + "/news-sitemap.xml")
print("Recent news:", len(news_items[:1000]))
print("Social sharing enabled")
print("Breadcrumb schema enabled")
print("Organization schema enabled")
print("Website schema enabled")
print("Favicon enabled")
print("=" * 50)

# =====================================
# GLOBAL NEWS + MULTILINGUAL SEO 3.0
# =====================================

from collections import defaultdict
from datetime import timezone, timedelta
from email.utils import format_datetime

COUNTRY_LIST = C.get("countries", [])

LOCALES = {
    "hi": "hi_IN",
    "en": "en_US",
    "de": "de_DE",
    "fr": "fr_FR",
    "es": "es_ES",
    "pt": "pt_BR",
    "ar": "ar_SA",
    "ja": "ja_JP",
    "bn": "bn_BD"
}

LANGUAGE_NAMES = {
    "hi": "हिंदी",
    "en": "English",
    "de": "Deutsch",
    "fr": "Français",
    "es": "Español",
    "pt": "Português",
    "ar": "العربية",
    "ja": "日本語",
    "bn": "বাংলা"
}

TEXT = {
    "hi": ["ताजा खबरें", "पूरी खबर पढ़ें", "खबर खोजें", "होम", "स्रोत"],
    "en": ["Latest News", "Read more", "Search news", "Home", "Sources"],
    "de": ["Aktuelle Nachrichten", "Weiterlesen", "Nachrichten suchen", "Startseite", "Quellen"],
    "fr": ["Dernières actualités", "Lire la suite", "Rechercher", "Accueil", "Sources"],
    "es": ["Últimas noticias", "Leer más", "Buscar noticias", "Inicio", "Fuentes"],
    "pt": ["Últimas notícias", "Leia mais", "Pesquisar notícias", "Início", "Fontes"],
    "ar": ["آخر الأخبار", "اقرأ المزيد", "بحث الأخبار", "الرئيسية", "المصادر"],
    "ja": ["最新ニュース", "続きを読む", "ニュース検索", "ホーム", "情報源"],
    "bn": ["সর্বশেষ সংবাদ", "আরও পড়ুন", "সংবাদ খুঁজুন", "হোম", "সূত্র"]
}

GROUPS = defaultdict(list)

def global_lang(a):
    lang = str(a.get("language", "hi")).lower()
    return lang if lang in TEXT else "hi"

def global_geo(a):
    geo = str(a.get("geo", "IN")).upper()
    return geo if re.fullmatch(r"[A-Z]{2}", geo) else "IN"

def edition_path(lang, geo):
    return lang + "-" + geo.lower()

def global_url(path):
    return BASE + "/" + path.lstrip("/")

for a in A:
    GROUPS[(global_lang(a), global_geo(a))].append(a)

# =====================================
# COUNTRY AND LANGUAGE SELECTOR
# =====================================

selector = '<div class="global-selector">'

for country in COUNTRY_LIST:

    lang = country.get("language", "en")
    geo = country.get("geo", "US")

    if lang not in TEXT:
        continue

    if not re.fullmatch(r"[A-Z]{2}", geo):
        continue

    folder = edition_path(lang, geo)

    selector += (
        f'<a href="{E(global_url(folder + "/"))}">'
        f'{E(country.get("name", geo))} · '
        f'{E(LANGUAGE_NAMES.get(lang, lang))}'
        '</a>'
    )

selector += "</div>"

GLOBAL_CSS = """
.global-selector {
    display:flex;
    gap:8px;
    overflow-x:auto;
    padding:12px;
    background:#101c32;
    white-space:nowrap;
}

.global-selector a {
    color:white;
    background:#263d60;
    padding:7px 14px;
    border-radius:20px;
    font-size:13px

}

.global-selector a:hover {
    background:#d71920;
}

.global-tools {
    display:flex;
    gap:10px;
    margin:15px 0;
}

.global-search {
    flex:1;
    min-width:0;
    padding:13px;
    border:1px solid #aaa;
    border-radius:10px;
    font-size:16px;
}

.dark-toggle {
    border:0;
    background:#101c32;
    color:white;
    padding:12px;
    border-radius:10px;
    cursor:pointer;
}

html.dark body {
    background:#0f172a;
    color:#f1f5f9;
}

html.dark article,
html.dark .card,
html.dark .breaking {
    background:#1e293b;
    color:#f1f5f9;
}

html.dark .card p,
html.dark .date {
    color:#cbd5e1;
}

html.dark .notice {
    background:#263d60;
    color:white;
}

.global-pagination {
    display:flex;
    flex-wrap:wrap;
    justify-content:center;
    gap:8px;
    padding:25px;
}

.global-pagination a {
    background:#d71920;
    color:white;
    padding:8px 15px;
    border-radius:6px;
}
"""

css_file = O / "style.css"

if css_file.exists():
    css = css_file.read_text(encoding="utf-8")
    if ".global-selector" not in css:
        write("style.css", css + GLOBAL_CSS)

GLOBAL_JS = """
function toggleDark(){
    const root = document.documentElement;
    root.classList.toggle('dark');
    try {
        localStorage.setItem(
            'darkMode',
            root.classList.contains('dark') ? '1' : '0'
        );
    } catch(e){}
}

try {
    if(localStorage.getItem('darkMode') === '1'){
        document.documentElement.classList.add('dark');
    }
} catch(e){}

function searchNews(value){
    const query = value.toLowerCase();
    document.querySelectorAll('.card').forEach(card => {
        card.style.display =
            card.textContent.toLowerCase().includes(query)
            ? '' : 'none';
    });
}
"""

write("global.js", GLOBAL_JS)


def global_tools(lang):
    return f"""
    <div class="global-tools">
    <input class="global-search"
    type="search"
    aria-label="{E(TEXT[lang][2])}"
    placeholder="{E(TEXT[lang][2])}"
    oninput="searchNews(this.value)">
    <button class="dark-toggle"
    aria-label="Dark mode"
    onclick="toggleDark()">◐</button>
    </div>
    """


# =====================================
# GLOBAL ARTICLE CARDS
# =====================================

def global_card(a):

    lang = global_lang(a)

    result = card(a)

    result = result.replace(
        f'href="{E(a["slug"])}.html"',
        f'href="{E(global_url(a["slug"] + ".html"))}"'
    )

    result = result.replace(
        'src="images/',
        f'src="{E(BASE)}/images/'
    )

    result = result.replace(
        "पूरी खबर पढ़ें",
        TEXT[lang][1]
    )

    return result


# =====================================
# MULTILINGUAL HTML TEMPLATE
# =====================================

def global_page(title, body, desc, path, lang, geo, has_news=True):

    direction = "rtl" if lang == "ar" else "ltr"

    locale = lang + "_" + geo

    robots = (
        "index, follow, max-image-preview:large"
        if has_news else "noindex, follow"
    )

    return f"""<!DOCTYPE html>
<html lang="{E(lang)}-{E(geo)}" dir="{direction}">
<head>
<meta charset="UTF-8">

<meta name="msvalidate.01" content="86928D744C118B1971CEC89E1C6DBB83">

<meta name="viewport"
content="width=device-width, initial-scale=1">

<title>{E(title)} | {E(NAME)}</title>

<meta name="description" content="{E(desc)}">

<meta name="robots" content="{robots}">

<link rel="canonical"
href="{E(global_url(path))}">

<link rel="stylesheet"
href="{E(global_url('style.css'))}">

<link rel="alternate"
type="application/rss+xml"
href="{E(global_url(edition_path(lang, geo) + '/rss.xml'))}">

<meta property="og:title" content="{E(title)}">
<meta property="og:description" content="{E(desc)}">
<meta property="og:url" content="{E(global_url(path))}">
<meta property="og:locale" content="{E(locale)}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="{E(NAME)}">

<meta name="twitter:card" content="summary">

</head>

<body>

<header>

<a class="logo" href="{E(BASE)}/">
TREND <b>KHABAR 24</b>
</a>

<small>{E(title)}</small>

</header>

{selector}

<main>

{global_tools(lang)}

{body}

</main>

<footer>

<strong>{E(NAME)}</strong>

<p>© {datetime.date.today().year} {E(NAME)}</p>

<a href="{E(global_url('about.html'))}">About</a>

<a href="{E(global_url('privacy.html'))}">Privacy</a>

<a href="{E(global_url('editorial.html'))}">Editorial</a>

<a href="{E(global_url('contact.html'))}">Contact</a>

</footer>

<script src="{E(global_url('global.js'))}"></script>

</body>
</html>
"""


# =====================================
# COUNTRY PAGES AND PAGINATION
# =====================================

GLOBAL_PATHS = []

PAGE_SIZE = 30

EMPTY_TEXT = {
    "hi": "नई खबरें जल्द उपलब्ध होंगी।",
    "en": "News will be available soon.",
    "de": "Nachrichten folgen in Kürze.",
    "fr": "Les actualités seront bientôt disponibles.",
    "es": "Próximamente habrá noticias.",
    "pt": "Notícias disponíveis em breve.",
    "ar": "ستتوفر الأخبار قريبًا.",
    "ja": "ニュースは近日公開予定です。",
    "bn": "শীঘ্রই সংবাদ প্রকাশিত হবে।"
}

for country in COUNTRY_LIST:

    lang = country.get("language", "en")

    geo = country.get("geo", "US")

    if lang not in TEXT:
        continue

    if not re.fullmatch(r"[A-Z]{2}", geo):
        continue

    folder = edition_path(lang, geo)

    articles = GROUPS.get((lang, geo), [])

    country_name = country.get("name", geo)

    total_pages = max(
        1,
        (len(articles) + PAGE_SIZE - 1) // PAGE_SIZE
    )

    for number in range(1, total_pages + 1):

        start = (number - 1) * PAGE_SIZE

        items = articles[start:start + PAGE_SIZE]

        filename = (
            "index.html" if number == 1
            else f"page-{number}.html"
        )

        path = (
            folder + "/" if number == 1
            else folder + "/" + filename
        )

        title = TEXT[lang][0] + " - " + country_name

        if number > 1:
            title += " | " + str(number)

        body = (
            '<h1 class="section-title">'
            + E(title)
            + '</h1><div class="grid">'
            + (
                "".join(global_card(a) for a in items)
                or "<p>" + E(EMPTY_TEXT[lang]) + "</p>"
            )
            + "</div>"
        )

        if total_pages > 1:

            body += '<div class="global-pagination">'

            for n in range(1, total_pages + 1):

                link = (
                    folder + "/" if n == 1
                    else folder + f"/page-{n}.html"
                )

                body += (
                    f'<a href="{E(global_url(link))}">'
                    f'{n}</a>'
                )

            body += "</div>"

        write(
            folder + "/" + filename,
            global_page(
                title,
                body,
                title,
                path,
                lang,
                geo,
                bool(articles)
            )
        )

        if articles:
            GLOBAL_PATHS.append("/" + path)

    # =================================
    # COUNTRY RSS FEED
    # =================================

    feed = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<rss version="2.0"><channel>'
        '<title>'
        + escape(NAME + " - " + country_name)
        + '</title>'
        '<link>'
        + escape(global_url(folder + "/"))
        + '</link>'
        '<description>'
        + escape(TEXT[lang][0])
        + '</description>'
        '<language>'
        + escape(lang)
        + '</language>'
    )

    for a in articles[:50]:

        url = global_url(a["slug"] + ".html")

        feed += (
            "<item>"
            "<title>"
            + escape(str(a.get("title", "")))
            + "</title>"
            "<link>"
            + escape(url)
            + "</link>"
            "<guid>"
            + escape(url)
            + "</guid>"
            "<description>"
            + escape(str(a.get("description", "")))
            + "</description>"
            "</item>"
        )

    feed += "</channel></rss>"

    write(folder + "/rss.xml", feed)


# =====================================
# UPGRADE EXISTING ARTICLE SEO
# =====================================

ARTICLE_LANGS = {}

for a in A:

    target = O / (a["slug"] + ".html")

    if not target.exists():
        continue

    lang = global_lang(a)

    geo = global_geo(a)

    ARTICLE_LANGS[target.name] = lang

    direction = "rtl" if lang == "ar" else "ltr"

    content = target.read_text(encoding="utf-8")

    content = re.sub(
        r'<html[^>]*>',
        f'<html lang="{lang}-{geo}" dir="{direction}">',
        content,
        count=1
    )

    content = re.sub(
        r'("inLanguage"\s*:\s*")[^"]+(")',
        lambda m: m.group(1) + lang + m.group(2),
        content
    )

    content = re.sub(
        r'(<meta property="og:locale"\s+content=")[^"]+(")',
        lambda m: m.group(1) + lang + "_" + geo + m.group(2),
        content
    )

    content = content.replace(
        "भारत की ट्रेंडिंग खबरें",
        E(TEXT[lang][0])
    )

    content = content.replace(
        "पूरी खबर पढ़ें",
        TEXT[lang][1]
    )

    content = content.replace(
        "जानकारी के स्रोत",
        TEXT[lang][4]
    )

    target.write_text(
        content,
        encoding="utf-8"
    )


# =====================================
# GLOBAL NAVIGATION
# =====================================

for target in O.glob("*.html"):

    content = target.read_text(encoding="utf-8")

    if "</header>" not in content:
        continue

    if 'class="global-selector"' not in content:

        content = content.replace(
            "</header>",
            "</header>" + selector,
            1
        )

    if 'src="global.js"' not in content:

        content = content.replace(
            "</body>",
            '<script src="global.js"></script></body>'
        )

    if "<main>" in content and 'class="global-tools"' not in content:

        lang = ARTICLE_LANGS.get(target.name, "hi")

        content = content.replace(
            "<main>",
            "<main>" + global_tools(lang),
            1
        )

    target.write_text(
        content,
        encoding="utf-8"
    )


# =====================================
# GLOBAL XML SITEMAP
# =====================================

ALL_PATHS = list(
    dict.fromkeys(paths + GLOBAL_PATHS)
)

global_sitemap = (
    '<?xml version="1.0" encoding="UTF-8"?>'
    '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
)

article_dates_global = {
    "/" + a["slug"] + ".html":
    str(a.get("updated") or a.get("date", ""))
    for a in A
}

for path in ALL_PATHS:

    global_sitemap += (
        "<url><loc>"
        + escape(BASE + path)
        + "</loc>"
    )

    lastmod = article_dates_global.get(path, "")

    try:

        parsed_date = datetime.datetime.fromisoformat(
            lastmod.replace("Z", "+00:00")
        )

        global_sitemap += (
            "<lastmod>"
            + parsed_date.date().isoformat()
            + "</lastmod>"
        )

    except (ValueError, TypeError):
        pass

    global_sitemap += "</url>"

global_sitemap += "</urlset>"

write("sitemap.xml", global_sitemap)


# =====================================
# MULTILINGUAL GOOGLE NEWS SITEMAP
# =====================================

now = datetime.datetime.now(timezone.utc)

news_sitemap = (
    '<?xml version="1.0" encoding="UTF-8"?>'
    '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
    'xmlns:news="http://www.google.com/schemas/sitemap-news/0.9">'
)

news_count = 0

for a in A:

    if news_count >= 1000:
        break

    try:

        published = datetime.datetime.fromisoformat(
            str(
                a.get("created_at")
                or a.get("date")
            ).replace("Z", "+00:00")
        )

        if published.tzinfo is None:

            published = published.replace(
                tzinfo=timezone.utc
            )

        if not timedelta(0) <= now - published <= timedelta(days=2):
            continue

    except (ValueError, TypeError):
        continue

    news_sitemap += (
        "<url>"
        "<loc>"
        + escape(global_url(a["slug"] + ".html"))
        + "</loc>"
        "<news:news>"
        "<news:publication>"
        "<news:name>"
        + escape(NAME)
        + "</news:name>"
        "<news:language>"
        + escape(global_lang(a))
        + "</news:language>"
        "</news:publication>"
        "<news:publication_date>"
        + published.isoformat()
        + "</news:publication_date>"
        "<news:title>"
        + escape(str(a.get("title", "")))
        + "</news:title>"
        "</news:news>"
        "</url>"
    )

    news_count += 1

news_sitemap += "</urlset>"

write("news-sitemap.xml", news_sitemap)


# =====================================
# SEARCH ENGINE CRAWLING
# =====================================

write(
    "robots.txt",
    "User-agent: *\n"
    "Allow: /\n"
    f"Sitemap: {BASE}/sitemap.xml\n"
    f"Sitemap: {BASE}/news-sitemap.xml\n"
)


# =====================================
# FINAL BUILD REPORT
# =====================================

print("=" * 50)

print("GLOBAL SEO 3.0 BUILD COMPLETE")

print("Configured countries:", len(COUNTRY_LIST))

print("Active country editions:", len(GROUPS))

print("Languages:", len(set(global_lang(a) for a in A)))

print("Published articles:", len(A))

print("Global pages:", len(GLOBAL_PATHS))

print("Google News articles:", news_count)

print("=" * 50)

# END OF GLOBAL SEO 3.0

# V15: article discovery and sharing; preserve existing URLs and layouts.
for a in A:
    target = O / (a["slug"] + ".html")
    if not target.is_file(): continue
    content = target.read_text(encoding="utf-8")
    keys = a.get("keywords") or [a.get("topic"), a.get("category")]
    keys = list(dict.fromkeys(k.strip()[:100] for k in keys if isinstance(k,str) and k.strip()))[:6]
    tags = "".join(f'<span class="tk-tag">{E(k)}</span>' for k in keys)
    url = BASE + "/" + a["slug"] + ".html"
    x = "https://twitter.com/intent/tweet?url=" + quote(url,safe="") + "&text=" + quote(a.get("title", ""),safe="")
    extra = f'<section class="tk-discovery"><div>{tags}</div><div class="share-buttons"><a href="{E(x)}" target="_blank" rel="noopener noreferrer">X</a><button type="button" data-tk-share>Share / Copy link</button></div></section>'
    content = content.replace("</article>", extra+"</article>",1)
    content = content.replace("</body>", '<script src="/reach.js" defer></script></body>',1)
    content = content.replace("</head>", '<link rel="stylesheet" href="/reach.css"></head>',1)
    target.write_text(content,encoding="utf-8")
write("reach.css", """.tk-discovery{margin:1.5rem 0}.tk-tag{display:inline-block;padding:.35rem .7rem;margin:.2rem;border:1px solid #94a3b8;border-radius:1rem;font-size:.85rem}.tk-discovery button{font:inherit;padding:.6rem 1rem;border:0;border-radius:.5rem;background:#164e87;color:white;cursor:pointer}img{max-width:100%;height:auto}""")
write("reach.js", """document.addEventListener('click',async e=>{const b=e.target.closest('[data-tk-share]');if(!b)return;const url=document.querySelector('link[rel=canonical]')?.href||location.href;try{if(navigator.share){await navigator.share({title:document.title,url});}else if(navigator.clipboard){await navigator.clipboard.writeText(url);b.textContent='Copied';}else{prompt('Copy link',url);}}catch(e){if(e.name!=='AbortError')prompt('Copy link',url);}});""")

with (O / "style.css").open("a", encoding="utf-8") as f:
    f.write("\nhtml.dark .image-credit{color:#cbd5e1}html.dark .image-credit a{color:#93c5fd}html.dark .read-more{color:#fca5a5}.card[dir=rtl] .card-body{text-align:right}\n")
